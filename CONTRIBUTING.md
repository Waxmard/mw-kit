# Contributing to mw-kit

## Branching
`main` is the default and target branch — branch off the latest `main`, never push to it
directly. Every change lands through a pull request.

    git switch main && git pull
    git switch -c feat/short-description

## Commit Messages
We follow [Conventional Commits](https://www.conventionalcommits.org/): `<type>(<scope>): <subject>`.
`feat:` → minor, `fix:` → patch, `!`/`BREAKING CHANGE:` → major. `docs`/`chore`/`refactor`/`test`
are used as normal. See [`.git-ai-instructions`](.git-ai-instructions) for this repo's
type-classification deltas (e.g. new tool pages or recommendations use `feat`, config/frontmatter fixes use `fix`, and rewording uses `docs`).

Let [git-wax](https://github.com/Waxmard/git-wax) draft a conventional commit from staged changes.
Install the CLI once with `npm install -g @waxmard/git-wax` (or `brew install waxmard/tap/git-wax`), then:

    git add -A
    git-wax commit                     # prints a Conventional Commits message to stdout — review it
    git commit -m "$(git-wax commit)"  # …or commit with it in one line

Run `git-wax setup` once to configure a provider.

## Pull Requests
Always open one — even for small changes.

- **Squash on merge.** The branch's WIP commits collapse into a single commit on `main`,
  so the **squashed title and body must be the real, conventional message** — that line is
  what release tooling would read. Let git-wax draft it: `git-wax pr --base main`.
- **Reference the ticket.** If the change closes or relates to a ticket, add `#<ticketnum>`
  to the description so the PR links back to the issue.
- **Keep it focused.** One logical change per PR keeps review and the history clean.

## Review & Approval
- A [CODEOWNER](.github/CODEOWNERS) is auto-requested; one human
  approval is required to merge.

## Deploys & Releases
No automated release tooling yet — no tags or `CHANGELOG.md` exist. If that changes,
wire up [release-please](https://github.com/googleapis/release-please) (see the
`universal/releases-github` playbook page) so it can read the conventional commit
history already being kept.
