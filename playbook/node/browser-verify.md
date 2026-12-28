---
tool: browser-verify
scope: node
tier: optional
summary: "Per-task agent browser drive of changed UI, scoped by a checked source map"
targets: ["scripts/check-feature-map.mjs", "scripts/verify.sh", ".agents/skills/verify-*/SKILL.md", ".agents/skills/verify-*/drive.mjs", ".agents/skills/verify-*/features/README.md", "Makefile", "lefthook.yml", "AGENTS.md"]
detect: ["**/*.{tsx,jsx,svelte,vue}"]
---

# Browser verification loop

## What

The browser driver for [verify-loop](../universal/verify-loop.md): a repo-local agent skill that drives the app in a browser after a task changes UI. Five parts:

- `.agents/skills/verify-<repo>/SKILL.md`: when to run, how to launch, drive, collect evidence and clean up.
- `.agents/skills/verify-<repo>/drive.mjs`: opens the tab, waits for controls and fades, and lists what is on screen when a control is missing.
- `.agents/skills/verify-<repo>/features/`: one file per feature area with drive bullets, plus a `README.md` holding the Index and the Source map (which feature files to drive for each UI source file).
- `scripts/verify.sh`: `up` starts a dedicated local server, `down` stops it.
- `scripts/check-feature-map.mjs`: fails when the feature files and the source disagree.

[playwright.md](./playwright.md) covers fixed tests that run in CI. This loop is an agent driving the screens a task just changed, with screenshots as evidence.

## Why

- The Source map turns "what should I drive" into a lookup. The checker keeps the map complete: a new UI file with no line fails the commit.
- Labels and ids written in feature files are checked against the source, so a renamed button fails `make ci` instead of a later drive.
- Written advice about waiting did not stop missed controls. The helper builds the waits into the usual method names, so the agent gets them without remembering anything.

## Config

### `scripts/check-feature-map.mjs`

Set the four constants. `SOURCE_TEXT` picks the files searched for labels and ids. `UI_SOURCE` picks the files that must be in the Source map. Both are matched against paths relative to `SRC_DIR`.

```js
import { existsSync, readdirSync, readFileSync, realpathSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const FEATURES_DIR = '.agents/skills/verify-<repo>/features';
const SRC_DIR = 'src';
const SOURCE_TEXT = /\.(ts|tsx)$/;
const UI_SOURCE = /\.tsx$/;

const escapeRegExp = (text) => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

export function checkFeatureMap({ readme, features, source, sources }) {
  const errors = [];
  const linked = new Set([...readme.matchAll(/\(([^)\s]+\.md)\)/g)].map((match) => match[1]));
  for (const file of Object.keys(features)) {
    if (!linked.has(file)) errors.push(`features/README.md does not list ${file}: add it to the index`);
  }
  for (const file of linked) {
    if (!(file in features)) {
      errors.push(`features/README.md links ${file}, which does not exist: remove the entry or restore the file`);
    }
  }
  const sourceMap = readme.split(/^## /m).find((section) => section.startsWith('Source map\n')) ?? '';
  const mapped = sourceMap
    .split('\n')
    .filter((line) => line.startsWith('- '))
    .flatMap((line) => [...line.split('→')[0].matchAll(/`([^`]+)`/g)].map((match) => match[1]));
  for (const file of sources) {
    if (!mapped.includes(file)) {
      errors.push(`features/README.md does not map ${file}: add it to the Source map with the feature file to drive`);
    }
  }
  for (const file of mapped) {
    if (!sources.includes(file)) {
      errors.push(`features/README.md maps ${file}, which does not exist: remove it or fix the path`);
    }
  }
  for (const [file, text] of Object.entries(features)) {
    for (const [, label] of text.matchAll(/`aria\/([^`]+)`/g)) {
      if (!new RegExp(`["'\`>]\\s*${escapeRegExp(label)}\\s*["'\`<]`).test(source)) {
        errors.push(
          `${file}: label "${label}" is not in the source: update the feature file to the current label, or drive that control from tab.observe()`,
        );
      }
    }
    for (const [, id] of text.matchAll(/`#([A-Za-z][\w-]*)`/g)) {
      if (!source.includes(`id="${id}"`)) {
        errors.push(
          `${file}: id "${id}" is not in the source: update the feature file to the current id, or drive that control by label`,
        );
      }
    }
  }
  return errors;
}

