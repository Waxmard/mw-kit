#!/usr/bin/env python3
"""Pre-flight and scope resolution for the tooling-sync skill.

Given a repo path, prints one JSON scope plan: project structure, which
playbook pages apply (by `detect` glob or `detect_content` regex), which
`targets` exist, each page's `adopt_when` condition, and each page's recalled
`.git/tooling-sync.json` decision with whether the page changed since.

It never reads config contents or judges drift; that reasoning stays in the
skill. Anything ambiguous lands in `needs_ask` instead of being guessed.
Pages are read from their frontmatter, not MANIFEST.md, so a stale manifest
can't skew scope.

Stdlib only. Run: python3 scripts/scope.py [--no-state] [REPO_PATH]
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from fnmatch import fnmatch
from pathlib import Path
from typing import Any

from build_manifest import PLAYBOOK, ROOT, as_list, load_pages

PROJECT_MANIFESTS = ["pyproject.toml", "package.json", "go.mod"]
TEMPLATE_YAML_SUFFIXES = (
    ".template.yaml",
    ".template.yml",
    ".tpl.yaml",
    ".tpl.yml",
)

STATE_FILE = "tooling-sync.json"
LEGACY_STATE_FILE = ".tooling-sync.json"
STATE_SCHEMA = 1
SETTLED_DECISIONS = {"synced", "declined", "override"}


def expand_braces(pattern: str) -> list[str]:
    """Only one `{a,b,c}` group is supported; that is all the detect schema uses."""
    start = pattern.find("{")
    end = pattern.find("}", start)
    if start == -1 or end == -1:
        return [pattern]
    pre, body, post = pattern[:start], pattern[start + 1 : end], pattern[end + 1 :]
    return [f"{pre}{opt}{post}" for opt in body.split(",")]


def detect_matches(
    pattern: str, files: list[str], roots: list[str] | None = None
) -> bool:
    """`**/*.py` means "any .py anywhere" — match it against the full path, the
    `**/`-stripped suffix, and the basename so root-level files count too.

    A bare marker glob (`app.json`, `playwright.config.*`) is authored relative
    to a *project* root, so it must also be tested against each component dir.
    """
    anchored = [r for r in (roots or ()) if r]
    for pat in expand_braces(pattern):
        suffix = pat[3:] if pat.startswith("**/") else None
        for f in files:
            base = f.rsplit("/", 1)[-1]
            if (
                fnmatch(f, pat)
                or (suffix and (fnmatch(f, suffix) or fnmatch(base, suffix)))
                or any(fnmatch(f, f"{r}/{pat}") for r in anchored)
            ):
                return True
    return False


def detect_content_matches(
    patterns: list[str], repo: Path, tracked: list[str]
) -> str | None:
    """Return `content:<pat>` for the first regex that matches a YAML file's body.

    Some repo classes have no path marker — a plain-YAML Kubernetes/GitOps repo
    looks like any other directory of `.yaml` until you read a file and see
    `kind:`. Detecting those by extension (`**/*.yaml`) would falsely match every
    repo that merely has a CI file, so the k8s scope keys on file *contents*
    instead. Scoped to YAML files to bound the read cost.
    """
    if not patterns:
        return None
    compiled = [(pat, re.compile(pat, re.MULTILINE)) for pat in patterns]
    for f in tracked:
        if not f.endswith((".yaml", ".yml")) or f.endswith(TEMPLATE_YAML_SUFFIXES):
            continue
        try:
            text = (repo / f).read_text(errors="ignore")
        except OSError:
            continue
        for pat, rx in compiled:
            if rx.search(text):
                return f"content:{pat}"
    return None


def resolve_target(
    target: str, repo: Path, roots: list[str] | None = None
) -> list[str]:
    """Resolve a page `target` to the repo-relative path(s) where it exists.

    A monorepo keeps its project markers at each component root, so a repo-root-only
    check reports every nested target (`fastapi/pyproject.toml`, `frontend/biome.json`)
    as missing. Returns paths root-first, de-duplicated.
    """
    out: list[str] = []
    for root in [""] + [r for r in (roots or ()) if r]:
        for pat in expand_braces(f"{root}/{target}" if root else target):
            if any(c in pat for c in "*?["):
                hits = [p.relative_to(repo).as_posix() for p in sorted(repo.glob(pat))]
            else:
                hits = [pat] if (repo / pat).exists() else []
            for h in hits:
                if h not in out:
                    out.append(h)
    return out


def git(repo: Path, *args: str) -> str | None:
    try:
        out = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            check=True,
        )
        return out.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def detect_structure(tracked: list[str]) -> dict[str, Any]:
    manifests = [f for f in tracked if f.rsplit("/", 1)[-1] in PROJECT_MANIFESTS]
    dirs = {f.rsplit("/", 1)[0] if "/" in f else "" for f in manifests}

    if len(dirs) >= 2:
        verdict, ambiguous = "multi_component", False
    elif len(manifests) == 1 and "/" in manifests[0]:
        verdict, ambiguous = "ambiguous", True
    else:
        verdict, ambiguous = "single_project", False
    return {
        "verdict": verdict,
        "ambiguous": ambiguous,
        "manifests": sorted(manifests),
        "component_dirs": sorted(d for d in dirs if d),
    }


def state_path(repo: Path) -> Path:
    if (repo / ".git").exists():
        common = git(repo, "rev-parse", "--git-common-dir")
        if common:
            return (repo / common).resolve() / STATE_FILE
    return repo / ".git" / STATE_FILE


def display_state_path(repo: Path, path: Path) -> str:
    try:
        return str(path.resolve().relative_to(repo.resolve()))
    except ValueError:
        return str(path.resolve())


def _read_state_file(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("schema") != STATE_SCHEMA:
        return None
    return data


def load_state(repo: Path) -> dict[str, Any] | None:
    """A corrupt or wrong-schema file is treated as no state (full re-compare) rather
    than an error — the skill rewrites it cleanly on the next apply.
    """
    primary = state_path(repo)
    if primary.is_file():
        return _read_state_file(primary)
    return _read_state_file(repo / LEGACY_STATE_FILE)


def playbook_head() -> str | None:
    return git(ROOT, "rev-parse", "HEAD")


def page_changed_since(commit: str, page: str) -> bool | None:
    """None means the commit is not in this checkout (not fetched, force-push, gc)."""
    out = git(
        ROOT,
        "log",
        "--oneline",
        "--end-of-options",
        f"{commit}..HEAD",
        "--",
        f"playbook/{page}",
    )
    return None if out is None else bool(out)


def annotate_state(
    in_scope: list[dict[str, Any]],
    state: dict[str, Any] | None,
    pb_head: str | None,
    known_tools: set[str] | None = None,
    state_file: str = f".git/{STATE_FILE}",
) -> dict[str, Any]:
    """Attach a `state` block to each in-scope row and return a run-level summary.

    Per row: decision recalled from the state file, whether the governing page
    changed since that decision, and whether the row is `settled` (decision still
    holds → the skill may skip the compare).

    `known_tools` is every tool the playbook still has a page for; recorded tools
    outside it are reported as `orphaned_tools` (the page was deleted or renamed,
    so the resolver produces no row for them and the decision would rot unseen).
    """
    tools = (state or {}).get("tools", {})
    settled: list[str] = []
    stale: list[str] = []
    fresh: list[str] = []
    unknown: set[str] = set()
    for row in in_scope:
        rec = tools.get(row["tool"]) if isinstance(tools, dict) else None
        if not isinstance(rec, dict):
            row["state"] = {"decision": "new", "settled": False}
            fresh.append(row["tool"])
            continue
        decision = rec.get("decision", "unknown")
        at = rec.get("playbook_commit")
        result: bool | None = False
        if at and pb_head and at == pb_head:
            changed = False
        elif at:
            result = page_changed_since(at, row["page"])
            changed = result is not False
            if result is None:
                unknown.add(at)
        else:
            changed = True
        is_settled = (not changed) and decision in SETTLED_DECISIONS
        st: dict[str, Any] = {
            "decision": decision,
            "decided_at_commit": at,
            "page_changed_since_decision": changed,
            "settled": is_settled,
        }
        if rec.get("reason"):
            st["reason"] = rec["reason"]
        if result is None:
            st["commit_unknown"] = True
        row["state"] = st
        (settled if is_settled else stale).append(row["tool"])

    orphaned = (
        sorted(t for t in tools if t not in known_tools)
        if known_tools is not None and isinstance(tools, dict)
        else []
    )

    return {
        "present": state is not None,
        "file": state_file,
        "playbook_commit_now": pb_head,
        "playbook_commit_at_last_sync": (state or {}).get("playbook_commit"),
        "last_sync": (state or {}).get("last_sync"),
        "playbook_unchanged": bool(
            state and pb_head and (state or {}).get("playbook_commit") == pb_head
        ),
        "settled_tools": sorted(settled),
        "stale_tools": sorted(stale),
        "new_tools": sorted(fresh),
        "orphaned_tools": orphaned,
        "unknown_commits": sorted(unknown),
        "all_settled": bool(in_scope) and not stale and not fresh,
    }


def scope_pages(
    pages: list[dict[str, Any]],
    repo: Path,
    tracked: list[str],
    structure: dict[str, Any],
) -> dict[str, Any]:
    in_scope: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    roots: list[str] = structure.get("component_dirs") or []
    has_pyproject = any(
        f == "pyproject.toml" or f.endswith("/pyproject.toml") for f in tracked
    )
    py_tracked = (
        tracked
        if has_pyproject
        else [
            f for f in tracked if not f.startswith("scripts/") and "/scripts/" not in f
        ]
    )
    for p in pages:
        tool = p.get("tool", "")
        page = p["_page"]
        scope = p.get("scope", "")
        detect = as_list(p.get("detect"))
        detect_content = as_list(p.get("detect_content"))
        targets = as_list(p.get("targets"))

        if scope == "monorepo" and structure["verdict"] == "single_project":
            skipped.append(
                {
                    "tool": tool,
                    "page": page,
                    "reason": "single-project (monorepo scope)",
                }
            )
            continue

        matched = None
        if detect or detect_content:
            files_for_detect = py_tracked if scope == "python" else tracked
            matched = next(
                (d for d in detect if detect_matches(d, files_for_detect, roots)),
                None,
            )
            if matched is None:
                matched = detect_content_matches(detect_content, repo, tracked)
            if matched is None:
                tier = p.get("tier", "")
                self_detecting = bool(detect) and set(detect) <= set(targets)
                if not (scope == "universal" and tier == "baseline" and self_detecting):
                    skipped.append(
                        {"tool": tool, "page": page, "reason": "no detect match"}
                    )
                    continue

        present: list[str] = []
        missing: list[str] = []
        target_roots = [] if scope == "monorepo" else roots
        for t in targets:
            hits = resolve_target(t, repo, target_roots)
            if hits:
                present.extend(h for h in hits if h not in present)
            else:
                missing.append(t)
        row: dict[str, Any] = {
            "tool": tool,
            "page": page,
            "scope": scope,
            "tier": p.get("tier", ""),
            "targets": targets,
            "targets_present": present,
            "targets_missing": missing,
            "matched_detect": matched,
            "adopt_when": p.get("adopt_when") or None,
        }
        in_scope.append(row)
    return {"in_scope": in_scope, "skipped": skipped}


def nested_target_warnings(
    in_scope: list[dict[str, Any]], tracked: list[str]
) -> list[str]:
    """Flag targets that resolved nowhere but do exist elsewhere in the tree.

    Every component root is known only via its manifest, so a nested project without
    one is still invisible — say so instead of reporting the target as absent. A
    target whose basename the page already resolved elsewhere (`CODEOWNERS` at
    `docs/` vs `.github/`) is a location convention, not a hidden component.
    """
    by_base: dict[str, list[str]] = {}
    for f in tracked:
        by_base.setdefault(f.rsplit("/", 1)[-1], []).append(f)
    out: list[str] = []
    for row in in_scope:
        resolved = {p.rsplit("/", 1)[-1] for p in row.get("targets_present") or ()}
        for t in row["targets_missing"]:
            base = t.rsplit("/", 1)[-1]
            if any(c in base for c in "*?[") or base in resolved:
                continue
            hits = by_base.get(base)
            if hits:
                out.append(
                    f"{row['tool']}: target '{t}' is absent at the repo root and every "
                    f"component root, but present at {hits[0]} — component dir without "
                    "a manifest?"
                )
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="tooling-sync scope resolver")
    ap.add_argument(
        "repo", nargs="?", default=".", help="consumer repo path (default: CWD)"
    )
    ap.add_argument(
        "--structure",
        choices=["single_project", "multi_component"],
        help="override structure detection (use after resolving a needs_ask)",
    )
    ap.add_argument(
        "--no-state",
        action="store_true",
        help=(
            "ignore local tooling-sync state (.git/tooling-sync.json) "
            "and re-compare every in-scope tool"
        ),
    )
    a = ap.parse_args()
    repo = Path(a.repo).resolve()

    toplevel = git(repo, "rev-parse", "--show-toplevel")
    if not toplevel:
        print(
            json.dumps(
                {"preflight": {"ok": False, "error": "not a git repo"}}, indent=2
            )
        )
        return 1
    repo = Path(toplevel)
    if not (PLAYBOOK / "MANIFEST.md").is_file():
        print(
            json.dumps(
                {"preflight": {"ok": False, "error": "playbook MANIFEST.md not found"}},
                indent=2,
            )
        )
        return 1

    tracked = (git(repo, "ls-files") or "").splitlines()

    structure = detect_structure(tracked)
    if a.structure:
        structure["verdict"] = a.structure
        structure["ambiguous"] = False
        structure["source"] = "override"

    pages = load_pages()
    scoped = scope_pages(pages, repo, tracked, structure)
    in_scope: list[dict[str, Any]] = scoped["in_scope"]
    skipped: list[dict[str, Any]] = list(scoped["skipped"])

    warnings: list[str] = []
    if structure["verdict"] == "multi_component" and "releases-github" in {
        r["tool"] for r in in_scope
    }:
        warnings.append(
            "releases-github: multi-component repo — configure release-please "
            "for monorepo (no dedicated page)"
        )
    target_state = state_path(repo)
    state_file_display = display_state_path(repo, target_state)
    state = None if a.no_state else load_state(repo)
    state_summary = annotate_state(
        in_scope,
        state,
        playbook_head(),
        known_tools={p["tool"] for p in pages},
        state_file=state_file_display,
    )
    warnings.extend(
        f"state: '{tool}' has a recorded decision but no playbook page "
        f"(page deleted or renamed) — drop it from {state_file_display}"
        for tool in state_summary["orphaned_tools"]
    )
    if (repo / LEGACY_STATE_FILE).is_file():
        if LEGACY_STATE_FILE in tracked:
            warnings.append(
                "state: legacy '.tooling-sync.json' is tracked at repo root — "
                "remove it ('git rm .tooling-sync.json'); sync state now lives "
                f"locally at '{state_file_display}'"
            )
        else:
            warnings.append(
                "state: legacy '.tooling-sync.json' found at repo root — "
                f"remove it after sync writes '{state_file_display}'"
            )
    if state_summary["unknown_commits"]:
        commits = ", ".join(c[:7] for c in state_summary["unknown_commits"])
        tools = ", ".join(
            r["tool"] for r in in_scope if r["state"].get("commit_unknown")
        )
        branch = git(ROOT, "rev-parse", "--abbrev-ref", "HEAD") or "unknown branch"
        warnings.append(
            f"state: recorded playbook commit(s) {commits} not found in {ROOT} "
            f"(on {branch}) — treating {tools} as changed; fetch or switch that "
            "checkout to the branch that has them (or history was rewritten)"
        )

    warnings.extend(nested_target_warnings(in_scope, tracked))

    needs_ask: list[dict[str, str]] = []
    if structure["ambiguous"]:
        nested = ", ".join(structure["manifests"])
        needs_ask.append(
            {
                "key": "structure",
                "question": (
                    f"Found one nested manifest ({nested}) — is this a single "
                    "project, or is it becoming a multi-component monorepo?"
                ),
            }
        )

    plan = {
        "preflight": {
            "ok": True,
            "repo": str(repo),
        },
        "structure": structure,
        "state": state_summary,
        "in_scope": in_scope,
        "skipped": sorted(skipped, key=lambda r: r["tool"]),
        "needs_ask": needs_ask,
        "warnings": warnings,
    }
    print(json.dumps(plan, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
