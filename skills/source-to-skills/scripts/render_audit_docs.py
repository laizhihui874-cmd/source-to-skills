#!/usr/bin/env python3
"""Render deterministic human audit documents from structured pack records."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from _common import STSError, read_json


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise STSError(f"{path.name} line {line_number} is invalid JSON: {exc}") from exc
        if not isinstance(value, dict):
            raise STSError(f"{path.name} line {line_number} must be a JSON object")
        records.append(value)
    return records


def inline(value: Any) -> str:
    return " ".join(str(value).split()).replace("|", "\\|")


def render_glossary(title: str, inventory: list[dict[str, Any]]) -> str:
    lines = [f"# {inline(title)} — Glossary", ""]
    terms = [record for record in inventory if record.get("unit_type") == "term"]
    if not terms:
        lines.extend(["No source-specific terms were retained.", ""])
        return "\n".join(lines)
    for record in terms:
        lines.append(f"- **{inline(record.get('term', ''))}:** {inline(record.get('definition', ''))}")
    lines.append("")
    return "\n".join(lines)


def render_consolidation(title: str, candidates: list[dict[str, Any]]) -> str:
    lines = [f"# {inline(title)} — Consolidation Audit", "", "## Accepted methods", ""]
    accepted = [record for record in candidates if record.get("status") == "accepted"]
    rejected = [record for record in candidates if record.get("status") == "rejected"]
    if not accepted:
        lines.extend(["No candidates were accepted.", ""])
    for record in accepted:
        verification = record.get("verification", {})
        cross = verification.get("cross_context", {})
        transfer = verification.get("transfer", {})
        distinctness = verification.get("distinctness", {})
        sibling = distinctness.get("nearest_sibling") or "none"
        lines.extend([
            f"### `{inline(record.get('id', ''))}` — {inline(record.get('title', ''))}",
            "",
            f"- Skill: `{inline(record.get('skill_name', ''))}`",
            f"- Merged units: {', '.join(f'`{inline(item)}`' for item in record.get('merged_units', [])) or 'none'}",
            f"- Cross-context: `{inline(cross.get('status', ''))}` — {inline(cross.get('reason', ''))}",
            f"- Transfer prompt: {inline(transfer.get('novel_prompt', ''))}",
            f"- Expected adaptation: {inline(transfer.get('expected_adaptation', ''))}",
            f"- Nearest sibling: `{inline(sibling)}` — {inline(distinctness.get('reason', ''))}",
            f"- Limitations: {'; '.join(inline(item) for item in record.get('limitations', [])) or 'none'}",
            f"- Decision: {inline(record.get('reason', ''))}",
            "",
        ])
    lines.extend(["## Rejected candidates", ""])
    if not rejected:
        lines.extend(["No candidates were rejected.", ""])
    else:
        for record in rejected:
            lines.append(
                f"- `{inline(record.get('id', ''))}` (`{inline(record.get('skill_name', ''))}`) — {inline(record.get('reason', ''))}"
            )
        lines.append("")
    return "\n".join(lines)


def expected_documents(pack: Path) -> dict[str, str]:
    manifest = read_json(pack / "PACK_MANIFEST.json")
    title = str(manifest.get("title", "Source"))
    inventory = read_jsonl(pack / "inventory.jsonl")
    candidates = read_jsonl(pack / "candidates.jsonl")
    return {
        "GLOSSARY.md": render_glossary(title, inventory),
        "CONSOLIDATION.md": render_consolidation(title, candidates),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pack", type=Path)
    parser.add_argument("--check", action="store_true", help="Fail when rendered files differ without writing them")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    pack = args.pack.resolve()
    if not pack.is_dir():
        raise STSError(f"Pack directory does not exist: {pack}")
    documents = expected_documents(pack)
    stale: list[str] = []
    for name, expected in documents.items():
        path = pack / name
        if args.check:
            actual = path.read_text(encoding="utf-8") if path.is_file() else ""
            if actual != expected:
                stale.append(name)
        else:
            path.write_text(expected, encoding="utf-8")
    if stale:
        for name in stale:
            print(f"source-to-skills: {name} is out of date; run render_audit_docs.py", file=sys.stderr)
        return 1
    print(json.dumps({"pack": str(pack), "mode": "check" if args.check else "write", "documents": sorted(documents)}, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (STSError, FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"source-to-skills: {exc}", file=sys.stderr)
        raise SystemExit(2)
