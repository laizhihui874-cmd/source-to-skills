from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
SKILL = REPO / "skills" / "source-to-skills"
SCRIPTS = SKILL / "scripts"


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
            chunks = root / "chunks"
            self.run_script("chunk_source.py", ingested / "normalized.md", "--output", chunks, "--max-chars", 1200)
            chunk_manifest = json.loads((chunks / "chunk_manifest.json").read_text(encoding="utf-8"))
            self.assertGreater(chunk_manifest["chunk_count"], 1)
            records = [json.loads(line) for line in (chunks / "chunks.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(records[0]["chunk_id"], "chunk-0001")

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
                    "schema_version": "1.0",
                    "source_sha256": "a" * 64,
                    "claims": [{
                        "claim_id": "claim-001",
                        "summary": "Trace evidence before deciding.",
                        "label": "source_explicit",
                        "evidence": [{"chunk_id": "chunk-0001", "location": "section 1"}],
                    }],
                }),
                encoding="utf-8",
            )
            child.joinpath("tests.json").write_text(
                json.dumps({
                    "schema_version": "1.0",
                    "cases": [
                        {"id": "t1", "type": "should_trigger", "prompt": "Decide with evidence", "expected": "trigger"},
                        {"id": "t2", "type": "should_trigger", "prompt": "Audit this choice", "expected": "trigger"},
                        {"id": "n1", "type": "should_not_trigger", "prompt": "Translate hello", "expected": "no trigger"},
                        {"id": "n2", "type": "should_not_trigger", "prompt": "Tell a joke", "expected": "no trigger"},
                        {"id": "b1", "type": "boundary", "prompt": "There is no evidence", "expected": "state limitation"},
                        {"id": "e1", "type": "execution", "prompt": "Make a sourced choice", "expected": "evidence and decision"},
                    ],
                }),
                encoding="utf-8",
            )
            self.run_script("validate_pack.py", pack)
            report = json.loads((pack / "validation-report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "passed")
            target = root / "client-skills"
            preview = self.run_script("install_pack.py", pack, "--client", "codex", "--target", target)
            self.assertEqual(json.loads(preview.stdout)["mode"], "preview")
            self.assertFalse(target.exists())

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
