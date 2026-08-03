#!/usr/bin/env python3
"""Preview or safely install generated child skills for supported clients."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

from _common import STSError, read_json, write_json


DEFAULT_TARGETS = {
    "codex": Path.home() / ".codex" / "skills",
    "claude": Path.home() / ".claude" / "skills",
    "cursor": Path.home() / ".cursor" / "skills",
}
MANIFEST_CLIENTS = {"codex": "codex", "claude": "claude_code", "cursor": "cursor"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pack", type=Path)
    parser.add_argument("--client", required=True, choices=tuple(DEFAULT_TARGETS))
    parser.add_argument("--target", type=Path, default=None, help="Override client skill root")
    parser.add_argument("--apply", action="store_true", help="Apply the previewed copy operations")
    parser.add_argument("--report", type=Path, default=None, help="Also write the machine-readable result to this path")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    skills_root = args.pack.resolve() / "skills"
    if not skills_root.is_dir():
        raise STSError(f"Pack has no skills directory: {skills_root}")
    sources = sorted(path for path in skills_root.iterdir() if path.is_dir() and (path / "SKILL.md").is_file())
    if not sources:
        raise STSError("Pack contains no installable child skills.")
    target_root = (args.target or DEFAULT_TARGETS[args.client]).expanduser().resolve()
    if target_root == Path("/") or target_root == Path.home().resolve():
        raise STSError("Refusing to use a broad installation target.")
    operations = []
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if args.apply:
        target_root.mkdir(parents=True, exist_ok=True)
    for source in sources:
        destination = target_root / source.name
        backup = None
        if destination.exists():
            backup = target_root / f"{source.name}.backup-{timestamp}"
            if backup.exists():
                raise STSError(f"Backup target already exists: {backup}")
        operation = {"source": str(source), "destination": str(destination), "backup": str(backup) if backup else None}
        operations.append(operation)
        if args.apply:
            if backup:
                destination.rename(backup)
            shutil.copytree(source, destination)
    result = {
        "client": args.client,
        "mode": "applied" if args.apply else "preview",
        "target_root": str(target_root),
        "operations": operations,
        "format_status": "not_run",
        "install_status": "installed" if args.apply else "not_run",
        "discovery_status": "not_run",
        "behavior_status": "not_run",
    }
    if args.apply:
        manifest_path = args.pack.resolve() / "PACK_MANIFEST.json"
        if manifest_path.is_file():
            manifest = read_json(manifest_path)
            clients = manifest.setdefault("clients", {})
            client = clients.setdefault(MANIFEST_CLIENTS[args.client], {})
            client["install_status"] = "installed"
            client.setdefault("format_status", "not_run")
            client.setdefault("discovery_status", "not_run")
            client.setdefault("behavior_status", "not_run")
            write_json(manifest_path, manifest)
    if args.report:
        write_json(args.report.resolve(), result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except STSError as exc:
        print(f"source-to-skills: {exc}", file=sys.stderr)
        raise SystemExit(2)
