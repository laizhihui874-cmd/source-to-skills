#!/usr/bin/env python3
"""Normalize supported documents and media into traceable Markdown."""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import shlex
import shutil
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath

from _common import STSError, command_exists, read_text_lossy, run, sha256_file, write_json


TEXT_EXTENSIONS = {".txt", ".md", ".markdown", ".rst", ".csv", ".json"}
HTML_EXTENSIONS = {".html", ".htm", ".xhtml"}
SUBTITLE_EXTENSIONS = {".srt", ".vtt"}
AUDIO_EXTENSIONS = {".mp3", ".m4a", ".wav", ".flac", ".aac", ".ogg", ".opus"}
VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v"}
GUTENBERG_START = re.compile(r"^\s*\*\*\*\s*START OF (?:THE|THIS) PROJECT GUTENBERG EBOOK\b.*\*\*\*\s*$", re.IGNORECASE)
GUTENBERG_END = re.compile(r"^\s*\*\*\*\s*END OF (?:THE|THIS) PROJECT GUTENBERG EBOOK\b.*\*\*\*\s*$", re.IGNORECASE)


class TextExtractor(HTMLParser):
    """Small dependency-free HTML text extractor."""

    BREAK_TAGS = {"p", "div", "section", "article", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.ignored_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "svg"}:
            self.ignored_depth += 1
        elif not self.ignored_depth and tag in self.BREAK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "svg"} and self.ignored_depth:
            self.ignored_depth -= 1
        elif not self.ignored_depth and tag in self.BREAK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.ignored_depth:
            self.parts.append(data)

    def text(self) -> str:
        value = html.unescape("".join(self.parts))
        value = re.sub(r"[ \t]+", " ", value)
        value = re.sub(r"\n\s*\n\s*\n+", "\n\n", value)
        return value.strip()


def html_to_text(value: str) -> str:
    parser = TextExtractor()
    parser.feed(value)
    return parser.text()


def location_marker(kind: str, value: str) -> str:
    payload = json.dumps({"kind": kind, "value": value}, ensure_ascii=False)
    return f"<!-- sts:loc={payload} -->"


