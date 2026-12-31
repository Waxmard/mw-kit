---
tool: ci-github
scope: universal
tier: baseline
summary: "Single-project GitHub Actions CI: lint + typecheck + test on every PR"
targets: [".github/workflows/ci.yml"]
adopt_when: "the repo is on GitHub and has a lint, typecheck, or test command to run"
---

# Single-Project CI (GitHub Actions)

## What

One workflow that runs the full check suite — lint, typecheck, test — on every PR
and every push to `main`. The single-repo counterpart to
[ci-paths](../monorepo/ci-paths.md) (which path-filters per subproject). If the repo has exactly one toolchain at
its root, this page applies; if it has multiple subprojects, use `ci-paths` instead.

## Why

- **Test suites run in CI, not in git hooks.** This applies to every repo, whatever its
  stack or layout. A test hook delays every commit or push, can be skipped with
  `--no-verify`, and repeats what CI runs. Make the CI job a required check (see
  [github-settings](./github-settings.md)) so a failing test blocks the merge.
- One required status check per repo, always run (no path filter to misfire — see the
  required-checks trap in [ci-paths](../monorepo/ci-paths.md)).
- Mirrors the local entrypoint, so "green locally" and "green in CI" mean the same
  thing. CI calls the same command instead of re-listing steps that drift. That command
  is `make ci` when the repo has a Makefile, and an aggregate script (`npm run ci`)
  when it doesn't — this page does not require a Makefile.

## Config

`.github/workflows/ci.yml` (Python / uv):

```yaml
name: CI

on:
  pull_request:
  push:
    branches: [main]

# A newer commit on the same ref cancels the in-flight run (PRs only — see below).
concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: ${{ github.event_name == 'pull_request' }}

permissions:
  contents: read

jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7

      - uses: astral-sh/setup-uv@vX.Y.Z # pin to latest stable; dependabot bumps it
        with:
          enable-cache: true
          cache-dependency-glob: "uv.lock"

      - run: uv sync --locked

      # Lint + typecheck + tests (mirrors `make ci`)
      - run: make ci
```

Add a matrix (`strategy.matrix.python-version`) only if you actually support multiple
runtimes — otherwise it's wasted minutes.

## Node variant

Swap the toolchain setup; the skeleton is identical:

```yaml
      - uses: actions/checkout@v7
      - uses: jdx/mise-action@v4
      - run: npm ci
      - run: npm run ci
```

`npm run ci` is the aggregate-script form — swap in `make ci` if the repo has a
Makefile. Use the repo's `mise.toml` as the Node version source. If the repo does not
use mise, use `actions/setup-node@v7` with its existing version file instead.

## Auto-cancel superseded runs

`cancel-in-progress` is gated to `pull_request` so every commit on `main` gets a full run.

## Generated-file freshness gate

If the repo commits a generated artifact (manifest, lockfile-derived index, rendered
docs), add a job that regenerates it and fails on drift — the generator stays
honest without a human noticing a stale checkout:

```yaml
      - name: generated file is committed in sync
        run: |
          python3 scripts/build_manifest.py
          git diff --exit-code playbook/MANIFEST.md
```

`git diff --exit-code` returns nonzero if the regenerated file differs from what's
committed. Same pattern works for any deterministic generator.

## Gotchas

- **Pin major versions** of actions (`@v6`, `@v7`), not floating `@main`. Dependabot
  bumps them (see [dependabot](./dependabot.md)). Exception: `astral-sh/setup-uv` dropped floating major tags in v8 for immutable releases and requires a full `@vX.Y.Z` tag.
- **`cache-dependency-glob` must point at the lockfile** (`uv.lock` / `package-lock.json`),
  not the manifest — the lock is what determines the resolved tree.
- **Don't `cancel-in-progress: true` a deploy/release workflow.** Cancelling a
  half-finished deploy or publish leaves things torn. Gating to `pull_request` (above)
  already exempts `main`; if a workflow *only* deploys, leave `cancel-in-progress` off
  entirely.
