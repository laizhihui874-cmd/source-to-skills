# Changelog

## 0.2.0-beta.1 — Unreleased

- Added a structured five-view inventory for frameworks, principles, cases, counterexamples, and source-specific terms.
- Added cross-context, novel-transfer, and nearest-sibling distinctness gates before candidate acceptance.
- Added source-context labels that distinguish author experience, source cases, hypothetical examples, recommendations, rhetoric, and compiler inference.
- Added `CONSOLIDATION.md`, accepted/rejected projections, observable execution criteria, and explicit execution result state.
- Added Project Gutenberg body-window detection and original TXT line-range provenance.
- Added optional chunk/location resolution to `validate_pack.py` with a source-audit status separate from structural validation.
- Upgraded the distillation schema to 1.2 with mandatory `context_rationale` and action/result requirements for `author_experience`.
- Added deterministic `render_audit_docs.py` generation and drift checks for Glossary and Consolidation.
- Added raw `behavior-report.json` validation so static checks cannot forge an execution pass.
- Split manifest validation, source, semantic, execution, and per-client capability states.

## 0.1.0 — 2026-08-03

- Rebranded and substantially rewrote the upstream meta-skill as Source to Skills.
- Added deterministic document, subtitle, media, and URL ingestion adapters.
- Added OCR, ASR, sampled-frame, provenance, chunking, and degradation handling.
- Added an evidence-to-action pipeline and standards-compliant child Skill templates.
- Added pack initialization, validation, client installation, tests, CI, security guidance, and upstream attribution.