def fetch_url(url: str, work: Path, warnings: list[str]) -> Path:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise STSError("Only HTTP(S) URLs are supported.")
    download_dir = work / "download"
    download_dir.mkdir(parents=True, exist_ok=True)
    if command_exists("yt-dlp"):
        output_template = str(download_dir / "source.%(ext)s")
        run(["yt-dlp", "--no-playlist", "--write-subs", "--write-auto-subs", "--sub-langs", "all,-live_chat", "-o", output_template, url])
        files = [p for p in download_dir.iterdir() if p.is_file() and p.suffix.lower() not in SUBTITLE_EXTENSIONS]
        if files:
            return max(files, key=lambda item: item.stat().st_size)
        subtitles = [p for p in download_dir.iterdir() if p.suffix.lower() in SUBTITLE_EXTENSIONS]
        if subtitles:
            warnings.append("URL produced subtitles but no media; ingesting the subtitle file.")
            return subtitles[0]
    target_name = Path(urllib.parse.unquote(parsed.path)).name or "downloaded-source"
    target = download_dir / target_name
    request = urllib.request.Request(url, headers={"User-Agent": "source-to-skills/0.1"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response, target.open("wb") as output:
            shutil.copyfileobj(response, output)
    except Exception as exc:
        raise STSError(f"Could not download URL: {exc}") from exc
    return target


def text_body_window(lines: list[str]) -> tuple[int, int, dict[str, int | str]]:
    """Return a safe body slice and its original 1-based line window."""
    start_marker = next((index for index, line in enumerate(lines) if GUTENBERG_START.match(line)), None)
    if start_marker is None:
        return 0, len(lines), {"mode": "full_file", "start_line": 1, "end_line": len(lines)}
    end_marker = next(
        (index for index, line in enumerate(lines[start_marker + 1 :], start_marker + 1) if GUTENBERG_END.match(line)),
        None,
    )
    if end_marker is None:
        return 0, len(lines), {"mode": "full_file", "start_line": 1, "end_line": len(lines)}
    body_start = start_marker + 1
    body_end = end_marker
    return body_start, body_end, {
        "mode": "project_gutenberg",
        "start_line": body_start + 1,
        "end_line": body_end,
    }


def line_located_paragraphs(lines: list[str], *, first_line: int) -> list[str]:
    sections: list[str] = []
    block: list[str] = []
    block_start = first_line

    def flush(end_line: int) -> None:
        nonlocal block
        if not block:
            return
        sections.append(
            f"{location_marker('line-range', f'{block_start}-{end_line}')}\n\n"
            + "\n".join(block).rstrip()
        )
        block = []

    for offset, line in enumerate(lines):
        line_number = first_line + offset
        if not line.strip():
            flush(line_number - 1)
            continue
        if not block:
            block_start = line_number
        block.append(line)
    flush(first_line + len(lines) - 1)
    return sections


def extract_text(path: Path) -> tuple[str, dict]:
    value, encoding = read_text_lossy(path)
    lines = value.replace("\r\n", "\n").replace("\r", "\n").splitlines()
    body_start, body_end, body_window = text_body_window(lines)
    sections = line_located_paragraphs(lines[body_start:body_end], first_line=body_start + 1)
    if not sections:
        raise STSError(f"No readable text content was found in {path.name}.")
    normalized = f"{location_marker('file', path.name)}\n\n" + "\n\n".join(sections) + "\n"
    return normalized, {"adapter": "text", "encoding": encoding, "body_window": body_window}


def extract_html(path: Path) -> tuple[str, dict]:
    value, encoding = read_text_lossy(path)
    text = html_to_text(value)
    return f"{location_marker('file', path.name)}\n\n{text}\n", {"adapter": "html", "encoding": encoding}


def extract_subtitle(path: Path) -> tuple[str, dict]:
    value, encoding = read_text_lossy(path)
    value = value.replace("\r\n", "\n")
    blocks = re.split(r"\n\s*\n", value.strip())
    sections: list[str] = []
    timestamp_pattern = re.compile(r"(?P<start>\d{1,2}:\d{2}(?::\d{2})?[.,]\d{3})\s*-->\s*(?P<end>\d{1,2}:\d{2}(?::\d{2})?[.,]\d{3})")
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if not lines or lines[0].upper().startswith("WEBVTT"):
            continue
        match_index = next((i for i, line in enumerate(lines) if timestamp_pattern.search(line)), None)
        if match_index is None:
            continue
        match = timestamp_pattern.search(lines[match_index])
        assert match is not None
        cue = " ".join(re.sub(r"<[^>]+>", "", line) for line in lines[match_index + 1 :]).strip()
        if cue:
            sections.append(f"{location_marker('timestamp', match.group('start'))}\n\n{cue}")
    if not sections:
        raise STSError(f"No subtitle cues could be parsed from {path.name}.")
    return "\n\n".join(sections) + "\n", {"adapter": "subtitle", "encoding": encoding, "cues": len(sections)}


def safe_archive_member(name: str) -> bool:
    path = PurePosixPath(name)
    return not path.is_absolute() and ".." not in path.parts


def extract_epub(path: Path) -> tuple[str, dict]:
    sections: list[str] = []
    warnings: list[str] = []
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if any(not safe_archive_member(name) for name in names):
            raise STSError("EPUB contains an unsafe archive path.")
        members = archive.infolist()
        if sum(member.file_size for member in members) > 512 * 1024 * 1024:
            raise STSError("EPUB expands beyond the 512 MiB safety limit.")
        if any(member.compress_size and member.file_size / member.compress_size > 1000 for member in members):
            raise STSError("EPUB contains a suspicious compression ratio.")
        html_names: list[str] = []
        try:
            container = ET.fromstring(archive.read("META-INF/container.xml"))
            rootfile = next(element for element in container.iter() if element.tag.endswith("rootfile"))
            opf_name = rootfile.attrib["full-path"]
            opf = ET.fromstring(archive.read(opf_name))
            manifest = {
                element.attrib.get("id", ""): element.attrib.get("href", "")
                for element in opf.iter()
                if element.tag.endswith("item")
            }
            opf_dir = PurePosixPath(opf_name).parent
            for itemref in (element for element in opf.iter() if element.tag.endswith("itemref")):
                href = manifest.get(itemref.attrib.get("idref", ""))
                if href:
                    html_names.append(str(opf_dir / urllib.parse.unquote(href)))
        except Exception:
            warnings.append("Could not resolve EPUB spine; used archive document order.")
            html_names = [name for name in names if Path(name).suffix.lower() in HTML_EXTENSIONS]
        for index, name in enumerate(html_names, 1):
            if name not in names or not safe_archive_member(name):
                continue
            value = archive.read(name).decode("utf-8", errors="replace")
            text = html_to_text(value)
            if text:
                sections.append(f"{location_marker('epub-item', name)}\n\n## Section {index}\n\n{text}")
    if not sections:
        raise STSError("No readable document content was found in the EPUB.")
    return "\n\n".join(sections) + "\n", {"adapter": "epub", "sections": len(sections), "warnings": warnings}


def extract_pdf(path: Path, work: Path) -> tuple[str, dict]:
    if not command_exists("pdftotext"):
        raise STSError("PDF extraction requires pdftotext (Poppler).")
    output = work / "pdf.txt"
    run(["pdftotext", "-layout", str(path), str(output)])
    text, _ = read_text_lossy(output)
    used_ocr = False
    warnings: list[str] = []
    if len(re.sub(r"\s+", "", text)) < 200:
        if not command_exists("ocrmypdf"):
            raise STSError("PDF appears scanned and requires ocrmypdf; no usable text layer was found.")
        ocr_pdf = work / "ocr.pdf"
        run(["ocrmypdf", "--skip-text", "--deskew", str(path), str(ocr_pdf)])
        run(["pdftotext", "-layout", str(ocr_pdf), str(output)])
        text, _ = read_text_lossy(output)
        used_ocr = True
    pages = text.split("\f")
    sections = [f"{location_marker('page', str(index))}\n\n## Page {index}\n\n{page.strip()}" for index, page in enumerate(pages, 1) if page.strip()]
    if not sections:
        raise STSError("PDF extraction produced no readable text.")
    if used_ocr:
        warnings.append("OCR text may contain recognition errors; inspect evidence before publication.")
    return "\n\n".join(sections) + "\n", {"adapter": "pdf-ocr" if used_ocr else "pdf-text", "pages": len(sections), "warnings": warnings}


def sidecar_subtitle(path: Path) -> Path | None:
    for candidate in sorted(path.parent.glob(path.stem + ".*")):
        if candidate.suffix.lower() in SUBTITLE_EXTENSIONS:
            return candidate
    return None


def transcribe_audio(audio: Path, work: Path, backend: str, model: str, language: str | None) -> Path:
    custom = os.environ.get("SOURCE_TO_SKILLS_TRANSCRIBE_CMD")
    if backend == "custom" or (backend == "auto" and custom):
        if not custom:
            raise STSError("SOURCE_TO_SKILLS_TRANSCRIBE_CMD is not set.")
        output = work / "transcript.vtt"
        tokens = shlex.split(custom)
        if not any("{input}" in token for token in tokens) or not any("{output}" in token for token in tokens):
            raise STSError("Custom transcription command must contain {input} and {output} placeholders.")
        run([token.replace("{input}", str(audio)).replace("{output}", str(output)) for token in tokens])
        if not output.exists():
            raise STSError("Custom transcription command did not create the requested output.")
        return output
    if backend in {"auto", "whisper"} and command_exists("whisper"):
        args = ["whisper", str(audio), "--model", model, "--output_format", "vtt", "--output_dir", str(work)]
        if language:
            args.extend(["--language", language])
        run(args)
        output = work / f"{audio.stem}.vtt"
        if output.exists():
            return output
        matches = list(work.glob("*.vtt"))
        if matches:
            return matches[0]
        raise STSError("Whisper completed without producing a VTT transcript.")
    raise STSError("Audio transcription requires a sidecar subtitle, the whisper CLI, or SOURCE_TO_SKILLS_TRANSCRIBE_CMD.")


def sample_frames(video: Path, work: Path, every_seconds: int) -> tuple[Path | None, list[str]]:
    warnings: list[str] = []
    if not command_exists("ffmpeg"):
        return None, ["ffmpeg unavailable: video frames were not sampled."]
    frames = work / "frames"
    frames.mkdir(parents=True, exist_ok=True)
    run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"fps=1/{every_seconds}", "-q:v", "3", str(frames / "frame-%06d.jpg")])
    images = sorted(frames.glob("frame-*.jpg"))
    if not images:
        return frames, ["Frame sampling produced no images."]
    ocr_output = work / "frame-ocr.md"
    if command_exists("tesseract"):
        records: list[str] = []
        for index, image in enumerate(images):
            completed = run(["tesseract", str(image), "stdout", "-l", os.environ.get("SOURCE_TO_SKILLS_OCR_LANG", "eng")])
            text = completed.stdout.strip()
            if text:
                timestamp = index * every_seconds
                records.append(f"{location_marker('video-frame-seconds', str(timestamp))}\n\n{text}")
        ocr_output.write_text("\n\n".join(records) + ("\n" if records else ""), encoding="utf-8")
    else:
        warnings.append("tesseract unavailable: sampled frames exist but on-screen text was not OCRed.")
    return frames, warnings


