---
tool: verify-loop
scope: universal
tier: optional
summary: "Per-task agent drive of changed user-facing behavior, once after the last edit, with saved evidence"
targets: [".agents/skills/verify-*/SKILL.md", "AGENTS.md"]
detect: [".agents/skills/verify-*/SKILL.md"]
---

# Verification loop

## What

A repo-local agent skill, `.agents/skills/verify-<repo>/SKILL.md`, that makes the agent drive what a task changed on the real surface once per task. This page holds the rule and the skill skeleton; a driver supplies launch, drive and evidence. Current driver: [browser-verify](../node/browser-verify.md) for web UI.

## Why

- Lint, types and unit tests can pass on behavior that does not work on the real surface. Driving the changed behavior catches that before the user does.
- The scope keeps it cheap enough to run on every task: once, after the last edit, at most two journeys, only the changed behavior. The full sweep stays an explicit request.
- An agent that ends with "here is what to test by hand" when it could have driven it leaves the cheapest check to the user.

## Config

### `.agents/skills/verify-<repo>/SKILL.md`

The first section is the rule. Keep its wording; fill the placeholders.

```markdown
## When to run

Once per task, after the last edit and after the task's checks pass (`<check commands>`, or `make ci`), when the task changed a file named in the Source map. Never after each edit. Tasks that changed only other files (<the folders and file types outside the Source map>) skip it, as do minor styling tweaks and single-line fixes.

Scope of that run:

1. Look up each file the task changed in the Source map.
2. Drive at most two journeys: the ones the most changed files map to, ties broken by <journey list> order.
3. In each, drive only the steps for the behavior the task changed, plus the earlier steps that create the state they need (<examples of that state>).
4. Report every other mapped journey, every skipped step, and every behavior the driver cannot reach that the task touched as not driven.

Drive both journeys in one `<up command>` session, then run `<down command>`.

When a step fails, read the source for that behavior before changing anything. If the app does what the task intended and the step is out of date, fix the step and drive it once more. If the app is wrong, fix the app, rerun the task's checks, and drive that step once more. If it still fails, stop, run `<down command>`, and report the failure with its evidence path.

The full sweep (every journey, in <journey list> order) runs only when the user asks, normally at the end of a branch.
```

The remaining sections, in this order:

- `## Source map`: the map below, or a link to where the driver keeps it.
- `## Launch`: what `<up command>` starts, where it logs, and the shared state it never touches.
- `## Drive`: how to send input, wait on the result and read it.
- `## Not driven here`: what the driver cannot show. Each one a task touches is reported as not driven, with the manual steps that would check it. State is never written by script to stand in for them.
- `## Evidence`: evidence files go in `.verify/evidence/<YYYYMMDD-HHMMSS>/` as `NN-<step>.<ext>`; the final report lists what was driven, the evidence paths, and what was not driven.
- `## Cleanup`: `<down command>` after the last drive and after every failed attempt.
- `## Upkeep`: the block below.
- `## Gotchas`: facts read from source or seen while driving, never guesses.

```markdown
## Upkeep

Triggered by "audit the verify skill".

1. For each journey, read the source it names and fix drift in labels, messages and file names.
2. Drive every journey once live.
3. Edit only this skill and `scripts/verify.sh`, never product code.
4. A behavior the app no longer has is either skill drift (fix the skill) or a product bug (report it; do not paper over it).

Report the outcome as one of `clean`, `changed`, or `blocked`, with the evidence paths.
```

### Source map

Which journey to drive for a changed source file. Each line names at most two journeys, the most direct first. A path the driver cannot reach still gets a line, so the report names it.

```markdown
## Source map

- `lib/setup.sh`, `lib/config.sh` → Wizard
- `lib/discovery.sh` → Model list, Wizard
- `bin/app` (`cmd_commit`) → not driven (acts on the user's staged changes)
```

### `AGENTS.md`

```markdown
After the last edit of a task that changed a file in the Source map of `.agents/skills/verify-<repo>/SKILL.md`, follow that skill once.
```

## Gotchas

- Add `.verify/` to `.gitignore`. A repo that ignores `.agents/skills/*` also needs `!.agents/skills/verify-<repo>/`.
- Back up and restore any per-repo state the driven command overwrites.