if (process.argv[1] && import.meta.url === pathToFileURL(realpathSync(process.argv[1])).href) {
  const rootDir = resolve(dirname(fileURLToPath(import.meta.url)), '..');
  const featuresDir = join(rootDir, FEATURES_DIR);
  if (!existsSync(featuresDir)) {
    console.error(`features directory missing: ${FEATURES_DIR}`);
    process.exitCode = 1;
  } else {
    const features = {};
    for (const file of readdirSync(featuresDir)) {
      if (file.endsWith('.md') && file !== 'README.md') features[file] = readFileSync(join(featuresDir, file), 'utf8');
    }
    const srcDir = join(rootDir, SRC_DIR);
    const files = readdirSync(srcDir, { recursive: true });
    const source = files
      .filter((file) => SOURCE_TEXT.test(file))
      .map((file) => readFileSync(join(srcDir, file), 'utf8'))
      .join('\n');
    const sources = files.filter((file) => UI_SOURCE.test(file));
    const readmePath = join(featuresDir, 'README.md');
    const readme = existsSync(readmePath) ? readFileSync(readmePath, 'utf8') : '';
    const errors = checkFeatureMap({ readme, features, source, sources });
    for (const error of errors) console.error(error);
    if (errors.length) process.exitCode = 1;
  }
}
```

### `scripts/check-feature-map.test.mjs`

Run it with `node --test` from the repo's existing test command.

```js
import assert from 'node:assert/strict';
import test from 'node:test';
import { checkFeatureMap } from './check-feature-map.mjs';

const source = `<Button accessibilityLabel="Create" />\n<Text>\n  My lists\n</Text>\n<input id="list-title" />`;
const sources = ['screens/HomeScreen.tsx'];

test('a map that matches the source passes', () => {
  const readme =
    '## Index\n\n- [home](home.md): lists\n\n## Source map\n\n- `screens/HomeScreen.tsx` → [home](home.md)\n';
  const features = { 'home.md': '`aria/Create`\n`aria/My lists`\n`#list-title`' };
  assert.deepEqual(checkFeatureMap({ readme, features, source, sources }), []);
});

test('every kind of drift is reported', () => {
  const readme =
    '## Index\n\n- [home](home.md): lists\n- [gone](gone.md): removed\n\n## Source map\n\n- `screens/Old.tsx` → [home](home.md)\n\n## Entry contract\n\n- `not/a/source.tsx`\n';
  const features = { 'home.md': '`aria/Create list`\n`#missing`', 'extra.md': '`aria/Create`' };
  assert.deepEqual(checkFeatureMap({ readme, features, source, sources }), [
    'features/README.md does not list extra.md: add it to the index',
    'features/README.md links gone.md, which does not exist: remove the entry or restore the file',
    'features/README.md does not map screens/HomeScreen.tsx: add it to the Source map with the feature file to drive',
    'features/README.md maps screens/Old.tsx, which does not exist: remove it or fix the path',
    'home.md: label "Create list" is not in the source: update the feature file to the current label, or drive that control from tab.observe()',
    'home.md: id "missing" is not in the source: update the feature file to the current id, or drive that control by label',
  ]);
});
```

### `scripts/verify.sh`

One dedicated dev server on its own port. Replace the port and the start line with the app's own.

```bash
#!/bin/bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
state="$root/.verify"
PORT="${VERIFY_PORT:-5199}"
URL="http://127.0.0.1:$PORT"
DEV_PID=""

die() {
  echo "$*" >&2
  exit 1
}

load_state() {
  [[ -f "$state/state.env" ]] || return 1
  # shellcheck source=/dev/null
  source "$state/state.env"
}

healthy() {
  [[ -n "$DEV_PID" ]] && kill -0 "$DEV_PID" 2>/dev/null && curl -sf "$URL/" >/dev/null
}

