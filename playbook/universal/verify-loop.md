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

A repo-local agent skill, `.agents/skills/verify-<repo>/SKILL.md`, that makes the agent drive what a task changed on the real surface (browser, terminal) once per task. This page holds the rule and the skill skeleton; a driver supplies launch, drive and evidence. Drivers: [browser-verify](../node/browser-verify.md) for web UI, and the terminal driver in this page for CLI repos.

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

### Terminal driver

For a CLI. `scripts/verify.sh` starts a tmux session whose program is the working tree and whose config is a throwaway copy of the user's. Replace `SESSION`, the config path copied in `cmd_up`, the `pr-*` glob (the per-repo state the driven commands overwrite, backed up by `up` and restored by `down`), and the `PATH` prefix with the repo's own.

```bash
#!/bin/bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
state="$root/.verify"
SESSION=verify-<repo>
SANDBOX='' EVIDENCE='' GITDIR=''

die() {
  echo "$*" >&2
  exit 1
}

load_state() {
  [[ -f "$state/state.env" ]] || die 'Verify sandbox is not up: run scripts/verify.sh up'
  # shellcheck source=/dev/null
  source "$state/state.env"
}

cmd_up() {
  [[ ! -f "$state/state.env" ]] || die 'Verify sandbox already up: run scripts/verify.sh down first'
  command -v tmux >/dev/null || die 'tmux is required'
  local sandbox src gitdir evidence f
  sandbox=$(mktemp -d)
  src="${XDG_CONFIG_HOME:-$HOME/.config}/<repo>/options.conf"
  mkdir -p "$sandbox/<repo>" "$sandbox/git-state"
  [[ ! -f "$src" ]] || cp "$src" "$sandbox/<repo>/options.conf"
  gitdir=$(git -C "$root" rev-parse --absolute-git-dir)
  for f in "$gitdir"/pr-*; do
    [[ -e "$f" ]] && cp -Rp "$f" "$sandbox/git-state/"
  done
  evidence="$state/evidence/$(date +%Y%m%d-%H%M%S)"
  mkdir -p "$evidence"
  printf 'SANDBOX=%q\nEVIDENCE=%q\nGITDIR=%q\n' "$sandbox" "$evidence" "$gitdir" >"$state/state.env"
  PATH="$root/bin:$PATH" tmux new-session -d -s "$SESSION" -x 200 -y 50 -c "$root" \
    -e "XDG_CONFIG_HOME=$sandbox" -e BASH_SILENCE_DEPRECATION_WARNING=1 bash --norc --noprofile
  printf 'SESSION=%s\nSANDBOX=%s\nEVIDENCE=%s\n' "$SESSION" "$sandbox" "$evidence"
}

cmd_down() {
  load_state
  tmux kill-session -t "$SESSION" 2>/dev/null || true
  rm -rf "$GITDIR"/pr-*
  local f
  for f in "$SANDBOX/git-state"/*; do
    [[ -e "$f" ]] && cp -Rp "$f" "$GITDIR/"
  done
  rm -rf "$SANDBOX" "$state/state.env"
}

cmd_wait() {
  local text="${1:?wait needs TEXT}" end=$((SECONDS + ${2:-30}))
  until tmux capture-pane -p -t "$SESSION" | grep -qF -- "$text"; do
    if ((SECONDS >= end)); then
      tmux capture-pane -p -t "$SESSION" >&2
      die "Timed out waiting for: $text"
    fi
    sleep 0.5
  done
}

cmd_shot() {
  load_state
  tmux capture-pane -p -t "$SESSION" >"$EVIDENCE/${1:?shot needs NAME}.txt"
  echo "$EVIDENCE/$1.txt"
}

cmd="cmd_${1:-}"
declare -F "$cmd" >/dev/null || die 'Usage: scripts/verify.sh up|down|wait TEXT [SECONDS]|shot NAME'
shift
"$cmd" "$@"
```

The skill's `## Drive` section then says:

- Keys go in with `tmux send-keys -t verify-<repo> '<text>' Enter`; the screen is read with `tmux capture-pane -p -t verify-<repo>`.
- Waits are on screen text with `scripts/verify.sh wait '<text>'`, never fixed sleeps.
- Proof is a file the program wrote or a command's output, never "it opened".
- Evidence is one `NN-<step>.txt` capture per step, from `scripts/verify.sh shot NN-<step>`, under `.verify/evidence/<YYYYMMDD-HHMMSS>/`.
- The user's config is the throwaway copy in the sandbox. It is never edited in place, and never edited by hand to stand in for a step.

### `AGENTS.md`

```markdown
After the last edit of a task that changed a file in the Source map of `.agents/skills/verify-<repo>/SKILL.md`, follow that skill once.
```

## Gotchas

- tmux drives the program's tty but bypasses the outer terminal app, so paste bugs in the terminal emulator are not reproduced.
- tmux takes a new session's `PATH` from the client that runs `new-session`, not from `-e`. Prefix the `tmux` command itself, as the script does.
- `wait` text must not appear in the typed command: the echoed command line matches too.
- In a multi-select fzf picker, Space marks the focused row. Filter with text that has no spaces.
- Add `.verify/` to `.gitignore`. A repo that ignores `.agents/skills/*` also needs `!.agents/skills/verify-<repo>/`.
- Redirect stdout when a command would otherwise write the clipboard.
- Back up and restore any per-repo state the driven command overwrites.
