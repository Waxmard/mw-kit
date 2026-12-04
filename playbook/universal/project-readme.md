---
tool: readme
scope: universal
tier: baseline
summary: "Project README: purpose, runnable commands, and layout"
targets: ["README.md"]
adopt_when: "always"
---

# Project README

## What

Every repo needs a root `README.md` covering what the project is, how to run and test it, and where things live. New READMEs follow the `docs-style` shape below; existing READMEs with working house conventions stay intact as long as those essentials are present.

## Why

- First file humans and agents open; missing or default-scaffold READMEs force guesswork on setup and test commands.
- Runnable commands with `# what you get back` comments and a compact layout stay accurate without padding.
- Distinct from `AGENTS.md`, which holds standing agent instructions (see [doc-budgets](./doc-budgets.md)).

## Config

### Canonical template (missing or untouched-scaffold READMEs)

~~~~markdown
# <project-name>

<One or two sentences: what this project is, what it is built with, and what it deliberately leaves out. No welcome line, no badges beyond one CI badge, no emoji in headings.>

```text
<input> ──▶ <this repo> ──▶ <output>
```

(Omit the diagram for single-file tools.)

## Run

```sh
<setup command>    # installs dependencies
<dev command>      # starts local server on http://localhost:<port>
<test command>     # runs tests; exits 0 when green
```

## Layout

| Path | What |
|---|---|
| `<src-dir>/` | <core code> |
| `<tests-dir>/` | <test suite> |

(Include `## Layout` as a table or indented tree once the repo has more than ~5 top-level paths.)

## Open items

1. **<One-line constraint>** — <why it is open and what decides it.>

(Include `## Open items` only when real pending work exists. Past ~400 lines or once a second audience appears such as operators or data consumers, split into `docs/` and link each doc from a two-column table.)
~~~~

### Comparison and drift rules

- **Absent root `README.md`:** classify `❌ missing (baseline)`. When applying, populate the template from real repo manifests (`Makefile`, `pyproject.toml`, `package.json`, `.github/workflows/ci.yml`) rather than leaving placeholder commands.
- **Present root `README.md`:** classify `⚠️ drift` **only** when:
  1. The file is empty or untouched scaffold boilerplate (default Vite, Next.js, or GitHub template README).
  2. Essentials are missing: no clear opening summary of what the repo is, or no runnable setup/run/test commands.
  3. Documented commands or paths contradict the repo's actual manifests or scripts.
- **Otherwise:** classify `✅ match`. Do not flag `⚠️ drift` just to reorder sections or reformat an existing README that follows a working house layout.

## Gotchas

- Document only what is implemented; read actual repo manifests and scripts instead of inventing commands.
- **Monorepos:** `scripts/scope.py` checks `targets` at both repo root and component roots. If `targets_present` contains only `<component>/README.md` without a root `README.md`, treat root `README.md` as missing and create one summarizing the components and top-level commands.
- Don't pad: a concise 40-line README with real commands beats a 300-line template with empty sections.
- This page is named `project-readme.md` (not `readme.md`) to avoid colliding with `playbook/universal/README.md` on case-insensitive macOS filesystems; the tool identifier in reports and `.tooling-sync.json` is `readme`.
