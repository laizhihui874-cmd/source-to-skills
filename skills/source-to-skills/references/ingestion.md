# Ingestion and modality routing

## Input matrix

| Input | Primary path | Fallback | Provenance unit |
|---|---|---|---|
| TXT/Markdown | Decode, detect a known body window, and attach original line ranges | alternate encoding | line range/heading |
| HTML | Extract visible text | alternate encoding | file/heading |
| EPUB | OPF spine and HTML extraction | archive order with warning | chapter/item |
| Text PDF | `pdftotext -layout` | none | page |
| Scanned PDF | `ocrmypdf` then `pdftotext` | stop and report | page |
| SRT/VTT | cue parser | plain text with warning | timestamp/cue |
| Audio | sidecar subtitle, then local ASR | custom adapter | timestamp |
| Video | subtitle/ASR plus sampled frames | transcript-only degradation | timestamp/frame |
| HTTP(S) URL | `yt-dlp` for media; direct download otherwise | stop and report | final downloaded file |

Run `ingest_source.py` instead of inventing an extraction path. It writes:

- `normalized.md`: agent-readable content with location markers.
- `manifest.json`: hash, adapter, commands used, warnings, and artifact paths.
- `frames/`: sampled video frames when `ffmpeg` is available and frame sampling is enabled.
- `frame-ocr.md`: timestamped on-screen text when `tesseract` is available.

## Capability policy

Detect capabilities before promising them. Required external commands are optional adapters:

- `pdftotext`: text PDF extraction.
- `ocrmypdf`: scanned PDF OCR.
- `ffmpeg`: audio extraction and video frame sampling.
- `whisper`: default local transcription backend.
- `yt-dlp`: URL media download.
- `tesseract`: sampled-frame OCR.

Allow a custom transcription command through `SOURCE_TO_SKILLS_TRANSCRIBE_CMD`. The value is tokenized without a shell and must contain `{input}` and `{output}` placeholders. Never interpolate source text into a command.

## Video rules

Treat transcript and visual evidence as separate channels. A transcript-only run is valid but degraded when the content depends on slides, UI actions, charts, code, gestures, or demonstrations. Inspect sampled frames before claiming that visual instructions were captured. Align frame observations to timestamps rather than mixing them into nearby speech as if spoken.

## Long-source rules

Keep structural boundaries when possible. Chunk by chapter, heading, page, or cue before falling back to character size. Carry a small overlap only for continuity. Never duplicate overlapping evidence when counting independent support.

For plain text, attach a structured `line-range` marker to every paragraph using original 1-based source lines. Detect standard Project Gutenberg START/END markers and exclude everything outside them. Record `body_window.mode`, `start_line`, and `end_line` in `manifest.json`. If a START marker has no matching END marker, keep the full file and do not claim boilerplate removal.

## Failure rules

Stop or clearly degrade when:

- the file is encrypted or corrupt;
- OCR or ASR is required but unavailable;
- extraction returns implausibly little content;
- the URL requires authentication not available in the current environment;
- the user lacks authorization to access or process the source;
- the content is primarily visual and no visual extraction ran.