cmd_up() {
  if load_state; then
    healthy || die 'Verify server is not healthy: run make verify-down, then make verify-up (log: .verify/dev.log)'
    echo "URL=$URL"
    return
  fi
  if lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null; then
    die "Port $PORT is in use: stop that process or set VERIFY_PORT"
  fi
  mkdir -p "$state/evidence"
  cd "$root"
  nohup node node_modules/vite/bin/vite.js dev --host 127.0.0.1 --port "$PORT" --strictPort \
    </dev/null >"$state/dev.log" 2>&1 &
  DEV_PID=$!
  printf 'PORT=%q\nURL=%q\nDEV_PID=%q\n' "$PORT" "$URL" "$DEV_PID" >"$state/state.env"
  local end=$((SECONDS + 60))
  until healthy; do
    if ! kill -0 "$DEV_PID" 2>/dev/null || ((SECONDS >= end)); then
      tail -n 30 "$state/dev.log" >&2
      cmd_down
      die 'Dev server did not start within 60s; see .verify/dev.log'
    fi
    sleep 1
  done
  echo "URL=$URL"
  echo "Evidence: $state/evidence"
}

cmd_down() {
  load_state || true
  if [[ -n "$DEV_PID" ]] && kill -0 "$DEV_PID" 2>/dev/null; then
    pkill -TERM -P "$DEV_PID" 2>/dev/null || true
    kill "$DEV_PID" 2>/dev/null || true
    local end=$((SECONDS + 10))
    while kill -0 "$DEV_PID" 2>/dev/null && ((SECONDS < end)); do sleep 1; done
  fi
  rm -f "$state/state.env"
  local holder
  holder=$(lsof -nP -tiTCP:"$PORT" -sTCP:LISTEN 2>/dev/null || true)
  [[ -z "$holder" ]] || echo "warning: port $PORT still held by pid $holder" >&2
}

cmd="cmd_${1:-}"
declare -F "$cmd" >/dev/null || die 'Usage: scripts/verify.sh up|down'
"$cmd"
```

### `.agents/skills/verify-<repo>/drive.mjs`

Opens the tab and wraps omp's browser. Clicks, fills and waits allow 10 s for the control and let fades finish first. On a miss, the error lists the controls on screen. Set `DEVICE` and `DIALOGS` (`accept` or `dismiss`). Add the repo's own helpers, such as a storage reset or bottom navigation, to the returned object.

```js
const DEVICE = 'iPhone 15';
const DIALOGS = 'dismiss';
const TIMEOUT = 10_000;
const MAX_FADE = 2_000;
const ACTIONS = ['click', 'fill', 'type', 'check', 'uncheck', 'select'];

export async function start(browser, url) {
  const page = await browser.open({ name: 'verify', app: 'own' });
  await page.emulate({ device: DEVICE });
  await page.setDialogs(DIALOGS);
  await page.goto(url);

  const settle = () =>
    page.evaluate(async (maxFade) => {
      const fades = document
        .getAnimations()
        .filter(
          (animation) =>
            animation.playState === 'running' && animation.effect?.getComputedTiming().endTime !== Infinity,
        )
        .map((animation) => animation.finished);
      await Promise.race([Promise.allSettled(fades), new Promise((resolve) => setTimeout(resolve, maxFade))]);
    }, MAX_FADE);

  const onScreen = async () => {
    const { elements } = await page.observe({ viewportOnly: true });
    return elements
      .filter(({ name }) => name)
      .slice(0, 40)
      .map(({ role, name }) => `${role} "${name.slice(0, 60)}"`)
      .join(', ');
  };

  const waitFor = async (selector, { state, hidden, timeout = TIMEOUT } = {}) => {
    if (hidden || state === 'hidden' || state === 'detached') {
      return page.waitForSelector(selector, { hidden: true, timeout });
    }
    try {
      return await page.waitForSelector(selector, { visible: true, timeout });
    } catch (error) {
      throw new Error(`${error.message}\nOn screen: ${await onScreen()}`, { cause: error });
    }
  };

  const actions = Object.fromEntries(
    ACTIONS.map((action) => [
      action,
      async (selector, ...args) => {
        await waitFor(selector);
        await settle();
        return page[action](selector, ...args);
      },
    ]),
  );

  return {
    ...page,
    ...actions,
    waitFor,
    waitForSelector: waitFor,
    observe: async (options) => {
      await settle();
      return page.observe(options);
    },
    screenshot: async (options) => {
      await settle();
      return page.screenshot(options);
    },
  };
}
```

### `.agents/skills/verify-<repo>/SKILL.md`

Frontmatter description, so the skill loads at the right moment:

```yaml
description: 'Use once after the last edit of a task that changed <the UI source files>, or for "verify", "smoke test", "show me a screenshot", or "audit the verify skill": starts <what verify-up starts>, drives the scoped feature journeys in the browser at <device> size, and captures evidence.'
```

Use the `## When to run` and `## Upkeep` blocks from [verify-loop](../universal/verify-loop.md) with `<up command>` = `make verify-up`, `<down command>` = `make verify-down`, journeys = feature files, steps = drive bullets, `<journey list>` = Index, and the Source map kept in `features/README.md`. Upkeep starts with one more step: fix the index and the Source map until `make feature-map` passes. It also fixes drift in sub-features, paths and ids, and drives every feature once with the proof bar in `features/README.md`.

