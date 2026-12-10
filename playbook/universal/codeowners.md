---
tool: codeowners
scope: universal
tier: baseline
summary: "Required reviewers auto-assigned per path"
targets: [".github/CODEOWNERS"]
adopt_when: "two or more people have write access to the repo"
---

# CODEOWNERS

## What

Maps path globs to owners. Owners of a touched path are auto-requested on the PR;
their approval is **required to merge** only when the ruleset sets `require_code_owner_review: true`.

## Why

- Puts review ownership in a file, not in memory.

## Config

**GitHub** — `.github/CODEOWNERS`:

```
*                       @{{owner}}

/backend/               @{{backend-owner}}
/frontend/              @{{frontend-owner}}
*.tf                    @{{infra-owner}}

/.github/CODEOWNERS     @{{owner}}
```

To block merges on owner approval, set `require_code_owner_review: true` in the [github-settings](./github-settings.md) ruleset.


## Gotchas

- **Last match wins.** Keep `*` first; narrower rules below override it.
- **Without branch protection it's advisory** — reviewers are requested, merge isn't blocked.
- Owners without write access are **silently
  ignored**. Prefer teams/groups (`@org/team`) over individuals so one absence doesn't block merges.
- Own the `CODEOWNERS` file itself, or anyone can reroute review in the same PR.
- **Single-team repos need only `*`.** Omit narrower path rules (`/backend/`, `/frontend/`, `*.tf`, `/.github/CODEOWNERS`) when every path has the same owners: `*` already covers `.github/CODEOWNERS` and every directory, so duplicate rules only add maintenance overhead.
