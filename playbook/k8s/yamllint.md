---
tool: yamllint
scope: k8s
tier: baseline
summary: "Lint all YAML for syntax/style, tuned for kubectl-style manifests"
targets: [".yamllint"]
detect_content: ["^kind:\\s"]
---

# yamllint

## What

[yamllint](https://www.yamllint.com/) checks every YAML file for syntax errors and
style problems — duplicate keys, tabs, bad indentation, trailing whitespace, missing
final newline. In a manifest repo where YAML *is* the product and whitespace is
load-bearing, it catches "it parsed but meant something else" bugs.

## Why

- **Duplicate keys are silent data loss.** YAML keeps the last value; yamllint is the
  only thing that flags `env:` declared twice in one container.
- **Tabs and trailing whitespace** creep into hand-edited manifests and break block
  scalars or indentation in non-obvious ways. yamllint catches them mechanically.

## Config

`.yamllint` at repo root. The non-negotiable line is `indent-sequences: consistent` —
without it yamllint's default floods on every Kubernetes manifest (see Gotchas):

```yaml
# Relaxed yamllint config for Kubernetes / Argo CD manifests.
extends: default

rules:
  document-start: disable # k8s manifests routinely omit the leading ---
  indentation:
    spaces: 2
    indent-sequences: consistent # allow the kubectl-style non-indented block lists
  line-length:
    max: 200
    level: warning # long image refs / URLs shouldn't fail the build
  comments:
    min-spaces-from-content: 1
  truthy:
    check-keys: false # allow keys like `on:` without truthy warnings
```

### Only when the repo has a `.gitignore`

Add at top level of `.yamllint` so ignored build/rendered directories are skipped:

```yaml
ignore-from-file: .gitignore
```

`yamllint` fails fatally (`FileNotFoundError`) if `ignore-from-file` names a file that does not exist, so omit it in repos without `.gitignore`.

### Lefthook

```yaml
pre-commit:
  commands:
    yamllint:
      glob: "*.{yaml,yml}"
      run: yamllint {staged_files}
```

Needs yamllint on PATH (`uv tool install yamllint`, `uvx yamllint -c .yamllint`, or `brew install yamllint`).

### CI job (GitHub Actions)

`.github/workflows/yamllint.yml`:

```yaml
name: yamllint
on:
  pull_request:
    paths: ["**/*.yaml", "**/*.yml", ".yamllint"]
  push:
    branches: [main]
    paths: ["**/*.yaml", "**/*.yml", ".yamllint"]

jobs:
  yaml-lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - run: pip install --no-cache-dir yamllint==X.Y.Z # pin to latest stable
      - run: yamllint .
```

Zero-install alternatives: `uvx yamllint -c .yamllint .` or container image `cytopia/yamllint:1`.

## Gotchas

- **`indent-sequences: consistent` is mandatory for k8s.** Manifests use the kubectl
  style where a block sequence sits at the *same* indent as its parent key:

  ```yaml
  spec:
    rules:
    - matches: ...     # '-' at col 2, NOT col 4
  ```

  yamllint's `default` profile expects sequences indented two further spaces and will
  report `wrong indentation: expected 4 but found 2` on essentially every file.
  `consistent` accepts either style as long as a file doesn't mix them — so it still
  catches the genuine within-file inconsistency (one list indented, another not).
- **Adopting on an existing repo floods the first run.** After the sequence-indent
  fix (config, not edits), expect a short tail of *real* issues — a stray tab,
  trailing spaces, a missing EOF newline. Fix those; they're exactly what the tool
  is for.
- **`line-length` as `warning`, not error.** Image refs (`registry/long/path:sha`) and
  annotation URLs blow past any sane column limit. Warnings don't fail CI (yamllint
  exits non-zero only on errors unless you pass `--strict`), so leave them visible
  without blocking.
- **`ignore-from-file: .gitignore` requires `.gitignore` to exist.** Unlike git, `yamllint` does not silently skip a missing ignore file — it aborts with `FileNotFoundError: [Errno 2] No such file or directory: '.gitignore'`. Only include the key in repos that commit a `.gitignore`.
