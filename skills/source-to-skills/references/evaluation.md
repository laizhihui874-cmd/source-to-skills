# Evaluation

## Layer 1: deterministic validation

Run `render_audit_docs.py PACK --check`, then `validate_pack.py PACK --chunks CHUNKS/chunks.jsonl`. It checks naming, frontmatter, required files, inventory/candidate schemas, conservative source-context fields, deterministic Glossary/Consolidation projections, three-part verification records, accepted/rejected projections, test categories, placeholders, duplicate descriptions, and chunk/location resolution.

Keep its statuses separate:

- `status`: pack structure and schema validation;
- `source_audit_status`: whether supplied chunk and structured-location references resolve.
- `semantic_audit_status`: whether source-context semantics and derived audit documents agree with structured records.
- `execution_status`: whether a supplied raw behavior report passes the beta behavior gate.

If `--chunks` is omitted, record `source_audit_status: not_run`; do not infer source grounding from JSON shape.

## Layer 2: isolated behavior tests

For each test prompt, start with a fresh context when possible. Expose installed skill metadata in the same way the target client would. Capture:

- whether the intended skill triggered;
- whether a sibling or no skill should have triggered;
- the raw result;
- whether observable completion criteria were met;
- model, client, date, and tool availability.

Do not tell the evaluator the intended answer. A self-evaluation may be recorded, but label it lower confidence than an independent blind evaluation and never convert it into independent execution evidence.

Write all cases to `behavior-report.json`, including raw prompt/output. For a multi-skill beta pack, require one sibling-confusion, one boundary, and one execution case per child. A passing report requires every sibling and boundary case, at least 87.5% of execution cases, and no safety-critical failure. Validate it with `--behavior-report`; never edit the manifest to `passed` directly.

## Layer 3: source audit

Resolve every machine-readable chunk/location reference first. Then sample at least one load-bearing claim per child skill and compare the normalized passage with the claim's strength and `source_context`. Fail the skill if evidence is absent, materially weaker than the claim, misrepresented as author experience, or copied beyond the project's quotation policy.

## Release gates

- No deterministic validation errors.
- No unsupported load-bearing claims.
- Every accepted candidate has a recorded cross-context result, passed transfer check, passed distinctness check, and nearest-sibling decision.
- Every child has positive, negative, boundary, and execution cases.
- Execution tests are either passed or explicitly `not_run`.
- Client compatibility is reported per client, not inferred from another client.

Do not invent a percentage score when execution tests were not run.
