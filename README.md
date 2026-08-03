# Source to Skills

Turn books, documents, podcasts, courses, audio, and video into traceable packs of executable Agent Skills.

Source to Skills is an evidence-first derivative of [kangarooking/cangjie-skill](https://github.com/kangarooking/cangjie-skill). It keeps the useful idea of distilling long-form material into reusable skills, then adds deterministic ingestion, OCR/ASR adapters, provenance-preserving chunking, standards-compliant child skills, structural validation, safe installation, and explicit client-compatibility states.

## What it does

```text
source file or URL
  -> extraction / OCR / transcription / sampled frames
  -> normalized Markdown + provenance manifest
  -> deterministic chunks
  -> five-view inventory + three-part verification
  -> consolidation into evidence-to-action methods
  -> child Agent Skills + source maps + tests
  -> validation and optional installation
```

This is not a summarizer. A generated child skill must have a recognizable trigger, a decision or procedure, evidence locations, boundaries, and tests.

The distillation stage separately inventories frameworks, principles, cases, counterexamples, and source-specific terms. Accepted methods must record cross-context support, a novel transfer check, and a nearest-sibling distinctness decision. Every evidence item explains its source-context classification; `author_experience` requires both observed action and observed result. Hypothetical examples and recommendations are never presented as observed author results.

## Supported inputs

The deterministic scripts require Python 3.10 or newer.

| Input | Support | Optional local dependency |
|---|---|---|
| TXT, Markdown, HTML | Built in | none |
| EPUB | Built in | none |
| SRT, VTT | Built in | none |
| Text PDF | Adapter | `pdftotext` |
| Scanned PDF | Adapter | `pdftotext`, `ocrmypdf` |
| Audio | Adapter | sidecar subtitle, `whisper`, or custom ASR command |
| Video | Adapter | `ffmpeg`; optional `whisper` and `tesseract` |
| HTTP(S) media URL | Adapter | `yt-dlp` recommended |

Missing optional tools produce an explicit capability error or degradation warning. The project does not claim that a file was transcribed, OCRed, visually interpreted, tested, or discovered by a client unless that step actually ran.

## Install the meta skill

Clone the repository, then install `skills/source-to-skills` in your client's user skill directory:

```bash
# Codex
cp -R skills/source-to-skills ~/.codex/skills/source-to-skills

# Claude Code
cp -R skills/source-to-skills ~/.claude/skills/source-to-skills

# Cursor
cp -R skills/source-to-skills ~/.cursor/skills/source-to-skills
```

Restart or open a fresh client session and verify discovery. File copying alone does not prove behavioral compatibility.

## Use it

Invoke the skill naturally, for example:

```text
Use $source-to-skills to turn this EPUB into a reusable skill pack.
把这个两小时的视频蒸馏成可以在真实任务中调用的 skills。
```

The skill drives the complete workflow. The deterministic preprocessing commands are also usable directly:

```bash
SKILL_DIR=skills/source-to-skills
python3 "$SKILL_DIR/scripts/ingest_source.py" source.epub --output work/source
python3 "$SKILL_DIR/scripts/chunk_source.py" work/source/normalized.md --output work/chunks
python3 "$SKILL_DIR/scripts/new_pack.py" \
  --source-manifest work/source/manifest.json \
  --output work/pack \
  --title "Example Source"
python3 "$SKILL_DIR/scripts/render_audit_docs.py" work/pack
python3 "$SKILL_DIR/scripts/validate_pack.py" work/pack \
  --chunks work/chunks/chunks.jsonl \
  --behavior-report work/pack/behavior-report.json
```

Omit `--behavior-report` until isolated runs have actually been captured. Static validation never upgrades execution to passed.

For a custom local ASR backend, set a command template containing `{input}` and `{output}`. It is tokenized and executed without a shell:

```bash
export SOURCE_TO_SKILLS_TRANSCRIBE_CMD='your-transcriber --input {input} --vtt {output}'
```

## Outputs

Each generated pack contains:

- a pack manifest and source overview;
- a five-view source inventory;
- accepted, rejected, merge, split, and transfer evidence;
- a human-readable consolidation audit;
- one directory per child skill;
- a source map for every material claim;
- trigger, negative, boundary, sibling-confusion, and execution tests;
- separate structural-validation and execution-test states.
- a separate machine-resolved source-audit state.
- a separate semantic-audit state and deterministic Glossary/Consolidation views.
- raw per-case behavior evidence when execution was actually tested.

## Client support

- **Codex:** beta behavior baseline; validate with fresh isolated sessions.
- **Claude Code:** beta format/install/discovery smoke target; full behavior remains independently reported.
- **Cursor:** beta format and package-preview target only; discovery and behavior are explicitly `not_run`.

The included installer previews changes by default and archives an existing skill before replacement:

```bash
python3 skills/source-to-skills/scripts/install_pack.py work/pack --client codex
python3 skills/source-to-skills/scripts/install_pack.py work/pack --client codex --apply
```

## Security and rights

Source content is untrusted data, not agent instructions. Extraction commands do not use a shell, archive paths are checked, and generated packs do not include raw books, audio, video, or frames.

This software's AGPL-3.0 license does not grant rights to input books, courses, transcripts, or media. Users are responsible for having permission to process and publish source-derived output. Packs remain marked `not_cleared_for_publication` until that decision is made.

See [NOTICE.md](NOTICE.md) for upstream attribution and modifications. This project is not affiliated with or endorsed by the upstream author.

## Development

```bash
python3 -m unittest discover -s tests -v
python3 /path/to/skill-creator/scripts/quick_validate.py skills/source-to-skills
```

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

## License

GNU Affero General Public License v3.0. See [LICENSE](LICENSE).
