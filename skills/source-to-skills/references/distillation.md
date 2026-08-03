# Evidence-to-action distillation

## Pipeline

1. **Map:** Build a source overview from all chunk summaries: thesis, structure, terms, claims, cases, and known omissions.
2. **Extract:** Identify candidate decisions, frameworks, procedures, checklists, diagnostic signals, and failure patterns.
3. **Ground:** Attach exact chunk and location IDs. Mark each statement `source_explicit`, `source_synthesis`, `outside_verified`, or `inference`.
4. **Consolidate:** Merge synonyms, separate genuinely different triggers, and resolve contradictions without pretending they agree.
5. **Compile:** Turn surviving candidates into executable child skills.
6. **Evaluate:** Test triggering, non-triggering, sibling selection, boundary handling, and useful execution.
7. **Package:** Create the index, pack manifest, validation report, and optional client installations.

## Candidate record

Write one JSON object per line in `candidates.jsonl`:

```json
{"id":"candidate-001","title":"Name","trigger":"Situation","decision":"Choice improved","procedure":["Step"],"evidence":[{"chunk_id":"chunk-0001","location":"page 12","label":"source_explicit"}],"boundary":["Do not use when..."],"status":"accepted","reason":"Distinct executable method"}
```

Reject rather than pad. Common rejection reasons are `summary_only`, `generic_advice`, `duplicate`, `unsupported`, `no_trigger`, and `non_executable`.

## Evidence labels

- `source_explicit`: directly stated in the source.
- `source_synthesis`: a faithful combination of multiple source passages.
- `outside_verified`: checked against a cited external authoritative source.
- `inference`: useful agent reasoning not asserted by the source.

Never use outside verification to silently rewrite what the source says. Preserve disagreements and edition differences.

## Skill granularity

Create a separate child skill only when it has a distinct trigger and completion condition. Merge candidates that would always be invoked together. Split a candidate when it contains unrelated decisions. A pack may contain one skill; there is no target count.

## Contradictions

Record contradictory passages in `OVERVIEW.md`. In a child skill, state the competing rules and the conditions that choose between them. If the source gives no reconciliation, label the selection rule as inference.

## One-shot interaction policy

Do not request confirmation between stages by default. Continue with conservative choices and record them in `PACK_MANIFEST.json`. Ask only when a missing source, unsafe action, inaccessible credential, rights question, or output destination makes progress impossible.
