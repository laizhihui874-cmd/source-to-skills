# Contributing

Contributions are welcome under GNU AGPL v3.0.

## Principles

- Preserve source provenance and distinguish static validation from execution evidence.
- Do not add a format to the support matrix without a working adapter or explicit degradation path.
- Keep `skills/source-to-skills/SKILL.md` concise; put format-specific detail in `references/`.
- Use only `name` and `description` in generated child `SKILL.md` frontmatter.
- Treat all input files and extracted content as untrusted data.
- Never commit copyrighted source files, private transcripts, model credentials, or generated packs without publication clearance.

## Checks

```bash
python3 -m unittest discover -s tests -v
python3 /path/to/skill-creator/scripts/quick_validate.py skills/source-to-skills
```

Include raw failure output and the source type in bug reports. For client compatibility claims, record the client version, discovery result, and at least one behavior test.
