# Output contract

## Pack structure

```text
pack/
├── PACK_MANIFEST.json
├── OVERVIEW.md
├── INDEX.md
├── GLOSSARY.md
├── candidates.jsonl
├── validation-report.json
└── skills/
    └── child-skill/
        ├── SKILL.md
        ├── source-map.json
        └── tests.json
```

## Child `SKILL.md`

Use only these frontmatter keys:

```yaml
---
name: child-skill
description: What the skill does and the concrete situations that should trigger it.
---
```

Put source metadata in `source-map.json`, not custom frontmatter. Write the body as operational instructions for another agent. Include inputs, procedure, decision rules, boundary handling, and completion checks. Do not include a long explanation of the book or author.

## Source map

```json
{
  "schema_version": "1.0",
  "source_sha256": "...",
  "claims": [
    {
      "claim_id": "claim-001",
      "summary": "Paraphrased claim",
      "label": "source_explicit",
      "evidence": [{"chunk_id": "chunk-0001", "location": "page 12"}]
    }
  ]
}
```

## Tests

Each `tests.json` contains at least:

- two `should_trigger` cases;
- two `should_not_trigger` cases;
- one `sibling_confusion` case when the pack has siblings;
- one `boundary` case;
- one `execution` case with observable completion criteria.

Store actual execution results separately from expected cases. Never prefill a passing result.

## Pack manifest

Record source hash, extraction adapter, created time, tool version, accepted/rejected counts, validation status, execution status, client compatibility status, and known gaps. Use `not_run`, `passed`, `failed`, or `degraded`; do not use ambiguous values such as `done`.
