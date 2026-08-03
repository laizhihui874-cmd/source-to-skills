# Output contract

## Pack structure

```text
pack/
├── PACK_MANIFEST.json
├── OVERVIEW.md
├── INDEX.md
├── GLOSSARY.md
├── CONSOLIDATION.md
├── inventory.jsonl
├── candidates.jsonl
├── accepted.jsonl
├── rejected.jsonl
├── behavior-report.json
├── validation-report.json
└── skills/
    └── child-skill/
        ├── SKILL.md
        ├── source-map.json
        └── tests.json
```

Remove every template comment and placeholder before validation.

## Human audit artifacts

- Use `OVERVIEW.md` for thesis, structure, contradictions, vocabulary, source limitations, and modality gaps.
- Generate `CONSOLIDATION.md` deterministically from `candidates.jsonl`; it records accepted methods, exact candidate IDs, merged inventory units, verification, limitations, and every rejection.
- Use `INDEX.md` for runtime selection: trigger, non-trigger, prerequisites, nearest siblings, and output.
- Generate `GLOSSARY.md` deterministically from every `term` inventory unit. A term unit must contain `term` and `definition`.

Do not move the entire human audit into child runtime instructions.

## Child `SKILL.md`

Use only these frontmatter keys:

```yaml
---
name: child-skill
description: What the skill does and the concrete situations that should trigger it.
---
```

Put source metadata in `source-map.json`, not custom frontmatter. Write the body as operational instructions for another agent. Include inputs, procedure, decision rules, boundary handling, and completion checks. Keep source history, quotations, and long interpretation out of the runtime file.

## Source map

```json
{
  "schema_version": "1.2",
  "source_sha256": "...",
  "claims": [
    {
      "claim_id": "claim-001",
      "summary": "Paraphrased claim",
      "label": "source_explicit",
      "source_context": "recommendation",
      "context_rationale": "The passage prescribes an action but reports no observed result.",
      "evidence": [
        {
          "chunk_id": "chunk-0001",
          "location": {"kind": "line-range", "value": "120-138"}
        }
      ]
    },
    {
      "claim_id": "claim-002",
      "summary": "Modern safety adaptation not stated by the source",
      "label": "inference",
      "source_context": "compiler_inference",
      "context_rationale": "This is a compiler-added safety adaptation.",
      "evidence": []
    }
  ],
  "limitations": ["The source recommends the procedure but reports no observed outcome."]
}
```

Use structured locations copied from the referenced chunk's `locations`. Keep `source_context` separate from `label`: a passage may be explicit rhetoric, an explicit hypothetical, or an explicit author experience, but those are not equivalent evidence of effectiveness.

Every evidence item and claim requires `context_rationale`. `author_experience` additionally requires non-empty `observed_action` and `observed_result`; absent either field, classify conservatively as `recommendation` or `source_case`.

## Tests

Each `tests.json` contains at least:

- two `should_trigger` cases;
- two `should_not_trigger` cases;
- one `sibling_confusion` case with `expected_skill` when the pack has siblings;
- one `boundary` case;
- one `execution` case with a non-empty `observable` list.

Store actual execution results under `execution_results`. Initialize it as:

```json
{"status":"not_run","results":[]}
```

Never prefill a passing result. Do not infer a pass from test text, self-consistency, static validation, or source grounding.

Save real isolated runs in `behavior-report.json`. Each case records the raw prompt/output, skill under test, expected result, verdict, model, client, time, and tool availability. Its status is only `passed`, `failed`, or `not_run`. `validate_pack.py --behavior-report REPORT` recalculates the gates from raw cases; a report without cases cannot upgrade `execution_status`.

## Pack manifest

Record source hash, extraction adapter, body window and warnings, created time, tool version, inventory/candidate/accepted/rejected counts, validation status, source-audit status, semantic-audit status, execution status, per-client format/install/discovery/behavior states, and known gaps. Use `not_run`, `passed`, `failed`, or a specifically documented capability state; do not use ambiguous values such as `done`.
