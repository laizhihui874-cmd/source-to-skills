#!/usr/bin/env python3
"""Split normalized Markdown into deterministic, provenance-carrying chunks."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from _common import STSError, sha256_file, write_json


LOCATION = re.compile(r"<!--\s*sts:loc=(\{.*?\})\s*-->")


def paragraphs(text: str, max_chars: int) -> list[str]:
    result: list[str] = []
    for paragraph in re.split(r"\n\s*\n", text.strip()):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        while len(paragraph) > max_chars:
            boundary = paragraph.rfind("\n", 0, max_chars)
            if boundary < max_chars // 2:
                boundary = paragraph.rfind("。", 0, max_chars)
            if boundary < max_chars // 2:
                boundary = max_chars
            result.append(paragraph[:boundary].strip())
            paragraph = paragraph[boundary:].strip()
        if paragraph:
            result.append(paragraph)
    return result


def parse_location(paragraph: str, current: dict[str, str] | None) -> dict[str, str] | None:
    matches = LOCATION.findall(paragraph)
    if not matches:
        return current
    try:
        value = json.loads(matches[-1])
    except json.JSONDecodeError:
        return current
    if isinstance(value, dict) and "kind" in value and "value" in value:
        return {"kind": str(value["kind"]), "value": str(value["value"])}
    return current


def build_chunks(items: list[str], max_chars: int, overlap: int) -> list[dict]:
    chunks: list[dict] = []
    buffer: list[str] = []
    locations: list[dict[str, str]] = []
    current_location: dict[str, str] | None = None

    def flush() -> None:
        nonlocal buffer, locations
        if not buffer:
            return
        chunk_id = f"chunk-{len(chunks) + 1:04d}"
        unique_locations = []
        seen = set()
        for location in locations:
            key = (location["kind"], location["value"])
            if key not in seen:
                seen.add(key)
                unique_locations.append(location)
        chunks.append({
            "chunk_id": chunk_id,
            "locations": unique_locations,
            "text": "\n\n".join(buffer).strip(),
        })
        retained = buffer[-overlap:] if overlap else []
        buffer = retained[:]
        locations = []
        retained_location: dict[str, str] | None = None
        for item in retained:
            retained_location = parse_location(item, retained_location)
            if retained_location:
                locations.append(retained_location)

    for item in items:
        current_location = parse_location(item, current_location)
        projected = len("\n\n".join(buffer + [item]))
        if buffer and projected > max_chars:
            flush()
        buffer.append(item)
        if current_location:
            locations.append(current_location)
    flush()
    return chunks


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="normalized.md path")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--max-chars", type=int, default=12000)
    parser.add_argument("--overlap-paragraphs", type=int, default=2)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    source = args.source.resolve()
    if not source.is_file():
        raise STSError(f"Normalized source does not exist: {source}")
    if args.max_chars < 1000:
        raise STSError("--max-chars must be at least 1000.")
    if args.overlap_paragraphs < 0 or args.overlap_paragraphs > 20:
        raise STSError("--overlap-paragraphs must be between 0 and 20.")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    text = source.read_text(encoding="utf-8")
    chunks = build_chunks(paragraphs(text, args.max_chars), args.max_chars, args.overlap_paragraphs)
    jsonl_path = output / "chunks.jsonl"
    with jsonl_path.open("w", encoding="utf-8") as handle:
        for chunk in chunks:
            handle.write(json.dumps(chunk, ensure_ascii=False) + "\n")
            chunk_path = output / f"{chunk['chunk_id']}.md"
            metadata = json.dumps({"chunk_id": chunk["chunk_id"], "locations": chunk["locations"]}, ensure_ascii=False)
            chunk_path.write_text(f"<!-- sts:chunk={metadata} -->\n\n{chunk['text']}\n", encoding="utf-8")
    manifest = {
        "schema_version": "1.0",
        "source": str(source),
        "source_sha256": sha256_file(source),
        "chunk_count": len(chunks),
        "max_chars": args.max_chars,
        "overlap_paragraphs": args.overlap_paragraphs,
        "jsonl": str(jsonl_path),
    }
    write_json(output / "chunk_manifest.json", manifest)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except STSError as exc:
        print(f"source-to-skills: {exc}", file=sys.stderr)
        raise SystemExit(2)
