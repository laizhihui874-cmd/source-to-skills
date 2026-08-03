# Evaluation

## Layer 1: deterministic validation

Run `validate_pack.py`. It checks naming, frontmatter, required files, JSON syntax, source-map evidence, test categories, and duplicate descriptions. Treat this as structural validation only.

## Layer 2: isolated behavior tests

For each test prompt, start with a fresh context when possible. Expose installed skill metadata in the same way the target client would. Capture:

- whether the intended skill triggered;
- whether a sibling or no skill should have triggered;
- the raw result;
- whether observable completion criteria were met;
- model, client, date, and tool availability.

Do not tell the evaluator the intended answer. A self-evaluation may be recorded, but label it lower confidence than an independent blind evaluation.

## Layer 3: source audit

Sample at least one load-bearing claim per child skill. Resolve its chunk and location IDs back to the normalized source. Fail the skill if the evidence is absent, materially weaker than the claim, or copied beyond the project's quotation policy.

## Release gates

- No deterministic validation errors.
- No unsupported load-bearing claims.
- Every child has positive, negative, boundary, and execution cases.
- Execution tests are either passed or explicitly `not_run`.
- Client compatibility is reported per client, not inferred from another client.

Do not invent a percentage score when execution tests were not run.
