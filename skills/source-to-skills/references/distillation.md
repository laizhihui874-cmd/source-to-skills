# Evidence-to-action distillation

## Pipeline

1. **Map:** Build a source overview from all chunks: thesis, structure, terms, claims, cases, counterexamples, and known omissions.
2. **Inventory:** Extract five complementary views into `inventory.jsonl`: frameworks, principles, cases, counterexamples, and source-specific terms.
3. **Consolidate:** Turn related inventory units into candidate methods. Merge synonyms and units with the same trigger and completion condition.
4. **Ground:** Attach exact chunk and structured location IDs. Mark epistemic label and source context separately.
5. **Verify:** Check cross-context support, novel transfer, and distinctness before accepting a candidate.
6. **Compile:** Turn surviving candidates into compact executable child skills. Carry limitations and counterexamples into their boundaries.
7. **Evaluate:** Test triggering, non-triggering, sibling selection, boundary handling, and useful execution.
8. **Package:** Create the index, consolidation audit, manifest, validation report, and optional client installations.

## Five-view inventory

Write one object per line in `inventory.jsonl`:

```json
{"id":"unit-001","unit_type":"framework","summary":"Paraphrased unit","evidence":[{"chunk_id":"chunk-0001","location":{"kind":"line-range","value":"120-138"},"label":"source_explicit","source_context":"recommendation","context_rationale":"The passage prescribes an action but reports no outcome."}]}
```

Use these `unit_type` values:

- `framework`: a reusable sequence, model, diagnostic, or decision structure;
- `principle`: a conditional rule that can alter action;
- `case`: an observed, reported, or hypothetical example used as evidence;
- `counterexample`: a failure pattern, warning, contradiction, or boundary;
- `term`: vocabulary whose source-specific meaning is needed elsewhere.

Do not automatically convert every inventory item into a skill. Treat cases as evidence and terms as glossary material unless they independently satisfy the method gate.

## Source context

Record what the passage is doing separately from its epistemic label. Use one of:

- `author_claim`: the author explicitly asserts a proposition;
- `author_experience`: the author reports their own action and resulting outcome; record both as `observed_action` and `observed_result`;
- `source_case`: another observed or reported case;
- `hypothetical_example`: an invented or illustrative scenario;
- `recommendation`: advice without a demonstrated result;
- `rhetoric`: analogy, persuasion, aspiration, or framing;
- `compiler_inference`: a useful adaptation added by the distiller;
- `outside_context`: authoritative outside evidence, when separately authorized and cited.

Never turn a hypothetical example, recommendation, or rhetorical illustration into an observed author result. Use `inference` with `compiler_inference` when a safety rule or adaptation is not asserted by the source.

Every evidence item and source-map claim needs `context_rationale`, explaining why the selected context fits. Use the conservative default: when direct personal action and result cannot both be established, use `recommendation` or `source_case`, not `author_experience`.

## Candidate record

Write one consolidated object per line in `candidates.jsonl`. Copy the complete accepted and rejected records into `accepted.jsonl` and `rejected.jsonl` respectively.

```json
{
  "id": "candidate-001",
  "title": "Name",
  "skill_name": "method-name",
  "trigger": "Recognizable future situation",
  "decision": "Non-obvious choice improved",
  "procedure": ["Step"],
  "evidence": [
    {
      "chunk_id": "chunk-0001",
      "location": {"kind": "line-range", "value": "120-138"},
      "label": "source_explicit",
      "source_context": "recommendation",
      "context_rationale": "The passage prescribes the procedure without reporting an observed result."
    }
  ],
  "boundary": ["Do not use when..."],
  "limitations": ["Historical or evidentiary limitation"],
  "merged_units": ["unit-001"],
  "verification": {
    "cross_context": {"status": "passed", "reason": "Two independent passages support the method."},
    "transfer": {
      "status": "passed",
      "novel_prompt": "A new situation not answered verbatim by the source",
      "expected_adaptation": "The grounded adaptation"
    },
    "distinctness": {
      "status": "passed",
      "nearest_sibling": "another-method-or-null",
      "reason": "Different trigger and completion artifact"
    }
  },
  "status": "accepted",
  "reason": "Distinct executable method"
}
```

Reject rather than pad. Common rejection reasons are `summary_only`, `generic_advice`, `duplicate`, `unsupported`, `no_trigger`, `non_executable`, `transfer_failed`, and `not_distinct`.

## Three-part verification gate

### Cross-context support

Use `passed` only with at least two distinct evidence locations. Do not count overlapping chunks that repeat the same passage as independent support. Use `limited` with a concrete reason when one passage is adequate but no independent support exists; keep that weakness visible in `CONSOLIDATION.md` and the child limitations.

### Transfer

Ask one novel question that the source does not answer verbatim. Record how the method changes the answer. Reject a candidate that only repeats wording, motivation, or summary and cannot guide a new decision.

### Distinctness

Name the nearest sibling. Compare trigger, first action, decision rule, and completion artifact. Merge when the pair would normally activate together or produce the same result. Split only when an evaluator can observe the routing boundary. Put the decision in `CONSOLIDATION.md` and add a sibling-confusion test when both survive.

## Evidence labels

- `source_explicit`: directly stated in the source.
- `source_synthesis`: a faithful combination of multiple source passages.
- `outside_verified`: checked against a cited external authoritative source.
- `inference`: useful agent reasoning not asserted by the source.

Never use outside verification to silently rewrite what the source says. Preserve disagreements and edition differences.

## Contradictions and limitations

Record contradictory passages in `OVERVIEW.md`. In a child skill, state the competing rules and the conditions that choose between them. If the source gives no reconciliation, label the selection rule as inference.

Carry source counterexamples, harmful defaults, demographic assumptions, historical constraints, missing outcomes, and modality gaps into `limitations`. Do not modernize an old source silently.

## One-shot interaction policy

Do not request confirmation between stages by default. Continue with conservative choices and record them in `PACK_MANIFEST.json`. Ask only when a missing source, unsafe action, inaccessible credential, rights question, or output destination makes progress impossible.