The remaining sections, in this order:

- `## Launch`: what `make verify-up` starts, its port and log, and the shared services it never touches.
- `## Drive`: the tab setup below, then the selector, wait and dialog rules.
- `## Not driven here`: what the browser cannot show (native sign-in, the on-screen keyboard, push, anything in the native shell). Each one a task touches is reported as not driven, with the device steps that would check it. State is never written by script to stand in for them.
- `## Evidence`: screenshots go in `.verify/evidence/<YYYYMMDD-HHMMSS>-<feature>/` as `NN-<step>.png`; the final report lists what was driven, the evidence paths, and what was not driven.
- `## Cleanup`: close the tab, then `make verify-down` after the last drive and after every failed attempt.
- `## Feature map`: one paragraph pointing at the features README and naming what `make feature-map` fails on.
- `## Upkeep`: the verify-loop block.
- `## Gotchas`: facts read from source or seen while driving, never guesses.

Tab setup for `## Drive`:

```js
const url = 'http://127.0.0.1:5199';
const { start } = await import(`${process.cwd()}/.agents/skills/verify-<repo>/drive.mjs`);
const tab = await start(browser, url);
```

Always open the tab with `start`, never `browser.open`.

### `.agents/skills/verify-<repo>/features/README.md`

Seven sections in this order. The checker reads the Index links and the Source map bullets.

```markdown
# <App> feature map

A user-facing sitemap of the app: what each feature is, how a user reaches it, how to drive it in the browser, and the end state that proves it works. `../SKILL.md` covers launching, evidence and cleanup; this directory says what to drive.

## Baseline

Every feature file starts from this state unless it says otherwise:

- `make verify-up` has run and the tab from `../SKILL.md` is open.
- <the storage reset or session seed: the only scripted write to app state, and why it is needed>

A journey that needs more than this says how to create it through the UI.

## Proof and skip reporting

- Evidence goes in `.verify/evidence/<YYYYMMDD-HHMMSS>-<feature>/`.
- Take numbered screenshots `NN-<step>.png` of both the action and the resulting state.
- Run a `tab.reload()` round-trip for anything that must persist.
- Reads (storage, an API read-back) confirm what the UI did. A script that writes state is never the proof.
- "It opens" is not proof: reach the end state the bullet names.
- Report the sub-features driven, the evidence paths, and what was not driven, each named with its prerequisite. Never weaken a journey to make it pass.

## Selector convention

- `` `aria/<label>` `` is written only for a label that appears verbatim in the source as a whole string literal or element text. `` `#<id>` `` is written only for an `id="…"` that appears verbatim in the source. `make feature-map` fails otherwise.
- Labels that hold a name or a count, labels that appear more than once on one screen, and browser pop-ups are never written in those two forms. Describe them in words and drive them from `tab.observe()`.
- Wait on text, a selector or a URL. No fixed sleeps.