def extract_media(path: Path, work: Path, args: argparse.Namespace) -> tuple[str, dict]:
    subtitle = sidecar_subtitle(path)
    artifacts: dict[str, str] = {}
    warnings: list[str] = []
    if subtitle:
        normalized, meta = extract_subtitle(subtitle)
        adapter = "media-sidecar-subtitle"
        artifacts["subtitle"] = str(subtitle)
    else:
        if path.suffix.lower() in VIDEO_EXTENSIONS or path.suffix.lower() not in AUDIO_EXTENSIONS:
            if not command_exists("ffmpeg"):
                raise STSError("Media ingestion requires ffmpeg when no sidecar subtitle exists.")
            audio = work / "audio.wav"
            run(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", "16000", str(audio)])
        else:
            audio = path
        transcript = transcribe_audio(audio, work, args.transcriber, args.model, args.language)
        normalized, meta = extract_subtitle(transcript)
        adapter = f"media-{args.transcriber if args.transcriber != 'auto' else 'asr'}"
        artifacts["transcript"] = str(transcript)
    if path.suffix.lower() in VIDEO_EXTENSIONS and not args.no_frames:
        frames, frame_warnings = sample_frames(path, work, args.frame_every)
        warnings.extend(frame_warnings)
        if frames:
            artifacts["frames"] = str(frames)
            frame_ocr = work / "frame-ocr.md"
            if frame_ocr.exists() and frame_ocr.stat().st_size:
                normalized += "\n\n# Sampled frame OCR\n\n" + frame_ocr.read_text(encoding="utf-8")
                artifacts["frame_ocr"] = str(frame_ocr)
            else:
                warnings.append("Visual frames were sampled but not semantically interpreted; inspect them before claiming visual coverage.")
    return normalized, {**meta, "adapter": adapter, "artifacts": artifacts, "warnings": warnings}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="Local source path or HTTP(S) URL")
    parser.add_argument("--output", required=True, type=Path, help="Output directory")
    parser.add_argument("--transcriber", choices=("auto", "whisper", "custom"), default="auto")
    parser.add_argument("--model", default="small", help="Whisper model name")
    parser.add_argument("--language", default=None, help="Optional ASR language code")
    parser.add_argument("--frame-every", type=int, default=60, help="Video frame interval in seconds")
    parser.add_argument("--no-frames", action="store_true", help="Skip video frame sampling")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.frame_every < 1:
        raise STSError("--frame-every must be at least 1 second.")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    warnings: list[str] = []
    source_value = args.source
    if urllib.parse.urlparse(source_value).scheme:
        source = fetch_url(source_value, output, warnings)
    else:
        source = Path(source_value).expanduser().resolve()
    if not source.is_file():
        raise STSError(f"Source file does not exist: {source}")
    suffix = source.suffix.lower()
    if suffix in TEXT_EXTENSIONS:
        normalized, meta = extract_text(source)
    elif suffix in HTML_EXTENSIONS:
        normalized, meta = extract_html(source)
    elif suffix in SUBTITLE_EXTENSIONS:
        normalized, meta = extract_subtitle(source)
    elif suffix == ".epub":
        normalized, meta = extract_epub(source)
    elif suffix == ".pdf":
        normalized, meta = extract_pdf(source, output)
    elif suffix in AUDIO_EXTENSIONS | VIDEO_EXTENSIONS:
        normalized, meta = extract_media(source, output, args)
    else:
        raise STSError(f"Unsupported source extension: {suffix or '(none)'}")
    normalized_path = output / "normalized.md"
    normalized_path.write_text(normalized, encoding="utf-8")
    warnings.extend(meta.pop("warnings", []))
    manifest = {
        "schema_version": "1.0",
        "tool": "source-to-skills",
        "tool_version": "0.2.0-beta.1",
        "source_input": source_value,
        "resolved_source": str(source),
        "source_name": source.name,
        "source_type": suffix.lstrip("."),
        "source_sha256": sha256_file(source),
        "normalized_path": str(normalized_path),
        "normalized_characters": len(normalized),
        "warnings": warnings,
        **meta,
    }
    write_json(output / "manifest.json", manifest)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except STSError as exc:
        print(f"source-to-skills: {exc}", file=sys.stderr)
        raise SystemExit(2)
