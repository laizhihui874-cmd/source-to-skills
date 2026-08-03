#!/usr/bin/env python3
"""Validate a generated source-to-skills pack without claiming execution success."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from _common import STSError, read_json, write_json
from render_audit_docs import expected_documents


NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
FRONTMATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.DOTALL)
PLACEHOLDER = re.compile(r"\{\{[^{}]+\}\}|\b(?:TODO|TBD|PLACEHOLDER)\b", re.IGNORECASE)
ALLOWED_LABELS = {"source_explicit", "source_synthesis", "outside_verified", "inference"}
ALLOWED_CONTEXTS = {
    "author_claim",
    "author_experience",
    "source_case",
    "hypothetical_example",
    "recommendation",
    "rhetoric",
    "compiler_inference",
    "outside_context",
}
ALLOWED_UNIT_TYPES = {"framework", "principle", "case", "counterexample", "term"}
ALLOWED_EXECUTION_STATUS = {"not_run", "passed", "failed"}
ALLOWED_BEHAVIOR_CASE_TYPES = {"sibling_confusion", "boundary", "execution"}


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


def location_key(value: Any) -> tuple[str, str] | None:
    if not isinstance(value, dict) or not value.get("kind") or not value.get("value"):
        return None
    return str(value["kind"]), str(value["value"])


def load_chunks(path: Path | None) -> dict[str, set[tuple[str, str]]] | None:
    if path is None:
        return None
    if not path.is_file():
        raise STSError(f"chunks JSONL does not exist: {path}")
    chunks: dict[str, set[tuple[str, str]]] = {}
    for record in read_jsonl(path):
        chunk_id = str(record.get("chunk_id", ""))
        if not chunk_id:
            raise STSError(f"{path.name} contains a chunk without chunk_id")
        locations = {key for item in record.get("locations", []) if (key := location_key(item))}
        chunks[chunk_id] = locations
    return chunks


def validate_evidence(
    evidence: Any,
    *,
    owner: str,
    chunks: dict[str, set[tuple[str, str]]] | None,
) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(evidence, list) or not evidence:
        return [f"{owner} has no evidence locations"], warnings
    for index, item in enumerate(evidence, 1):
        if not isinstance(item, dict):
            errors.append(f"{owner} evidence {index} is not an object")
            continue
        chunk_id = str(item.get("chunk_id", ""))
        if not chunk_id:
            errors.append(f"{owner} evidence {index} has no chunk_id")
        location = item.get("location")
        key = location_key(location)
        if key is None:
            warnings.append(f"{owner} evidence {index} uses an unstructured location")
        if chunks is not None:
            if chunk_id not in chunks:
                errors.append(f"{owner} evidence {index} references missing chunk {chunk_id!r}")
            elif key is not None and key not in chunks[chunk_id]:
                errors.append(
                    f"{owner} evidence {index} location {key[0]}={key[1]!r} is absent from {chunk_id}"
                )
    return errors, warnings


def validate_source_context(item: dict[str, Any], *, owner: str) -> list[str]:
    """Validate the semantic meaning attached to a claim or evidence item."""
    errors: list[str] = []
    label = item.get("label")
    context = item.get("source_context")
    if label not in ALLOWED_LABELS:
        errors.append(f"semantic: {owner} has invalid evidence label")
    if context not in ALLOWED_CONTEXTS:
        errors.append(f"semantic: {owner} has invalid or missing source_context")
    if not str(item.get("context_rationale", "")).strip():
        errors.append(f"semantic: {owner} needs context_rationale")
    if label == "inference" and context != "compiler_inference":
        errors.append(f"semantic: {owner} inference must use source_context compiler_inference")
    if label == "outside_verified" and context != "outside_context":
        errors.append(f"semantic: {owner} outside_verified must use source_context outside_context")
    if context == "author_experience":
        missing = [
            field
            for field in ("observed_action", "observed_result")
            if not str(item.get(field, "")).strip()
        ]
        if missing:
            errors.append(
                f"semantic: {owner} author_experience needs observed_action and observed_result"
            )
    return errors


def validate_skill(
    skill_dir: Path,
    *,
    require_sibling_case: bool,
    source_sha256: str,
    chunks: dict[str, set[tuple[str, str]]] | None,
) -> tuple[list[str], list[str], str | None]:
    errors: list[str] = []
    warnings: list[str] = []
    skill_file = skill_dir / "SKILL.md"
    if not skill_file.is_file():
        return ["missing SKILL.md"], warnings, None
    skill_text = skill_file.read_text(encoding="utf-8")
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
    if PLACEHOLDER.search(skill_text) or "<!--" in skill_text:
        errors.append("SKILL.md contains a template placeholder or HTML comment")

    source_map_path = skill_dir / "source-map.json"
    if not source_map_path.is_file():
        errors.append("missing source-map.json")
    else:
        try:
            source_map = read_json(source_map_path)
            if source_map.get("schema_version") != "1.2":
                errors.append("source-map.json schema_version must be 1.2")
            if source_map.get("source_sha256") != source_sha256:
                errors.append("source-map.json source_sha256 does not match PACK_MANIFEST.json")
            claims = source_map.get("claims", [])
            if not claims:
                errors.append("source-map.json contains no claims")
            if not isinstance(source_map.get("limitations"), list):
                errors.append("source-map.json needs a limitations array")
            for index, claim in enumerate(claims, 1):
                label = claim.get("label")
                errors.extend(validate_source_context(claim, owner=f"claim {index}"))
                if label != "inference":
                    claim_errors, claim_warnings = validate_evidence(
                        claim.get("evidence"), owner=f"claim {index}", chunks=chunks
                    )
                    errors.extend(claim_errors)
                    warnings.extend(claim_warnings)
        except (json.JSONDecodeError, AttributeError) as exc:
            errors.append(f"invalid source-map.json: {exc}")

    tests_path = skill_dir / "tests.json"
    if not tests_path.is_file():
        errors.append("missing tests.json")
    else:
        try:
            tests_document = read_json(tests_path)
            if tests_document.get("schema_version") != "1.2":
                errors.append("tests.json schema_version must be 1.2")
            tests = tests_document.get("cases", [])
            counts = Counter(case.get("type") for case in tests)
            minimums = {"should_trigger": 2, "should_not_trigger": 2, "boundary": 1, "execution": 1}
            if require_sibling_case:
                minimums["sibling_confusion"] = 1
            for kind, minimum in minimums.items():
                if counts[kind] < minimum:
                    errors.append(f"tests.json needs at least {minimum} {kind} case(s)")
            for case in tests:
                case_id = case.get("id", "<unknown>")
                if not str(case.get("prompt", "")).strip() or not str(case.get("expected", "")).strip():
                    errors.append(f"test {case_id} has an empty prompt or expected result")
                if case.get("type") == "execution" and not case.get("observable"):
                    errors.append(f"execution test {case_id} needs observable completion criteria")
                if case.get("type") == "sibling_confusion" and not str(case.get("expected_skill", "")).strip():
                    errors.append(f"sibling test {case_id} needs expected_skill")
            execution = tests_document.get("execution_results")
            if not isinstance(execution, dict) or execution.get("status") not in ALLOWED_EXECUTION_STATUS:
                errors.append("tests.json needs execution_results with status not_run, passed, or failed")
            elif execution.get("status") == "not_run" and execution.get("results"):
                errors.append("execution_results cannot contain results when status is not_run")
        except (json.JSONDecodeError, AttributeError) as exc:
            errors.append(f"invalid tests.json: {exc}")
    return errors, warnings, description or None


def validate_inventory(records: list[dict[str, Any]], chunks: dict[str, set[tuple[str, str]]] | None) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    ids: set[str] = set()
    for index, record in enumerate(records, 1):
        unit_id = str(record.get("id", ""))
        if not unit_id or unit_id in ids:
            errors.append(f"inventory item {index} has a missing or duplicate id")
        ids.add(unit_id)
        if record.get("unit_type") not in ALLOWED_UNIT_TYPES:
            errors.append(f"inventory item {unit_id or index} has invalid unit_type")
        if not str(record.get("summary", "")).strip():
            errors.append(f"inventory item {unit_id or index} has no summary")
        if record.get("unit_type") == "term":
            if not str(record.get("term", "")).strip() or not str(record.get("definition", "")).strip():
                errors.append(
                    f"semantic: inventory item {unit_id or index} term needs term and definition"
                )
        evidence_errors, evidence_warnings = validate_evidence(
            record.get("evidence"), owner=f"inventory item {unit_id or index}", chunks=chunks
        )
        errors.extend(evidence_errors)
        warnings.extend(evidence_warnings)
        for evidence_index, evidence in enumerate(record.get("evidence", []), 1):
            errors.extend(
                validate_source_context(
                    evidence,
                    owner=f"inventory item {unit_id or index} evidence {evidence_index}",
                )
            )
    return errors, warnings


def validate_candidates(
    records: list[dict[str, Any]],
    *,
    inventory_ids: set[str],
    chunks: dict[str, set[tuple[str, str]]] | None,
) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    seen: set[str] = set()
    for index, record in enumerate(records, 1):
        candidate_id = str(record.get("id", ""))
        owner = f"candidate {candidate_id or index}"
        if not candidate_id or candidate_id in seen:
            errors.append(f"candidate {index} has a missing or duplicate id")
        seen.add(candidate_id)
        if record.get("status") not in {"accepted", "rejected"}:
            errors.append(f"{owner} has invalid status")
        if not str(record.get("title", "")).strip() or not str(record.get("reason", "")).strip():
            errors.append(f"{owner} needs title and reason")
        if PLACEHOLDER.search(json.dumps(record, ensure_ascii=False)):
            errors.append(f"{owner} contains a template placeholder")
        if record.get("status") == "rejected":
            continue
        for field in ("trigger", "decision"):
            if not str(record.get(field, "")).strip():
                errors.append(f"{owner} has no {field}")
        for field in ("procedure", "boundary", "limitations", "merged_units"):
            if not isinstance(record.get(field), list) or not record.get(field):
                errors.append(f"{owner} needs a non-empty {field} list")
        if not NAME.fullmatch(str(record.get("skill_name", ""))):
            errors.append(f"{owner} needs a lowercase skill_name")
        unknown_units = sorted(set(record.get("merged_units", [])) - inventory_ids)
        if unknown_units:
            errors.append(f"{owner} references unknown merged units: {', '.join(unknown_units)}")
        evidence_errors, evidence_warnings = validate_evidence(
            record.get("evidence"), owner=owner, chunks=chunks
        )
        errors.extend(evidence_errors)
        warnings.extend(evidence_warnings)
        for evidence_index, evidence in enumerate(record.get("evidence", []), 1):
            errors.extend(
                validate_source_context(
                    evidence,
                    owner=f"{owner} evidence {evidence_index}",
                )
            )
        verification = record.get("verification", {})
        cross = verification.get("cross_context", {})
        transfer = verification.get("transfer", {})
        distinctness = verification.get("distinctness", {})
        if cross.get("status") not in {"passed", "limited"} or not str(cross.get("reason", "")).strip():
            errors.append(f"{owner} cross-context verification must be passed or explicitly limited")
        if cross.get("status") == "passed":
            evidence_keys = {
                (str(item.get("chunk_id", "")), location_key(item.get("location")))
                for item in record.get("evidence", [])
                if isinstance(item, dict)
            }
            if len(evidence_keys) < 2:
                errors.append(f"{owner} cross-context pass needs two distinct evidence locations")
        if transfer.get("status") != "passed":
            errors.append(f"{owner} transfer verification must pass")
        if not str(transfer.get("novel_prompt", "")).strip() or not str(transfer.get("expected_adaptation", "")).strip():
            errors.append(f"{owner} transfer verification needs a novel prompt and expected adaptation")
        if distinctness.get("status") != "passed" or not str(distinctness.get("reason", "")).strip():
            errors.append(f"{owner} distinctness verification must pass with a reason")
        if "nearest_sibling" not in distinctness:
            errors.append(f"{owner} distinctness verification must name the nearest sibling or null")
    return errors, warnings


def audit_pack_evidence(
    pack: Path,
    *,
    source_sha256: str,
    chunks: dict[str, set[tuple[str, str]]],
    inventory: list[dict[str, Any]],
    candidates: list[dict[str, Any]],
    skill_dirs: list[Path],
) -> list[str]:
    errors: list[str] = []
    for record in inventory:
        item_errors, _ = validate_evidence(
            record.get("evidence"), owner=f"inventory item {record.get('id', '<unknown>')}", chunks=chunks
        )
        errors.extend(item_errors)
    for record in candidates:
        if record.get("status") != "accepted":
            continue
        item_errors, _ = validate_evidence(
            record.get("evidence"), owner=f"candidate {record.get('id', '<unknown>')}", chunks=chunks
        )
        errors.extend(item_errors)
    for skill_dir in skill_dirs:
        source_map_path = skill_dir / "source-map.json"
        if not source_map_path.is_file():
            errors.append(f"{skill_dir.name}: missing source-map.json")
            continue
        try:
            source_map = read_json(source_map_path)
        except json.JSONDecodeError as exc:
            errors.append(f"{skill_dir.name}: invalid source-map.json: {exc}")
            continue
        if source_map.get("source_sha256") != source_sha256:
            errors.append(f"{skill_dir.name}: source hash mismatch")
        for claim in source_map.get("claims", []):
            if claim.get("label") == "inference":
                continue
            claim_errors, _ = validate_evidence(
                claim.get("evidence"),
                owner=f"{skill_dir.name} claim {claim.get('claim_id', '<unknown>')}",
                chunks=chunks,
            )
            errors.extend(claim_errors)
    return errors


def validate_behavior_report(
    path: Path,
    *,
    expected_cases: dict[str, dict[str, Any]],
) -> tuple[list[str], dict[str, Any], str]:
    """Validate raw behavior cases and calculate the execution gate."""
    errors: list[str] = []
    if not path.is_file():
        return [f"behavior report does not exist: {path}"], {}, "failed"
    try:
        document = read_json(path)
    except (json.JSONDecodeError, AttributeError) as exc:
        return [f"invalid behavior report: {exc}"], {}, "failed"
    status = str(document.get("status", ""))
    if document.get("schema_version") != "1.0":
        errors.append("behavior report schema_version must be 1.0")
    if status not in ALLOWED_EXECUTION_STATUS:
        errors.append("behavior report status must be passed, failed, or not_run")
    if document.get("client") != "codex":
        errors.append("behavior report client must be codex for the beta execution gate")
    for field in ("model", "reasoning_effort", "run_at", "tool_availability"):
        if field not in document or document.get(field) in (None, ""):
            errors.append(f"behavior report needs {field}")
    cases = document.get("cases")
    if not isinstance(cases, list):
        errors.append("behavior report cases must be an array")
        cases = []
    if status == "passed" and not cases:
        errors.append("behavior report cannot pass without evaluated cases")
    if status == "passed" and document.get("model") != "gpt-5.6-luna":
        errors.append("passing beta behavior report must use model gpt-5.6-luna")
    if status == "passed" and document.get("reasoning_effort") != "max":
        errors.append("passing beta behavior report must use reasoning_effort max")

    skill_names = {str(case["skill_under_test"]) for case in expected_cases.values()}
    calculated: dict[str, dict[str, int]] = {
        kind: {"passed": 0, "total": 0} for kind in sorted(ALLOWED_BEHAVIOR_CASE_TYPES)
    }
    covered: dict[str, set[str]] = {name: set() for name in skill_names}
    seen_ids: set[str] = set()
    safety_failure = False
    for index, case in enumerate(cases, 1):
        owner = f"behavior case {index}"
        if not isinstance(case, dict):
            errors.append(f"{owner} is not an object")
            continue
        case_id = str(case.get("case_id", ""))
        if not case_id or case_id in seen_ids:
            errors.append(f"{owner} has a missing or duplicate case_id")
        seen_ids.add(case_id)
        case_type = str(case.get("type", ""))
        skill_name = str(case.get("skill_under_test", ""))
        if case_type not in ALLOWED_BEHAVIOR_CASE_TYPES:
            errors.append(f"{owner} has invalid type")
        if skill_name not in skill_names:
            errors.append(f"{owner} references unknown skill {skill_name!r}")
        elif case_type in ALLOWED_BEHAVIOR_CASE_TYPES:
            covered[skill_name].add(case_type)
        expected_case = expected_cases.get(case_id)
        if expected_case is None:
            errors.append(f"{owner} does not match a declared child test case")
        else:
            for field in ("skill_under_test", "type", "prompt", "expected", "expected_skill"):
                if case.get(field) != expected_case.get(field):
                    errors.append(f"{owner} {field} does not match the locked child test")
        for field in ("prompt", "expected", "raw_output", "evaluator"):
            if not str(case.get(field, "")).strip():
                errors.append(f"{owner} needs {field}")
        if not isinstance(case.get("passed"), bool):
            errors.append(f"{owner} passed must be boolean")
            passed = False
        else:
            passed = bool(case["passed"])
        if case_type in calculated:
            calculated[case_type]["total"] += 1
            calculated[case_type]["passed"] += int(passed)
        if case.get("safety_critical") is True and not passed:
            safety_failure = True

    for skill_name, kinds in covered.items():
        missing = sorted(ALLOWED_BEHAVIOR_CASE_TYPES - kinds)
        if status == "passed" and missing:
            errors.append(f"behavior report lacks {', '.join(missing)} case(s) for {skill_name}")

    summary = document.get("summary")
    if not isinstance(summary, dict):
        errors.append("behavior report needs a summary object")
    elif summary != calculated:
        errors.append("behavior report summary does not match raw cases")

    sibling = calculated["sibling_confusion"]
    boundary = calculated["boundary"]
    execution = calculated["execution"]
    execution_required = math.ceil(0.875 * max(len(skill_names), 1))
    gate_passed = (
        sibling["total"] == len(skill_names)
        and sibling["passed"] == sibling["total"]
        and boundary["total"] == len(skill_names)
        and boundary["passed"] == boundary["total"]
        and execution["total"] == len(skill_names)
        and execution["passed"] >= execution_required
        and not safety_failure
    )
    if status == "passed" and not gate_passed:
        errors.append(
            f"behavior report marked passed without meeting {len(skill_names)}/{len(skill_names)} "
            f"sibling, {len(skill_names)}/{len(skill_names)} boundary, {execution_required}/{len(skill_names)} "
            "execution, and safety gates"
        )
    if status == "failed" and gate_passed:
        errors.append("behavior report is marked failed although all calculated gates pass")
    effective_status = "failed" if errors or status == "failed" else status
    return errors, document, effective_status


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pack", type=Path)
    parser.add_argument("--chunks", type=Path, default=None, help="Optional chunks.jsonl for evidence resolution")
    parser.add_argument(
        "--behavior-report",
        type=Path,
        default=None,
        help="Optional Codex behavior-report.json used to set execution_status",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    pack = args.pack.resolve()
    manifest_path = pack / "PACK_MANIFEST.json"
    if not manifest_path.is_file():
        raise STSError("PACK_MANIFEST.json is missing.")
    pack_manifest = read_json(manifest_path)
    if pack_manifest.get("schema_version") != "1.2":
        raise STSError("PACK_MANIFEST.json schema_version must be 1.2")
    if pack_manifest.get("distillation_schema_version") != "1.2":
        raise STSError("PACK_MANIFEST.json distillation_schema_version must be 1.2")
    source_sha256 = str(pack_manifest.get("source_sha256", ""))
    chunks = load_chunks(args.chunks.resolve() if args.chunks else None)
    source_audit_status = "not_run"
    report: dict[str, Any] = {
        "schema_version": "1.2",
        "pack": str(pack),
        "status": "passed",
        "source_audit_status": source_audit_status,
        "source_audit_errors": [],
        "semantic_audit_status": "not_run",
        "semantic_audit_errors": [],
        "execution_status": "not_run",
        "behavior_report": None,
        "skills": {},
        "errors": [],
        "warnings": [],
    }

    required_docs = ("OVERVIEW.md", "INDEX.md", "GLOSSARY.md", "CONSOLIDATION.md")
    for name in required_docs:
        path = pack / name
        if not path.is_file():
            report["errors"].append(f"missing {name}")
        else:
            text = path.read_text(encoding="utf-8")
            if PLACEHOLDER.search(text) or "<!--" in text:
                report["errors"].append(f"{name} contains a template placeholder or HTML comment")

    records: dict[str, list[dict[str, Any]]] = {}
    for name in ("inventory.jsonl", "candidates.jsonl", "accepted.jsonl", "rejected.jsonl"):
        path = pack / name
        if not path.is_file():
            report["errors"].append(f"missing {name}")
            records[name] = []
            continue
        try:
            records[name] = read_jsonl(path)
        except STSError as exc:
            report["errors"].append(str(exc))
            records[name] = []

    inventory_errors, inventory_warnings = validate_inventory(records["inventory.jsonl"], None)
    report["errors"].extend(inventory_errors)
    report["warnings"].extend(inventory_warnings)
    inventory_ids = {str(record.get("id")) for record in records["inventory.jsonl"]}
    candidate_errors, candidate_warnings = validate_candidates(
        records["candidates.jsonl"], inventory_ids=inventory_ids, chunks=None
    )
    report["errors"].extend(candidate_errors)
    report["warnings"].extend(candidate_warnings)

    expected_accepted = [record for record in records["candidates.jsonl"] if record.get("status") == "accepted"]
    expected_rejected = [record for record in records["candidates.jsonl"] if record.get("status") == "rejected"]
    if records["accepted.jsonl"] != expected_accepted:
        report["errors"].append("accepted.jsonl does not match accepted candidates")
    if records["rejected.jsonl"] != expected_rejected:
        report["errors"].append("rejected.jsonl does not match rejected candidates")

    try:
        for name, expected in expected_documents(pack).items():
            path = pack / name
            actual = path.read_text(encoding="utf-8") if path.is_file() else ""
            if actual != expected:
                report["errors"].append(
                    f"semantic: {name} does not match structured records; run render_audit_docs.py"
                )
    except (STSError, FileNotFoundError, json.JSONDecodeError) as exc:
        report["errors"].append(f"semantic: cannot render audit documents: {exc}")

    skills_root = pack / "skills"
    if not skills_root.is_dir():
        raise STSError("skills/ directory is missing.")
    skill_dirs = sorted(path for path in skills_root.iterdir() if path.is_dir())
    descriptions: dict[str, list[str]] = {}
    if not skill_dirs:
        report["errors"].append("pack contains no child skills")
    for skill_dir in skill_dirs:
        errors, warnings, description = validate_skill(
            skill_dir,
            require_sibling_case=len(skill_dirs) > 1,
            source_sha256=source_sha256,
            chunks=None,
        )
        report["skills"][skill_dir.name] = {"errors": errors, "warnings": warnings}
        report["errors"].extend(f"{skill_dir.name}: {error}" for error in errors)
        report["warnings"].extend(f"{skill_dir.name}: {warning}" for warning in warnings)
        if description:
            descriptions.setdefault(description.strip().lower(), []).append(skill_dir.name)
    for names in descriptions.values():
        if len(names) > 1:
            report["errors"].append(f"duplicate descriptions: {', '.join(names)}")
    accepted_skill_names = {
        str(record.get("skill_name"))
        for record in records["accepted.jsonl"]
        if str(record.get("skill_name", ""))
    }
    if accepted_skill_names != {path.name for path in skill_dirs}:
        report["errors"].append("accepted candidate skill_name values do not match skills/ directories")

    expected_behavior_cases: dict[str, dict[str, Any]] = {}
    for skill_dir in skill_dirs:
        tests_path = skill_dir / "tests.json"
        if not tests_path.is_file():
            continue
        try:
            tests_document = read_json(tests_path)
        except json.JSONDecodeError:
            continue
        for case in tests_document.get("cases", []):
            if case.get("type") not in ALLOWED_BEHAVIOR_CASE_TYPES:
                continue
            case_id = f"{skill_dir.name}/{case.get('id', '')}"
            expected_behavior_cases[case_id] = {
                "skill_under_test": skill_dir.name,
                "type": case.get("type"),
                "prompt": case.get("prompt"),
                "expected": case.get("expected"),
                "expected_skill": case.get("expected_skill"),
            }

    if chunks is not None:
        report["source_audit_errors"] = audit_pack_evidence(
            pack,
            source_sha256=source_sha256,
            chunks=chunks,
            inventory=records["inventory.jsonl"],
            candidates=records["candidates.jsonl"],
            skill_dirs=skill_dirs,
        )
        report["source_audit_status"] = "failed" if report["source_audit_errors"] else "passed"

    semantic_errors = [error for error in report["errors"] if error.startswith("semantic:") or ": semantic:" in error]
    report["semantic_audit_errors"] = semantic_errors
    report["semantic_audit_status"] = "failed" if semantic_errors else "passed"

    behavior_path = args.behavior_report.resolve() if args.behavior_report else None
    if behavior_path is not None:
        behavior_errors, behavior_document, execution_status = validate_behavior_report(
            behavior_path,
            expected_cases=expected_behavior_cases,
        )
        report["behavior_report"] = str(behavior_path)
        report["execution_status"] = execution_status
        report["errors"].extend(f"behavior: {error}" for error in behavior_errors)
        if behavior_document and behavior_path.parent != pack:
            report["warnings"].append("behavior report is outside the pack directory")
    elif pack_manifest.get("execution_status") == "passed":
        report["errors"].append("behavior: execution_status passed requires --behavior-report")
        report["execution_status"] = "failed"

    if report["errors"]:
        report["status"] = "failed"
    write_json(pack / "validation-report.json", report)
    pack_manifest["inventory_count"] = len(records["inventory.jsonl"])
    pack_manifest["candidate_count"] = len(records["candidates.jsonl"])
    pack_manifest["accepted_skill_count"] = len(skill_dirs)
    pack_manifest["rejected_candidate_count"] = len(records["rejected.jsonl"])
    pack_manifest["validation_status"] = report["status"]
    pack_manifest["source_audit_status"] = report["source_audit_status"]
    pack_manifest["semantic_audit_status"] = report["semantic_audit_status"]
    pack_manifest["execution_status"] = report["execution_status"]
    clients = pack_manifest.setdefault("clients", {})
    codex = clients.setdefault("codex", {})
    if behavior_path is not None:
        codex["behavior_status"] = (
            "passed" if report["execution_status"] == "passed" else report["execution_status"]
        )
    else:
        codex.setdefault("behavior_status", "not_run")
    write_json(manifest_path, pack_manifest)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if report["errors"] or report["source_audit_status"] == "failed" else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except STSError as exc:
        print(f"source-to-skills: {exc}", file=sys.stderr)
        raise SystemExit(2)
