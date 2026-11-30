---
tool: jscpd
scope: node
tier: optional
summary: "Fail CI on copied code blocks with jscpd at a zero-clone limit"
targets: ["package.json"]
detect: ["package.json"]
---

# Copied-block check (jscpd)

## What

[jscpd](https://jscpd.dev) scans the source, script and test folders and fails `npm run ci` when a block of 12 or more lines appears twice.

## Why

- An agent copies the nearest example. Every copy is one more place a later fix has to reach.
- The limit is zero, so the first copy fails. The error says where the shared lines go.
- jscpd's defaults (5 lines, 50 tokens) flag import lists and short test setups. On a 35,000-line app they reported 24 clones where these limits reported none; before that app's cleanup these limits reported three: copied test helpers and one fixture built twice.

## Config

Install it as a dev dependency:

```sh
npm install -D jscpd
```

`package.json`:

```json
{
  "scripts": {
    "duplicates": "jscpd src scripts tests --min-lines 12 --min-tokens 80 --format javascript,typescript --ignore '**/generated/**' --reporters console --threshold 0 || (echo 'Copied block found: move the shared lines into one helper (test helpers go in tests/fixtures/) and import it.' >&2; exit 1)",
    "ci": "npm run check && npm run duplicates && npm run typecheck && npm test"
  }
}
```

Replace `src scripts tests` with the folders the repo has, and the `--ignore` glob with its generated or data folders (comma-separated globs). Put `duplicates` in the `ci` aggregate before the slow stages. It has no pre-commit hook: the scan is whole-tree, and `npm run ci` runs it.

## Gotchas

- `--threshold` is a percentage of duplicated lines, so `0` fails on any clone.
- jscpd prints the clone locations and the percentage. The `echo` adds the fix, because the tool's own error does not name one.
- A folder on the command line that does not exist also exits 1 and prints the copied-block hint. List only folders the repo has.
- `tsx`, `jsx`, `svelte` and `vue` are separate formats. Add them to `--format` to scan components.
- Clear a clone between two test files by moving the shared helpers into `tests/fixtures/`. Do not raise the limits.
- `jscpd --dead-code` is a different mode and does not replace [unused-exports](./unused-exports.md).
