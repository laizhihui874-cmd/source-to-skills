#!/usr/bin/env python3
"""Validate a generated source-to-skills pack without claiming execution success."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

from _common import STSError, read_json, write_json


NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
FRONTMATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.DOTALL)
ALLOWED_LABELS = {"source_explicit", "source_synthesis", "outside_verified", "inference"}


def parse_frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    match = FRONTMATTER.match(text)
    if not match:
        raise STSError("missing valid YAML frontmatter")
    values: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if ":" not in line:
            raise STSError(f"invalid frontmatter line: {line}")
        key, value = line.split(":", 1)
        values[key.strip()] = value.strip().strip("'\"")
    return values


def validate_skill(skill_dir: Path, *, require_sibling_case: bool) -> tuple[list[str], list[str], str | None]:
    errors: list[str] = []
    warnings: list[str] = []
    skill_file = skill_dir / "SKILL.md"
    if not skill_file.is_file():
        return ["missing SKILL.md"], warnings, None
    try:
        metadata = parse_frontmatter(skill_file)
    except STSError as exc:
        return [str(exc)], warnings, None
    unexpected = sorted(set(metadata) - {"name", "description"})
    if unexpected:
        errors.append(f"unexpected frontmatter keys: {', '.join(unexpected)}")
    name = metadata.get("name", "")
    description = metadata.get("description", "")
    if not NAME.fullmatch(name):
        errors.append("name must be lowercase hyphen-case")
    if name != skill_dir.name:
        errors.append(f"name {name!r} does not match directory {skill_dir.name!r}")
    if len(description) < 40:
        errors.append("description is too short to explain purpose and trigger")
    if len(description) > 1024:
        errors.append("description exceeds 1024 characters")
    source_map_path = skill_dir / "source-map.json"
    if not source_map_path.is_file():
        errors.append("missing source-map.json")
    else:
        try:
            source_map = read_json(source_map_path)
            claims = source_map.get("claims", [])
            if not claims:
                errors.append("source-map.json contains no claims")
            for index, claim in enumerate(claims, 1):
                label = claim.get("label")
                if label not in ALLOWED_LABELS:
                    errors.append(f"claim {index} has invalid evidence label")
                if label != "inference" and not claim.get("evidence"):
                    errors.append(f"claim {index} has no evidence locations")
        except (json.JSONDecodeError, AttributeError) as exc:
            errors.append(f"invalid source-map.json: {exc}")
    tests_path = skill_dir / "tests.json"
    if not tests_path.is_file():
        errors.append("missing tests.json")
    else:
        try:
            tests = read_json(tests_path).get("cases", [])
            counts = Counter(case.get("type") for case in tests)
            minimums = {"should_trigger": 2, "should_not_trigger": 2, "boundary": 1, "execution": 1}
            if require_sibling_case:
                minimums["sibling_confusion"] = 1
            for kind, minimum in minimums.items():
                if counts[kind] < minimum:
                    errors.append(f"tests.json needs at least {minimum} {kind} case(s)")
            for case in tests:
                if not str(case.get("prompt", "")).strip() or not str(case.get("expected", "")).strip():
                    errors.append(f"test {case.get('id', '<unknown>')} has an empty prompt or expected result")
        except (json.JSONDecodeError, AttributeError) as exc:
            errors.append(f"invalid tests.json: {exc}")
    if "<!--" in skill_file.read_text(encoding="utf-8"):
        warnings.append("SKILL.md still contains an HTML comment; inspect for template placeholders")
    return errors, warnings, description or None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pack", type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    pack = args.pack.resolve()
    if not (pack / "PACK_MANIFEST.json").is_file():
        raise STSError("PACK_MANIFEST.json is missing.")
    skills_root = pack / "skills"
    if not skills_root.is_dir():
        raise STSError("skills/ directory is missing.")
    skill_dirs = sorted(path for path in skills_root.iterdir() if path.is_dir())
    report = {"schema_version": "1.0", "pack": str(pack), "status": "passed", "skills": {}, "errors": [], "warnings": []}
    descriptions: dict[str, list[str]] = {}
    if not skill_dirs:
        report["errors"].append("pack contains no child skills")
    for skill_dir in skill_dirs:
        errors, warnings, description = validate_skill(skill_dir, require_sibling_case=len(skill_dirs) > 1)
        report["skills"][skill_dir.name] = {"errors": errors, "warnings": warnings}
        if description:
            descriptions.setdefault(description.strip().lower(), []).append(skill_dir.name)
        report["errors"].extend(f"{skill_dir.name}: {error}" for error in errors)
        report["warnings"].extend(f"{skill_dir.name}: {warning}" for warning in warnings)
    for names in descriptions.values():
        if len(names) > 1:
            report["errors"].append(f"duplicate descriptions: {', '.join(names)}")
    if report["errors"]:
        report["status"] = "failed"
    write_json(pack / "validation-report.json", report)
    pack_manifest = read_json(pack / "PACK_MANIFEST.json")
    pack_manifest["accepted_skill_count"] = len(skill_dirs)
    candidates_path = pack / "candidates.jsonl"
    if candidates_path.is_file():
        pack_manifest["candidate_count"] = sum(1 for line in candidates_path.read_text(encoding="utf-8").splitlines() if line.strip())
    pack_manifest["validation_status"] = report["status"]
    write_json(pack / "PACK_MANIFEST.json", pack_manifest)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except STSError as exc:
        print(f"source-to-skills: {exc}", file=sys.stderr)
        raise SystemExit(2)
