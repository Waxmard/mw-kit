---
tool: unused-exports
scope: node
tier: optional
summary: "Fail CI on exports nothing imports, and on exports only tests use"
targets: ["scripts/check-unused-exports.mjs"]
detect: ["**/*.{ts,tsx}"]
---

# Unused exports check

## What

A dependency-free Node script (`scripts/check-unused-exports.mjs`) that fails when a shared module exports a name no other source file mentions, or a name only tests mention.

## Why

- Agents export by default and leave the export behind when its last caller goes. The next reader takes it for public API and keeps it alive.
- A function that only its tests call is dead code with a passing test.
- Each error names the file, the export and the fix, so the agent that caused it can clear it without a review round.

## Config

### `scripts/check-unused-exports.mjs`

Set the five constants. `SCAN_DIRS` and `SCAN_FILES` are every place an import can come from. `SOURCE_TEXT` picks the files read inside those folders. `CHECKED` picks the files whose exports are checked. `TESTS` marks the files whose mentions count only as test use. All paths are relative to the repo root.

```js
import { readdirSync, readFileSync, realpathSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const SCAN_DIRS = ['src', 'tests'];
const SCAN_FILES = ['vite.config.ts'];
const SOURCE_TEXT = /\.(ts|tsx)$/;
const CHECKED = /^src\/lib\/.*\.ts$/;
const TESTS = /^tests\/|\.(test|spec)\./;

const declaration =
  /^export\s+(?:async\s+)?(?:function\*?|const|let|class|type|interface|enum)\s+([A-Za-z_$][\w$]*)/gm;

// ponytail: counts name mentions as text, so a same-named property or local hides an unused export, and `export { a }` lists are not read. Switch to knip if that bites.
export function findUnusedExports({ texts, checked, tests }) {
  const errors = [];
  for (const [file, text] of texts) {
    if (!checked.test(file)) continue;
    for (const [, name] of text.matchAll(declaration)) {
      const mention = new RegExp(`(?<![\\w$])${name.replaceAll('$', '\\$')}(?![\\w$])`, 'g');
      const count = (value) => value.match(mention)?.length ?? 0;
      let source = 0;
      let tested = 0;
      for (const [other, otherText] of texts) {
        if (other === file) continue;
        if (tests.test(other)) tested += count(otherText);
        else source += count(otherText);
      }
      if (source) continue;
      if (!tested) {
        errors.push(
          `${file}: ${name} is not used outside this file. Remove "export", or delete it if this file does not use it either.`,
        );
      } else if (count(text) === 1) {
        errors.push(
          `${file}: only tests use ${name}. Delete it with its tests, switch the tests to the function the app calls, or move it to tests/fixtures/.`,
        );
      }
    }
  }
  return errors;
}

if (process.argv[1] && import.meta.url === pathToFileURL(realpathSync(process.argv[1])).href) {
  const files = [
    ...SCAN_DIRS.flatMap((dir) =>
      readdirSync(dir, { recursive: true })
        .filter((file) => SOURCE_TEXT.test(file))
        .map((file) => join(dir, file)),
    ),
    ...SCAN_FILES,
  ];
  const texts = new Map(files.map((file) => [file, readFileSync(file, 'utf8')]));
  const errors = findUnusedExports({ texts, checked: CHECKED, tests: TESTS });
  for (const error of errors) console.error(error);
  if (errors.length) process.exitCode = 1;
  else console.log('unused-exports OK');
}
```

### `scripts/check-unused-exports.test.mjs`

Run it with `node --test` from the repo's existing test command.

```js
import assert from 'node:assert/strict';
import test from 'node:test';
import { findUnusedExports } from './check-unused-exports.mjs';

const check = (files) =>
  findUnusedExports({ texts: new Map(Object.entries(files)), checked: /^src\/lib\//, tests: /^tests\// });

test('an export that source uses, or that its own file and its tests use, passes', () => {
  assert.deepEqual(
    check({
      'src/lib/a.ts': 'export const used = 1;\nexport function internal() {}\nconst again = internal();\n',
      'src/routes/page.ts': "import { used } from '../lib/a.ts';\nexport const load = used;\n",
      'tests/a.test.ts': "import { internal } from '../src/lib/a.ts';\n",
    }),
    [],
  );
});

test('every kind of unused export is reported', () => {
  assert.deepEqual(
    check({
      'src/lib/a.ts': 'export type Local = number;\nexport const local: Local = 1;\nexport function onlyTested() {}\n',
      'tests/a.test.ts': "import { onlyTested } from '../src/lib/a.ts';\n",
    }),
    [
      'src/lib/a.ts: Local is not used outside this file. Remove "export", or delete it if this file does not use it either.',
      'src/lib/a.ts: local is not used outside this file. Remove "export", or delete it if this file does not use it either.',
      'src/lib/a.ts: only tests use onlyTested. Delete it with its tests, switch the tests to the function the app calls, or move it to tests/fixtures/.',
    ],
  );
});
```

### `package.json`

Add the script and put it in the `ci` aggregate before the slow stages. A repo that drives CI from `make` adds an `unused-exports` target that runs the same command.

```json
{
  "scripts": {
    "unused-exports": "node scripts/check-unused-exports.mjs",
    "ci": "npm run check && npm run unused-exports && npm run typecheck && npm test"
  }
}
```

## Lefthook

```yaml
pre-commit:
  commands:
    unused-exports:
      glob: "*.{ts,tsx}"
      run: node scripts/check-unused-exports.mjs
```

The glob is slashless on purpose: see the glob gotcha in [lefthook.md](../universal/lefthook.md). Use the extensions in `SOURCE_TEXT`.

## Accepted alternative

A repo that already runs [knip](https://knip.dev) keeps it: it resolves imports instead of matching text, and it also reports unused files and dependencies.

## Gotchas

- Leave files a framework reads by convention out of `CHECKED`: SvelteKit `+page.ts`, Next.js `page.tsx`, a package's public `index.ts`. Nothing imports their exports by name.
- An export that its own file uses and its tests import passes on purpose: an internal exported for its unit test.
- The check matches names as text. A property or local with the same name in another file hides an unused export, and `export { a }` lists are not read.
- Add the component extension to `SOURCE_TEXT` (`svelte`, `vue`) so a use inside a component counts.
- When tests sit beside the source, `TESTS` must match them, or a test-only export passes as used.
- There is no inline suppression. An export kept on purpose goes behind a narrower `CHECKED`.
- `jscpd --dead-code` does not replace this check. On a tree where this script reported 37 exports, `jscpd --dead-code --dead-code-categories unused-export` (jscpd 5.4) reported none.
- Format both scripts with the repo's formatter. The error strings are the part to keep identical.
