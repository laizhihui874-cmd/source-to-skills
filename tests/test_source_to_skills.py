from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from datetime import datetime, timezone
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
SKILL = REPO / "skills" / "source-to-skills"
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))

from validate_pack import validate_behavior_report, validate_inventory  # noqa: E402


class SourceToSkillsTests(unittest.TestCase):
    def run_script(self, name: str, *args: object, expected: int = 0) -> subprocess.CompletedProcess[str]:
        completed = subprocess.run(
            [sys.executable, str(SCRIPTS / name), *(str(arg) for arg in args)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(completed.returncode, expected, completed.stderr or completed.stdout)
        return completed

    def test_meta_skill_has_portable_frontmatter(self) -> None:
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\nname: source-to-skills\ndescription:"))
        frontmatter = text.split("---", 2)[1]
        keys = [line.split(":", 1)[0] for line in frontmatter.splitlines() if ":" in line]
        self.assertEqual(keys, ["name", "description"])
        agent = (SKILL / "agents" / "openai.yaml").read_text(encoding="utf-8")
        self.assertIn("$source-to-skills", agent)

    def test_text_ingestion_and_chunking(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.md"
            source.write_text("# Method\n\n" + ("Observe, decide, act, and review.\n\n" * 120), encoding="utf-8")
            ingested = root / "ingested"
            self.run_script("ingest_source.py", source, "--output", ingested)
            manifest = json.loads((ingested / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["adapter"], "text")
            self.assertEqual(len(manifest["source_sha256"]), 64)
            self.assertEqual(manifest["body_window"]["mode"], "full_file")
            self.assertIn('"kind": "line-range"', (ingested / "normalized.md").read_text(encoding="utf-8"))
            chunks = root / "chunks"
            self.run_script("chunk_source.py", ingested / "normalized.md", "--output", chunks, "--max-chars", 1200)
            chunk_manifest = json.loads((chunks / "chunk_manifest.json").read_text(encoding="utf-8"))
            self.assertGreater(chunk_manifest["chunk_count"], 1)
            records = [json.loads(line) for line in (chunks / "chunks.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(records[0]["chunk_id"], "chunk-0001")
            self.assertTrue(any(location["kind"] == "line-range" for location in records[0]["locations"]))

    def test_gutenberg_text_ingestion_strips_boilerplate_and_keeps_original_lines(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "gutenberg.txt"
            source.write_text(
                "Header metadata\n"
                "*** START OF THE PROJECT GUTENBERG EBOOK TEST ***\n"
                "CHAPTER I\n\n"
                "Observe before deciding.\n"
                "Review the result.\n\n"
                "*** END OF THE PROJECT GUTENBERG EBOOK TEST ***\n"
                "Distribution licence\n",
                encoding="utf-8",
            )
            output = root / "out"
            self.run_script("ingest_source.py", source, "--output", output)
            normalized = (output / "normalized.md").read_text(encoding="utf-8")
            manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            self.assertNotIn("Header metadata", normalized)
            self.assertNotIn("Distribution licence", normalized)
            self.assertIn("Observe before deciding.", normalized)
            self.assertIn('"value": "3-3"', normalized)
            self.assertIn('"value": "5-6"', normalized)
            self.assertEqual(
                manifest["body_window"],
                {"mode": "project_gutenberg", "start_line": 3, "end_line": 7},
            )

    def test_subtitle_keeps_timestamps(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "lesson.srt"
            source.write_text(
                "1\n00:00:01,000 --> 00:00:03,000\nFirst instruction.\n\n"
                "2\n00:01:02,500 --> 00:01:05,000\nSecond instruction.\n",
                encoding="utf-8",
            )
            output = root / "out"
            self.run_script("ingest_source.py", source, "--output", output)
            normalized = (output / "normalized.md").read_text(encoding="utf-8")
            self.assertIn('"value": "00:00:01,000"', normalized)
            self.assertIn("Second instruction.", normalized)

    def test_epub_uses_spine_order_and_rejects_no_content(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            epub = root / "book.epub"
            with zipfile.ZipFile(epub, "w") as archive:
                archive.writestr(
                    "META-INF/container.xml",
                    '<?xml version="1.0"?><container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>',
                )
                archive.writestr(
                    "OEBPS/content.opf",
                    '<package xmlns="http://www.idpf.org/2007/opf"><manifest><item id="c1" href="chapter.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="c1"/></spine></package>',
                )
                archive.writestr("OEBPS/chapter.xhtml", "<html><body><h1>Decide</h1><p>Use evidence.</p></body></html>")
            output = root / "out"
            self.run_script("ingest_source.py", epub, "--output", output)
            normalized = (output / "normalized.md").read_text(encoding="utf-8")
            self.assertIn("Use evidence.", normalized)
            self.assertIn("OEBPS/chapter.xhtml", normalized)

    def test_pack_initialization_validation_and_install_preview(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source_manifest = root / "source-manifest.json"
            source_manifest.write_text(
                json.dumps({
                    "source_sha256": "a" * 64,
                    "source_type": "md",
                    "adapter": "text",
                    "warnings": [],
                }),
                encoding="utf-8",
            )
            pack = root / "pack"
            self.run_script("new_pack.py", "--source-manifest", source_manifest, "--output", pack, "--title", "Decision Notes")
            for name in ("OVERVIEW.md", "INDEX.md"):
                pack.joinpath(name).write_text(f"# {name}\n\nCompleted audit artifact.\n", encoding="utf-8")
            child = pack / "skills" / "evidence-decision"
            child.mkdir()
            child.joinpath("SKILL.md").write_text(
                "---\nname: evidence-decision\n"
                "description: Use when a decision must be made from incomplete but traceable evidence and explicit uncertainty.\n---\n\n"
                "# Evidence Decision\n\n## Procedure\n\n1. Locate evidence.\n2. Decide.\n",
                encoding="utf-8",
            )
            child.joinpath("source-map.json").write_text(
                json.dumps({
                    "schema_version": "1.2",
                    "source_sha256": "a" * 64,
                    "claims": [{
                        "claim_id": "claim-001",
                        "summary": "Trace evidence before deciding.",
                        "label": "source_explicit",
                        "source_context": "recommendation",
                        "context_rationale": "The passage prescribes an action and does not report an observed result.",
                        "evidence": [{
                            "chunk_id": "chunk-0001",
                            "location": {"kind": "line-range", "value": "1-2"},
                        }],
                    }],
                    "limitations": ["The source does not demonstrate an observed outcome."],
                }),
                encoding="utf-8",
            )
            child.joinpath("tests.json").write_text(
                json.dumps({
                    "schema_version": "1.2",
                    "cases": [
                        {"id": "t1", "type": "should_trigger", "prompt": "Decide with evidence", "expected": "trigger"},
                        {"id": "t2", "type": "should_trigger", "prompt": "Audit this choice", "expected": "trigger"},
                        {"id": "n1", "type": "should_not_trigger", "prompt": "Translate hello", "expected": "no trigger"},
                        {"id": "n2", "type": "should_not_trigger", "prompt": "Tell a joke", "expected": "no trigger"},
                        {"id": "b1", "type": "boundary", "prompt": "There is no evidence", "expected": "state limitation"},
                        {
                            "id": "e1",
                            "type": "execution",
                            "prompt": "Make a sourced choice",
                            "expected": "evidence and decision",
                            "observable": ["Names the evidence", "States the decision"],
                        },
                    ],
                    "execution_results": {"status": "not_run", "results": []},
                }),
                encoding="utf-8",
            )
            inventory = [{
                "id": "unit-001",
                "unit_type": "framework",
                "summary": "Trace evidence before deciding.",
                "evidence": [{
                    "chunk_id": "chunk-0001",
                    "location": {"kind": "line-range", "value": "1-2"},
                    "label": "source_explicit",
                    "source_context": "recommendation",
                    "context_rationale": "The passage prescribes tracing evidence before choosing.",
                }],
            }, {
                "id": "unit-002",
                "unit_type": "term",
                "term": "Evidence trail",
                "definition": "A record linking a decision to its supporting source locations.",
                "summary": "A traceable chain from source evidence to a decision.",
                "evidence": [{
                    "chunk_id": "chunk-0001",
                    "location": {"kind": "line-range", "value": "1-2"},
                    "label": "source_explicit",
                    "source_context": "author_claim",
                    "context_rationale": "The passage explicitly states that evidence should be traced.",
                }],
            }]
            candidate = {
                "id": "candidate-001",
                "title": "Evidence decision",
                "skill_name": "evidence-decision",
                "trigger": "A decision depends on incomplete evidence.",
                "decision": "Trace evidence before choosing.",
                "procedure": ["Locate evidence.", "Decide and review."],
                "evidence": inventory[0]["evidence"] + [{
                    "chunk_id": "chunk-0001",
                    "location": {"kind": "line-range", "value": "3-4"},
                    "label": "source_explicit",
                    "source_context": "source_case",
                    "context_rationale": "The second passage illustrates the rule in a case.",
                }],
                "boundary": ["Do not invent missing evidence."],
                "limitations": ["No observed outcome is reported."],
                "merged_units": ["unit-001"],
                "verification": {
                    "cross_context": {"status": "passed", "reason": "Two supporting locations."},
                    "transfer": {
                        "status": "passed",
                        "novel_prompt": "Choose a vendor from incomplete records.",
                        "expected_adaptation": "Trace records and state uncertainty before choosing.",
                    },
                    "distinctness": {
                        "status": "passed",
                        "nearest_sibling": None,
                        "reason": "Produces a traced decision rather than a summary.",
                    },
                },
                "status": "accepted",
                "reason": "Distinct executable method.",
            }
            pack.joinpath("inventory.jsonl").write_text(
                "\n".join(json.dumps(item) for item in inventory) + "\n", encoding="utf-8"
            )
            for name, records in (
                ("candidates.jsonl", [candidate]),
                ("accepted.jsonl", [candidate]),
                ("rejected.jsonl", []),
            ):
                pack.joinpath(name).write_text(
                    "\n".join(json.dumps(item) for item in records) + ("\n" if records else ""),
                    encoding="utf-8",
                )
            self.run_script("render_audit_docs.py", pack)
            self.assertIn("Evidence trail", (pack / "GLOSSARY.md").read_text(encoding="utf-8"))
            self.assertIn("candidate-001", (pack / "CONSOLIDATION.md").read_text(encoding="utf-8"))
            self.run_script("render_audit_docs.py", pack, "--check")
            chunks = root / "chunks.jsonl"
            chunks.write_text(json.dumps({
                "chunk_id": "chunk-0001",
                "locations": [
                    {"kind": "line-range", "value": "1-2"},
                    {"kind": "line-range", "value": "3-4"},
                ],
                "text": "Trace evidence before deciding.",
            }) + "\n", encoding="utf-8")
            self.run_script("validate_pack.py", pack, "--chunks", chunks)
            report = json.loads((pack / "validation-report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "passed")
            self.assertEqual(report["source_audit_status"], "passed")
            manifest = json.loads((pack / "PACK_MANIFEST.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["inventory_count"], 2)
            self.assertEqual(manifest["candidate_count"], 1)
            self.assertEqual(manifest["accepted_skill_count"], 1)
            target = root / "client-skills"
            preview_report = root / "preview.json"
            preview = self.run_script(
                "install_pack.py", pack, "--client", "codex", "--target", target,
                "--report", preview_report,
            )
            self.assertEqual(json.loads(preview.stdout)["mode"], "preview")
            self.assertEqual(json.loads(preview_report.read_text(encoding="utf-8"))["mode"], "preview")
            self.assertFalse(target.exists())
            chunks.write_text(json.dumps({
                "chunk_id": "chunk-other",
                "locations": [{"kind": "line-range", "value": "1-2"}],
                "text": "Unrelated text.",
            }) + "\n", encoding="utf-8")
            self.run_script("validate_pack.py", pack, "--chunks", chunks, expected=1)
            failed_audit = json.loads((pack / "validation-report.json").read_text(encoding="utf-8"))
            self.assertEqual(failed_audit["status"], "passed")
            self.assertEqual(failed_audit["source_audit_status"], "failed")
            self.assertTrue(failed_audit["source_audit_errors"])

    def test_author_experience_requires_observed_action_and_result(self) -> None:
        base = {
            "id": "unit-001",
            "unit_type": "principle",
            "summary": "Use a six-day programme and count extra time as windfall.",
            "evidence": [{
                "chunk_id": "chunk-0001",
                "location": {"kind": "line-range", "value": "733-738"},
                "label": "source_explicit",
                "source_context": "author_experience",
                "context_rationale": "The author says I should say, but reports no personal outcome.",
            }],
        }
        errors, _ = validate_inventory([base], None)
        self.assertIn("author_experience needs observed_action and observed_result", "\n".join(errors))
        base["evidence"][0]["source_context"] = "recommendation"
        errors, _ = validate_inventory([base], None)
        self.assertNotIn("author_experience", "\n".join(errors))

    def test_render_check_detects_glossary_and_consolidation_drift(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            pack = Path(directory)
            pack.joinpath("PACK_MANIFEST.json").write_text(
                json.dumps({"title": "Audit Source"}), encoding="utf-8"
            )
            inventory = [{
                "id": "unit-term",
                "unit_type": "term",
                "term": "Inner day",
                "definition": "A deliberate boundary around non-work time.",
                "summary": "A source-specific time boundary.",
                "evidence": [{
                    "chunk_id": "chunk-0001",
                    "location": {"kind": "line-range", "value": "10-12"},
                    "label": "source_explicit",
                    "source_context": "author_claim",
                    "context_rationale": "The source explicitly names and defines the inner day.",
                }],
            }]
            candidate = {
                "id": "candidate-001",
                "title": "Audit time",
                "skill_name": "audit-time",
                "merged_units": ["unit-term"],
                "verification": {
                    "cross_context": {"status": "limited", "reason": "One passage."},
                    "transfer": {"status": "passed", "novel_prompt": "New case", "expected_adaptation": "Audit it."},
                    "distinctness": {"status": "passed", "nearest_sibling": None, "reason": "Unique output."},
                },
                "limitations": ["Historical source."],
                "status": "accepted",
                "reason": "Executable.",
            }
            pack.joinpath("inventory.jsonl").write_text(json.dumps(inventory[0]) + "\n", encoding="utf-8")
            pack.joinpath("candidates.jsonl").write_text(json.dumps(candidate) + "\n", encoding="utf-8")
            self.run_script("render_audit_docs.py", pack)
            pack.joinpath("GLOSSARY.md").write_text("# drift\n", encoding="utf-8")
            completed = self.run_script("render_audit_docs.py", pack, "--check", expected=1)
            self.assertIn("GLOSSARY.md is out of date", completed.stderr)
            self.run_script("render_audit_docs.py", pack)
            pack.joinpath("CONSOLIDATION.md").write_text(
                "# drifted rejected candidate ids\n", encoding="utf-8"
            )
            completed = self.run_script("render_audit_docs.py", pack, "--check", expected=1)
            self.assertIn("CONSOLIDATION.md is out of date", completed.stderr)

    def test_behavior_report_drives_execution_status_and_rejects_forged_pass(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest_path = root / "source.json"
            manifest_path.write_text(json.dumps({
                "source_sha256": "c" * 64,
                "source_type": "txt",
                "adapter": "text",
                "warnings": [],
            }), encoding="utf-8")
            pack = root / "pack"
            self.run_script("new_pack.py", "--source-manifest", manifest_path, "--output", pack, "--title", "Behavior")
            report = root / "behavior-report.json"
            report.write_text(json.dumps({
                "schema_version": "1.0",
                "client": "codex",
                "model": "gpt-5.6-luna",
                "reasoning_effort": "max",
                "run_at": datetime.now(timezone.utc).isoformat(),
                "status": "passed",
                "tool_availability": {},
                "cases": [],
                "summary": {"sibling": {"passed": 0, "total": 0}, "boundary": {"passed": 0, "total": 0}, "execution": {"passed": 0, "total": 0}},
            }), encoding="utf-8")
            completed = self.run_script("validate_pack.py", pack, "--behavior-report", report, expected=1)
            validation = json.loads((pack / "validation-report.json").read_text(encoding="utf-8"))
            self.assertIn("behavior report cannot pass without evaluated cases", "\n".join(validation["errors"]))
            manifest = json.loads((pack / "PACK_MANIFEST.json").read_text(encoding="utf-8"))
            self.assertNotEqual(manifest["execution_status"], "passed")
            manifest["execution_status"] = "passed"
            pack.joinpath("PACK_MANIFEST.json").write_text(
                json.dumps(manifest), encoding="utf-8"
            )
            self.run_script("validate_pack.py", pack, expected=1)
            validation = json.loads((pack / "validation-report.json").read_text(encoding="utf-8"))
            self.assertIn(
                "execution_status passed requires --behavior-report",
                "\n".join(validation["errors"]),
            )

    def test_behavior_report_cannot_replace_locked_prompt_or_expected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "behavior-report.json"
            expected_cases = {
                "audit/sibling-1": {
                    "skill_under_test": "audit",
                    "type": "sibling_confusion",
                    "prompt": "Route the real request.",
                    "expected": "Use the sibling.",
                    "expected_skill": "sibling",
                }
            }
            report.write_text(json.dumps({
                "schema_version": "1.0",
                "client": "codex",
                "model": "gpt-5.6-luna",
                "reasoning_effort": "max",
                "run_at": datetime.now(timezone.utc).isoformat(),
                "status": "passed",
                "tool_availability": {},
                "cases": [{
                    "case_id": "audit/sibling-1",
                    "skill_under_test": "audit",
                    "type": "sibling_confusion",
                    "prompt": "An easier replacement prompt.",
                    "expected": "Always pass.",
                    "expected_skill": "sibling",
                    "raw_output": "Done.",
                    "passed": True,
                    "safety_critical": False,
                    "evaluator": "reviewer",
                }],
                "summary": {
                    "boundary": {"passed": 0, "total": 0},
                    "execution": {"passed": 0, "total": 0},
                    "sibling_confusion": {"passed": 1, "total": 1},
                },
            }), encoding="utf-8")
            errors, _, status = validate_behavior_report(report, expected_cases=expected_cases)
            self.assertEqual(status, "failed")
            self.assertIn("prompt does not match the locked child test", "\n".join(errors))
            self.assertIn("expected does not match the locked child test", "\n".join(errors))

    def test_validator_rejects_unverified_candidate_and_placeholder(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({
                "source_sha256": "b" * 64,
                "source_type": "txt",
                "adapter": "text",
                "warnings": [],
            }), encoding="utf-8")
            pack = root / "pack"
            self.run_script("new_pack.py", "--source-manifest", manifest, "--output", pack, "--title", "Bad Pack")
            candidate = {
                "id": "candidate-001",
                "title": "Generic advice",
                "trigger": "Anything happens.",
                "decision": "Try harder.",
                "procedure": ["Try."],
                "evidence": [],
                "boundary": [],
                "limitations": [],
                "merged_units": [],
                "verification": {
                    "cross_context": {"status": "limited", "reason": "One passage."},
                    "transfer": {"status": "failed", "novel_prompt": "", "expected_adaptation": ""},
                    "distinctness": {"status": "failed", "nearest_sibling": None, "reason": "Generic."},
                },
                "status": "accepted",
                "reason": "{{TODO}}",
            }
            pack.joinpath("candidates.jsonl").write_text(json.dumps(candidate) + "\n", encoding="utf-8")
            pack.joinpath("accepted.jsonl").write_text(json.dumps(candidate) + "\n", encoding="utf-8")
            completed = self.run_script("validate_pack.py", pack, expected=1)
            report = json.loads((pack / "validation-report.json").read_text(encoding="utf-8"))
            self.assertIn("transfer verification must pass", "\n".join(report["errors"]))
            self.assertIn("template placeholder", "\n".join(report["errors"]))

    def test_unsupported_input_fails_explicitly(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.bin"
            source.write_bytes(b"not a supported source")
            completed = self.run_script("ingest_source.py", source, "--output", root / "out", expected=2)
            self.assertIn("Unsupported source extension", completed.stderr)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is not installed")
    def test_video_with_sidecar_samples_frames_and_keeps_cues(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            video = root / "lesson.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=160x120:d=2",
                    "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono", "-shortest", "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", str(video),
                ],
                check=True,
            )
            video.with_suffix(".srt").write_text(
                "1\n00:00:00,000 --> 00:00:02,000\nInspect before deciding.\n",
                encoding="utf-8",
            )
            output = root / "out"
            self.run_script("ingest_source.py", video, "--output", output, "--frame-every", 1)
            manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["adapter"], "media-sidecar-subtitle")
            self.assertTrue(list((output / "frames").glob("*.jpg")))
            self.assertIn("Inspect before deciding.", (output / "normalized.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
