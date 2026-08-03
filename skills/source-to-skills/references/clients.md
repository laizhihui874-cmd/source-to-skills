# Client packaging

## Supported targets

| Client | User directory | Status meaning |
|---|---|---|
| Codex | `~/.codex/skills/` | Baseline; validate with the Codex skill validator and verify discovery in a fresh session when possible |
| Claude Code | `~/.claude/skills/` | Compatible after frontmatter and discovery verification |
| Cursor | `~/.cursor/skills/` | Beta currently validates format and package preview only; discovery and behavior remain `not_run` |

Project-level destinations vary by client and repository conventions. Pass an explicit `--target` rather than guessing.

## Installation safety

Run `install_pack.py` without `--apply` first. On apply, archive an existing destination beside it with a UTC timestamp. Do not delete user skills. Install only child directories containing a valid `SKILL.md`.

## Compatibility claims

Use these labels independently for every client:

- `format_validated`: static structure passed.
- `installed`: files copied to the resolved directory.
- `discovered`: the client listed or loaded the skill.
- `behavior_tested`: at least one trigger and one execution case passed.

Never report `behavior_tested` from a copy operation or static validator. Track `format_status`, `install_status`, `discovery_status`, and `behavior_status` independently. A package preview may additionally record `package_preview_status`, but it cannot upgrade discovery or behavior.
