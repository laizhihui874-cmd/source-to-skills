#!/usr/bin/env python3
"""Initialize an auditable output pack from an ingestion manifest."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from _common import STSError, read_json, slugify, write_json
from render_audit_docs import expected_documents


def render(template: Path, replacements: dict[str, str]) -> str:
    value = template.read_text(encoding="utf-8")
    for key, replacement in replacements.items():
        value = value.replace("{{" + key + "}}", replacement)
    return value


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-manifest", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--title", required=True)
    parser.add_argument("--slug", default=None)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    manifest_path = args.source_manifest.resolve()
    if not manifest_path.is_file():
        raise STSError(f"Source manifest does not exist: {manifest_path}")
    source = read_json(manifest_path)
    required = {"source_sha256", "source_type", "adapter"}
    missing = sorted(required - set(source))
    if missing:
        raise STSError(f"Source manifest is missing: {', '.join(missing)}")
    output = args.output.resolve()
    if output.exists() and any(output.iterdir()):
        raise STSError(f"Output directory is not empty: {output}")
    output.mkdir(parents=True, exist_ok=True)
    (output / "skills").mkdir()
    templates = Path(__file__).resolve().parent.parent / "assets" / "pack-template"
    replacements = {
        "TITLE": args.title,
        "SOURCE_SHA256": source["source_sha256"],
        "SOURCE_TYPE": source["source_type"],
        "ADAPTER": source["adapter"],
        "BODY_WINDOW": json.dumps(source.get("body_window"), ensure_ascii=False),
    }
    for source_name, target_name in (
        ("OVERVIEW.md.template", "OVERVIEW.md"),
        ("INDEX.md.template", "INDEX.md"),
    ):
        (output / target_name).write_text(render(templates / source_name, replacements), encoding="utf-8")
    for name in ("inventory.jsonl", "candidates.jsonl", "accepted.jsonl", "rejected.jsonl"):
        (output / name).write_text("", encoding="utf-8")
    if args.slug:
        slug = slugify(args.slug)
    else:
        try:
            slug = slugify(args.title)
        except STSError:
            slug = f"source-{source['source_sha256'][:8]}"
    pack_manifest = {
        "schema_version": "1.2",
        "distillation_schema_version": "1.2",
        "tool": "source-to-skills",
        "tool_version": "0.2.0-beta.1",
        "title": args.title,
        "slug": slug,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source_manifest": str(manifest_path),
        "source_sha256": source["source_sha256"],
        "source_type": source["source_type"],
        "extraction_adapter": source["adapter"],
        "body_window": source.get("body_window"),
        "extraction_warnings": source.get("warnings", []),
        "inventory_count": 0,
        "candidate_count": 0,
        "accepted_skill_count": 0,
        "rejected_candidate_count": 0,
        "validation_status": "not_run",
        "source_audit_status": "not_run",
        "semantic_audit_status": "not_run",
        "execution_status": "not_run",
        "publication_status": "not_cleared_for_publication",
        "clients": {
            client: {
                "format_status": "not_run",
                "install_status": "not_run",
                "discovery_status": "not_run",
                "behavior_status": "not_run",
            }
            for client in ("codex", "claude_code", "cursor")
        },
        "known_gaps": source.get("warnings", []),
    }
    write_json(output / "PACK_MANIFEST.json", pack_manifest)
    for name, content in expected_documents(output).items():
        (output / name).write_text(content, encoding="utf-8")
    print(json.dumps(pack_manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except STSError as exc:
        print(f"source-to-skills: {exc}", file=sys.stderr)
        raise SystemExit(2)
