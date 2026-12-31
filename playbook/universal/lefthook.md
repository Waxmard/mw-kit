---
tool: lefthook
scope: universal
tier: baseline
summary: "Git hooks with autofix + restage (stage_fixed)"
targets: ["lefthook.yml"]
adopt_when: "the repo has a formatter, linter, or typechecker that can run on staged files"
---

# lefthook

## What

[lefthook](https://lefthook.dev/) runs git hooks in parallel against staged files. Use it for fast checks: format, lint, typecheck. Test suites run in CI (see [ci-github](./ci-github.md)).

## Why

- **Autofix + restage** built-in via `stage_fixed: true` — formatter/linter fixes get committed automatically, no second-commit shuffle.

## Accepted alternative

[pre-commit](https://pre-commit.com/) and [prek](https://github.com/j178/prek) (Rust drop-in replacement for `pre-commit`): a repo that already uses `.pre-commit-config.yaml` or `prek.toml` keeps it; don't migrate it to lefthook. New repos start on lefthook.

## Config

`lefthook.yml` at repo root:

```yaml
pre-commit:
  parallel: true
  commands:
    biome:
      root: frontend/
      glob: "*.{ts,tsx,js,jsx,json}" # slashless → matches at any depth; see Gotchas
      run: npm run check:staged -- {staged_files}
      stage_fixed: true

    ruff-lint:
      root: fastapi/
      glob: "*.py"
      run: uv run --locked ruff check --fix {staged_files}
      stage_fixed: true

    ruff-format:
      root: fastapi/
      glob: "*.py"
      run: uv run --locked ruff format {staged_files}
      stage_fixed: true

    mypy:
      root: fastapi/
      glob: "*.py"
      run: uv run --locked mypy .

    uv-lock-check:
      root: fastapi/
      glob: "{pyproject.toml,uv.lock}"
      run: uv lock --check
```

## Install

Root `package.json`:

```json
{
  "devDependencies": { "lefthook": "^2" },
  "scripts": { "prepare": "lefthook install" }
}
```

`npm install` triggers `prepare`, which installs hooks into `.git/hooks/`.

**No `package.json` (pure-Python / non-JS repo)?** Don't add one just for this.
Install the lefthook binary directly — `mise use lefthook`, `brew install lefthook`,
or `uv tool install lefthook` — then run `lefthook install` once. The hooks still
target each subproject via `root:` (e.g. `root: service-a/`), with the command
running `uv run ruff …` inside it.

## Gotchas

- Keep a `check:staged` npm script for biome that uses `--no-errors-on-unmatched` (lefthook may pass paths outside biome's `includes`).
- **Glob path semantics — slashless vs slash (verified on lefthook 1.13).** lefthook matches each glob against the file's **repo-relative path**. `root:` only scopes *which* staged files are considered and sets the run cwd — it does **not** rebase the glob. Two consequences:
  - A **slashless** glob matches the **basename at any depth**: `*.{ts,tsx,vue}` catches `App.vue`, `src/App.vue`, and `src/a/b/Deep.vue` alike. This is almost always what you want — pair it with `root:` to scope the subtree and let the tool's own config (biome `includes`, the line-limit `is_source()` filter) handle path precision.
  - A glob **containing a `/`** matches the full repo-relative path, and `**/` requires ≥1 intervening directory — so `src/**/*.ts` silently **misses** `src/index.ts` (a direct child of `src/`). Worse, with `root: frontend/` the glob `src/**/*.ts` matches **nothing**, because the real paths are `frontend/src/...`, not `src/...`. The miss is silent — the hook still runs, just on a subset (or empty).
  
  Prefer the slashless form. Reach for a path glob only to pin a specific location, and then mind both traps above. Always verify a glob change with a staged probe (`git add` a file at each depth, `lefthook run pre-commit`).
- **Never `root: .`.** Repo root is already the default cwd, so it does nothing — and worse, lefthook strips the leading dot of a dotfile under it, passing a staged `.release-please-manifest.json` to the command as `./release-please-manifest.json`. The tool then errors `No files matching the pattern`. Omit `root` for repo-root commands; use it only for a real subdirectory (`root: frontend/`).
- Keep `uv audit --locked` out of `lefthook.yml` (run it in CI instead) so local commits remain offline-capable.
- Pass `--locked` to every Python hook (`ruff`, `mypy`) so pre-commit fails on a stale `uv.lock` instead of silently rewriting it unstaged or racing with `mypy --locked` in parallel.
- **A hook that runs a test suite is drift.** This covers `pre-commit` and `pre-push`, in any language. Move the suite to the repo's CI workflow ([ci-github](./ci-github.md), or [ci-paths](../monorepo/ci-paths.md) in a monorepo), then remove the hook. If it was the repo's last hook, run `lefthook uninstall` before deleting `lefthook.yml`, or the installed scripts stay in `.git/hooks`.
