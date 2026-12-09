---
tool: agents-md
scope: universal
tier: baseline
summary: "Root AGENTS.md: standing agent instructions with real commands and repo rules"
targets: ["AGENTS.md"]
adopt_when: "always"
---

# AGENTS.md

## What

Every repo needs a root `AGENTS.md` holding the standing instructions an agent needs before its first edit: what the repo is, the commands that check a change, and the rules a linter or test cannot enforce. A `CLAUDE.md` next to it contains only the line `@AGENTS.md`, so both file names load the same text.

## Why

- Agents load this file every session. Without it they guess the check commands and repeat mistakes the repo already knows about.
- One file read by every agent tool avoids instructions drifting between `AGENTS.md` and `CLAUDE.md`.
- Distinct from `README.md`, which is written for people (see [project-readme](./project-readme.md)). Size is capped by [doc-budgets](./doc-budgets.md).

## Config

### Canonical template (missing or empty AGENTS.md)

~~~~markdown
# AGENTS.md

## What this is

<One or two sentences: what the repo is and what it is built with.>

## Commands

```bash
<check command>    # lint + typecheck + test (what CI runs)
<test command>     # run tests
<fmt command>      # autofix + format
```

## Rules

- <A repo rule no linter, type, or test enforces. Omit the section when there are none.>
~~~~

`CLAUDE.md`:

```markdown
@AGENTS.md
```

### Comparison and drift rules

- **Absent root `AGENTS.md`, no root `CLAUDE.md`:** classify `❌ missing (baseline)`. When applying, populate the template from real repo manifests (`Makefile`, `pyproject.toml`, `package.json`, `.github/workflows/ci.yml`) and create `CLAUDE.md` with the `@AGENTS.md` line.
- **Absent root `AGENTS.md`, root `CLAUDE.md` holds the instructions:** classify `⚠️ drift`. When applying, move the `CLAUDE.md` content to `AGENTS.md` unchanged and replace `CLAUDE.md` with the `@AGENTS.md` line.
- **Present root `AGENTS.md`:** classify `⚠️ drift` **only** when:
  1. The file is empty.
  2. It names no command that checks a change.
  3. Documented commands or paths contradict the repo's actual manifests or scripts.
  4. A root `CLAUDE.md` exists with instructions of its own instead of the `@AGENTS.md` line.
- **Otherwise:** classify `✅ match`. Do not flag `⚠️ drift` to reorder or reformat an existing file, and do not flag a missing `CLAUDE.md` when `AGENTS.md` is present.

## Gotchas

- Document only what is implemented; read actual repo manifests and scripts instead of inventing commands.
- Keep it short. A rule a linter, type, or test can enforce belongs there, and step-by-step procedures belong in an on-demand skill.
- **Monorepos:** `scripts/scope.py` checks `targets` at both repo root and component roots. If `targets_present` contains only `<component>/AGENTS.md` without a root `AGENTS.md`, treat root `AGENTS.md` as missing and create one naming the components and top-level commands.