## Full sweep order

The full sweep runs only when the user asks; a normal drive is scoped by the Source map (see ../SKILL.md). Run the Index top to bottom. <what each file resets or re-seeds first>

## Index

- [lists-home](lists-home.md): home list, empty state, create list
- [item-detail](item-detail.md): item details, edit, delete

## Source map

Which feature file to drive for a changed source file. Paths are relative to `src/`. Each line names at most two feature files, the most direct first. `make feature-map` fails when a UI source file is not named here, or when a path named here no longer exists.

- `screens/HomeScreen.tsx`, `components/ListCard.tsx` → [lists-home](lists-home.md)
- `components/Modal.tsx` → [lists-home](lists-home.md), [item-detail](item-detail.md)
- `components/PushSettings.tsx` → not driven (needs the iPhone app): report the iPhone steps instead

## Entry contract

Every feature file has:

- an H1 and a one-line summary;
- exactly four H2s in this order: `## Sub-features`, `## How to get to it (user POV)`, `## Driving it in the browser`, `## Gotchas`;
- drive bullets of the form `action → observable end state`;
- every sub-feature the browser cannot show marked as such in `## Sub-features` and left out of the drive bullets;
- behavior-level wording short enough to run without reading source, with quoted wording copied from the source.

`## Gotchas` holds only known limits and facts read from source or seen while driving, never guesses.
```

### `AGENTS.md`

Two lines: the trigger, and the exception to any rule against starting the dev server.

```markdown
- After changing UI or user-visible behavior, update the matching `.agents/skills/verify-<repo>/features/*.md` file in the same change. After the last edit of a task that changed a file in that skill's Source map, follow the skill once.
- `make verify-up` is the exception to "do not start the dev server": it starts its own server on its own port, and `make verify-down` stops it.
```

## Makefile

Add `feature-map` to the `ci` target. A repo that drives CI from npm scripts adds `"feature-map": "node scripts/check-feature-map.mjs"` there instead.

```makefile
feature-map:
	@node scripts/check-feature-map.mjs

verify-%:
	bash scripts/verify.sh $*
```

## Lefthook

```yaml
pre-commit:
  commands:
    feature-map:
      glob:
        - "*.{ts,tsx}"
        - ".agents/skills/verify-*/features/*.md"
      run: node scripts/check-feature-map.mjs
```

The source glob is slashless on purpose: see the glob gotcha in [lefthook.md](../universal/lefthook.md). Use the app's own source extensions.

## Gotchas

- The checker reads Source map paths only from bullet lines under `## Source map`, left of the `→`. A table, or a path written anywhere else in the README, is not read.
- Source map paths are relative to `SRC_DIR` with nothing stripped, so a changed path from `git diff --name-only` minus that prefix is the lookup key.
- A file the browser cannot reach still needs a line. End it with `→ not driven (<reason>)` so the checker passes and the report names it.
- Add logic split out of a screen (React hooks, Vue composables) to `UI_SOURCE` when a change there changes what the screen does.
- Exclude test files from both regexes when tests sit beside the source. A label repeated in a test would satisfy the label check.
- `verify.sh` must never reach shared data. Blank the backend variables on the start line, or start a throwaway backend as a second process and track its PID in `state.env` beside `DEV_PID`.
- Use a port no other local server uses, so `verify-up` works while the user's own dev server is running.
- A confirm raised on a tab with no dialog policy hangs it. `start` sets the policy; to answer one confirm differently, call `tab.setDialogs` before the click and set it back after.
- In omp's WebKit browser, `waitFor` and `waitForSelector` ignore `state: 'hidden'` and can return while the element is still there. Only `{ hidden: true }` works; `drive.mjs` translates the other form.
- `tab.id(n).click()` does not wait for fades. Call `tab.observe()` right before it, which does.
- `aria/` never matches a `<summary>`. Click collapsed sections by CSS.
- Do not select a navigation link by `href` when the app changes that address, for example to reopen the last item. Select it by position or label inside its `nav`.
- Format the scripts with the repo's formatter. The error strings are the part to keep identical.
