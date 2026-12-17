"""Unit tests for scope.py — the branchy, load-bearing logic the skill depends on.

Covers the pure functions (glob matching, structure detection) and scope_pages
end-to-end with synthetic pages. The git/argparse/IO
shell in main() is left to the integration smoke run.
"""

from __future__ import annotations

from pathlib import Path

import build_manifest
import pytest
import scope


def test_expand_braces():
    assert scope.expand_braces("*.{ts,tsx}") == ["*.ts", "*.tsx"]
    assert scope.expand_braces("**/*.py") == ["**/*.py"]


def test_detect_matches_doublestar_matches_root_and_nested():
    files = ["main.py", "pkg/sub/mod.py", "README.md"]
    assert scope.detect_matches("**/*.py", files) is True
    assert scope.detect_matches("**/*.py", ["only.md"]) is False


def test_detect_matches_any_option_of_a_brace_group():
    assert scope.detect_matches("**/*.{ts,tsx}", ["app/x.tsx"]) is True
    assert scope.detect_matches("**/*.{ts,tsx}", ["app/x.js"]) is False


def test_detect_matches_a_literal_path():
    assert (
        scope.detect_matches(".github/dependabot.yml", [".github/dependabot.yml"])
        is True
    )
    assert scope.detect_matches(".github/dependabot.yml", ["other.yml"]) is False


def test_resolve_target_finds_files_dirs_and_globs(tmp_path: Path):
    (tmp_path / "pyproject.toml").write_text("x")
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github" / "workflows").mkdir()
    assert scope.resolve_target("pyproject.toml", tmp_path) == ["pyproject.toml"]
    assert scope.resolve_target(".github/workflows/", tmp_path) == [
        ".github/workflows/"
    ]
    assert scope.resolve_target("missing.toml", tmp_path) == []
    assert scope.resolve_target(".github/*", tmp_path) == [".github/workflows"]


def test_detect_matches_anchored_at_component_root():
    assert scope.detect_matches("app.json", ["frontend/app.json"], ["frontend"]) is True
    assert scope.detect_matches("app.json", ["vendor/app.json"], ["frontend"]) is False
    assert scope.detect_matches("app.json", ["frontend/app.json"]) is False


def test_resolve_target_returns_all_matches_root_first(tmp_path: Path):
    (tmp_path / "fastapi").mkdir()
    (tmp_path / "fastapi" / "pyproject.toml").write_text("x")
    assert scope.resolve_target("pyproject.toml", tmp_path, ["fastapi"]) == [
        "fastapi/pyproject.toml"
    ]
    (tmp_path / "pyproject.toml").write_text("x")
    assert scope.resolve_target("pyproject.toml", tmp_path, ["fastapi"]) == [
        "pyproject.toml",
        "fastapi/pyproject.toml",
    ]


def test_as_list_wraps_scalars_and_drops_empties():
    assert scope.as_list(["a", "b"]) == ["a", "b"]
    assert scope.as_list("solo") == ["solo"]
    assert scope.as_list(None) == []
    assert scope.as_list("") == []


def test_a_root_manifest_means_a_single_project():
    s = scope.detect_structure(["pyproject.toml", "scripts/x.py"])
    assert s["verdict"] == "single_project"
    assert s["ambiguous"] is False


def test_sibling_manifests_mean_a_multi_component_repo():
    s = scope.detect_structure(["api/pyproject.toml", "web/package.json"])
    assert s["verdict"] == "multi_component"
    assert s["ambiguous"] is False


def test_structure_nested_single_manifest_is_ambiguous():
    s = scope.detect_structure(["orchestrator/pyproject.toml"])
    assert s["verdict"] == "ambiguous"
    assert s["ambiguous"] is True


def test_structure_no_manifest_is_single():
    s = scope.detect_structure(["README.md", "docs/x.md"])
    assert s["verdict"] == "single_project"


def test_detect_structure_exposes_component_dirs():
    s = scope.detect_structure(
        ["fastapi/pyproject.toml", "frontend/package.json", "package.json"]
    )
    assert s["component_dirs"] == ["fastapi", "frontend"]
    assert scope.detect_structure(["pyproject.toml"])["component_dirs"] == []


def test_nested_target_warnings_flags_manifestless_nested_target():
    rows = [{"tool": "docker-bake", "targets_missing": ["docker-bake.hcl"]}]
    out = scope.nested_target_warnings(rows, ["vendor/x/docker-bake.hcl"])
    assert len(out) == 1
    assert "vendor/x/docker-bake.hcl" in out[0]


def test_nested_target_warnings_quiet_when_truly_absent():
    rows = [{"tool": "docker-bake", "targets_missing": ["docker-bake.hcl"]}]
    assert scope.nested_target_warnings(rows, ["README.md"]) == []
    globby = [{"tool": "terraform", "targets_missing": ["*.tf"]}]
    assert scope.nested_target_warnings(globby, ["infra/main.tf"]) == []


def test_nested_target_warnings_quiet_when_basename_already_resolved():
    rows = [
        {
            "tool": "codeowners",
            "targets_present": [".github/CODEOWNERS"],
            "targets_missing": ["docs/CODEOWNERS"],
        }
    ]
    assert scope.nested_target_warnings(rows, [".github/CODEOWNERS"]) == []


def _page(
    tool,
    scope_,
    *,
    tier="baseline",
    detect=None,
    detect_content=None,
    targets=None,
):
    return {
        "tool": tool,
        "_page": f"{scope_}/{tool}.md",
        "scope": scope_,
        "tier": tier,
        "detect": detect or [],
        "detect_content": detect_content or [],
        "targets": targets or [],
    }


def test_scope_pages_filters_by_detect(tmp_path: Path):
    pages = [
        _page("ruff", "python", detect=["**/*.py"], targets=["pyproject.toml"]),
        _page("biome", "node", detect=["package.json"]),
        _page("security", "universal"),
    ]
    (tmp_path / "pyproject.toml").write_text("x")
    tracked = ["scripts/x.py", "pyproject.toml"]
    out = scope.scope_pages(pages, tmp_path, tracked, {"verdict": "single_project"})
    tools = {r["tool"] for r in out["in_scope"]}
    assert tools == {"ruff", "security"}
    assert {
        "tool": "biome",
        "page": "node/biome.md",
        "reason": "no detect match",
    } in out["skipped"]
    ruff = next(r for r in out["in_scope"] if r["tool"] == "ruff")
    assert ruff["targets_present"] == ["pyproject.toml"]


def test_scope_pages_monorepo_resolves_nested_targets(tmp_path: Path):
    pages = [
        _page("ruff", "python", detect=["**/*.py"], targets=["pyproject.toml"]),
        _page(
            "expo",
            "node",
            detect=["app.json"],
            targets=["package.json", "app.json"],
        ),
    ]
    (tmp_path / "fastapi").mkdir()
    (tmp_path / "fastapi" / "pyproject.toml").write_text("x")
    (tmp_path / "frontend").mkdir()
    (tmp_path / "frontend" / "package.json").write_text("{}")
    (tmp_path / "frontend" / "app.json").write_text("{}")
    tracked = [
        "fastapi/app.py",
        "fastapi/pyproject.toml",
        "frontend/package.json",
        "frontend/app.json",
    ]
    structure = {
        "verdict": "multi_component",
        "component_dirs": ["fastapi", "frontend"],
    }
    out = scope.scope_pages(pages, tmp_path, tracked, structure)
    rows = {r["tool"]: r for r in out["in_scope"]}
    assert "expo" in rows
    assert rows["expo"]["matched_detect"] == "app.json"
    assert "frontend/app.json" in rows["expo"]["targets_present"]
    assert rows["ruff"]["targets_present"] == ["fastapi/pyproject.toml"]


def test_detect_content_matches_yaml_body(tmp_path: Path):
    (tmp_path / "deploy.yaml").write_text("apiVersion: apps/v1\nkind: Deployment\n")
    (tmp_path / "values.yaml").write_text("replicas: 3\nimage: foo\n")
    tracked = ["deploy.yaml", "values.yaml", "README.md"]
    assert (
        scope.detect_content_matches([r"^kind:\s"], tmp_path, tracked)
        == r"content:^kind:\s"
    )


def test_detect_content_no_match_when_no_manifest(tmp_path: Path):
    (tmp_path / "values.yaml").write_text("replicas: 3\n")
    tracked = ["values.yaml"]
    assert scope.detect_content_matches([r"^kind:\s"], tmp_path, tracked) is None
    assert scope.detect_content_matches([], tmp_path, tracked) is None


def test_scope_pages_content_detect_identifies_k8s_repo(tmp_path: Path):
    pages = [
        _page("kubeconform", "k8s", detect_content=[r"^kind:\s"]),
        _page("ruff", "python", detect=["**/*.py"]),
    ]
    (tmp_path / "svc.yaml").write_text("kind: Service\n")
    tracked = ["svc.yaml"]
    out = scope.scope_pages(pages, tmp_path, tracked, {"verdict": "single_project"})
    tools = {r["tool"] for r in out["in_scope"]}
    assert "kubeconform" in tools
    assert "ruff" not in tools
    kc = next(r for r in out["in_scope"] if r["tool"] == "kubeconform")
    assert kc["matched_detect"] == r"content:^kind:\s"


def test_scope_pages_drops_monorepo_when_single_project(tmp_path: Path):
    pages = [_page("layout", "monorepo")]
    out = scope.scope_pages(pages, tmp_path, [], {"verdict": "single_project"})
    assert out["in_scope"] == []
    assert out["skipped"][0]["tool"] == "layout"


def _scoped_row(tool, page=None):
    return {"tool": tool, "page": page or f"python/{tool}.md"}


def test_load_state_invalid_or_absent_is_none(tmp_path: Path):
    assert scope.load_state(tmp_path) is None
    (tmp_path / scope.STATE_FILE).write_text("{not json")
    assert scope.load_state(tmp_path) is None
    (tmp_path / scope.STATE_FILE).write_text('{"schema": 99, "tools": {}}')
    assert scope.load_state(tmp_path) is None


def test_load_state_valid_round_trips(tmp_path: Path):
    (tmp_path / scope.STATE_FILE).write_text(
        '{"schema": 1, "playbook_commit": "abc", "tools": {}}'
    )
    state = scope.load_state(tmp_path)
    assert state is not None
    assert state["playbook_commit"] == "abc"


def test_annotate_state_no_state_marks_all_new():
    rows = [_scoped_row("ruff"), _scoped_row("mypy")]
    summary = scope.annotate_state(rows, None, "HEAD")
    assert summary["present"] is False
    assert summary["new_tools"] == ["mypy", "ruff"]
    assert summary["all_settled"] is False
    assert rows[0]["state"] == {"decision": "new", "settled": False}


def test_annotate_state_same_commit_is_settled_without_git(monkeypatch):
    rows = [_scoped_row("ruff")]
    state = {
        "playbook_commit": "HEAD",
        "tools": {
            "ruff": {
                "decision": "declined",
                "playbook_commit": "HEAD",
                "reason": "flat",
            }
        },
    }

    def boom(commit, page):
        raise AssertionError("page_changed_since called for same-commit row")

    monkeypatch.setattr(scope, "page_changed_since", boom)
    summary = scope.annotate_state(rows, state, "HEAD")
    assert rows[0]["state"]["settled"] is True
    assert rows[0]["state"]["reason"] == "flat"
    assert summary["settled_tools"] == ["ruff"]
    assert summary["all_settled"] is True
    assert summary["playbook_unchanged"] is True


def test_annotate_state_changed_page_is_stale(monkeypatch):
    rows = [_scoped_row("lefthook", "universal/lefthook.md")]
    state = {
        "playbook_commit": "old",
        "tools": {"lefthook": {"decision": "synced", "playbook_commit": "old"}},
    }
    monkeypatch.setattr(scope, "page_changed_since", lambda c, p: True)
    summary = scope.annotate_state(rows, state, "new")
    assert rows[0]["state"]["settled"] is False
    assert rows[0]["state"]["page_changed_since_decision"] is True
    assert summary["stale_tools"] == ["lefthook"]


def test_annotate_state_missing_commit_assumes_changed(monkeypatch):
    rows = [_scoped_row("uv")]
    state = {"tools": {"uv": {"decision": "override"}}}

    def boom(commit, page):
        raise AssertionError("page_changed_since called without a recorded commit")

    monkeypatch.setattr(scope, "page_changed_since", boom)
    scope.annotate_state(rows, state, "HEAD")
    assert rows[0]["state"]["settled"] is False
    assert rows[0]["state"]["page_changed_since_decision"] is True


def test_annotate_state_unknown_decision_never_settles():
    rows = [_scoped_row("ruff")]
    state = {
        "playbook_commit": "c",
        "tools": {"ruff": {"decision": "wat", "playbook_commit": "c"}},
    }
    scope.annotate_state(rows, state, "c")
    assert rows[0]["state"]["settled"] is False


def test_annotate_state_flags_record_whose_page_is_gone():
    rows = [_scoped_row("ruff")]
    state = {
        "playbook_commit": "c",
        "tools": {
            "ruff": {"decision": "synced", "playbook_commit": "c"},
            "docs-gen": {"decision": "synced", "playbook_commit": "c"},
        },
    }
    summary = scope.annotate_state(rows, state, "c", known_tools={"ruff", "mypy"})
    assert summary["orphaned_tools"] == ["docs-gen"]
    assert summary["all_settled"] is True


def test_annotate_state_orphans_empty_without_known_tools():
    rows = [_scoped_row("ruff")]
    state = {"playbook_commit": "c", "tools": {"gone": {"decision": "synced"}}}
    summary = scope.annotate_state(rows, state, "c")
    assert summary["orphaned_tools"] == []


def test_detect_content_skips_template_yaml_files(tmp_path: Path):
    (tmp_path / "cloud-run-service.template.yaml").write_text("kind: Service\n")
    (tmp_path / "svc.tpl.yml").write_text("kind: Service\n")
    tracked = ["cloud-run-service.template.yaml", "svc.tpl.yml"]
    assert scope.detect_content_matches([r"^kind:\s"], tmp_path, tracked) is None


def test_scope_pages_ignores_standalone_scripts_py_without_pyproject(tmp_path: Path):
    pages = [
        _page("ruff", "python", detect=["**/*.py"], targets=["pyproject.toml"]),
    ]
    out_no_py = scope.scope_pages(
        pages,
        tmp_path,
        ["scripts/validate.py", "deploy.yaml"],
        {"verdict": "single_project"},
    )
    assert {r["tool"] for r in out_no_py["in_scope"]} == set()

    (tmp_path / "pyproject.toml").write_text("x")
    out_with_py = scope.scope_pages(
        pages,
        tmp_path,
        ["scripts/validate.py", "pyproject.toml"],
        {"verdict": "single_project"},
    )
    assert {r["tool"] for r in out_with_py["in_scope"]} == {"ruff"}


def test_scope_pages_monorepo_root_tools_only_resolve_at_repo_root(tmp_path: Path):
    pages = [
        _page("docker-bake", "monorepo", targets=["docker-bake.hcl"]),
        _page("ci-paths", "monorepo", targets=[".github/workflows/ci.yml"]),
    ]
    (tmp_path / "backend").mkdir()
    (tmp_path / "backend" / "docker-bake.hcl").write_text("")
    (tmp_path / "backend" / ".github" / "workflows").mkdir(parents=True)
    (tmp_path / "backend" / ".github" / "workflows" / "ci.yml").write_text("")
    tracked = [
        "backend/pyproject.toml",
        "backend/docker-bake.hcl",
        "backend/.github/workflows/ci.yml",
        "frontend/package.json",
    ]
    structure = {
        "verdict": "multi_component",
        "component_dirs": ["backend", "frontend"],
    }
    out = scope.scope_pages(pages, tmp_path, tracked, structure)
    rows = {r["tool"]: r for r in out["in_scope"]}
    assert rows["docker-bake"]["targets_present"] == []
    assert rows["docker-bake"]["targets_missing"] == ["docker-bake.hcl"]
    assert rows["ci-paths"]["targets_present"] == []
    assert rows["ci-paths"]["targets_missing"] == [".github/workflows/ci.yml"]


def test_page_changed_since_treats_option_like_commit_as_unknown(tmp_path: Path):
    assert scope.page_changed_since(f"--output={tmp_path}/x", "x.md") is True
    assert list(tmp_path.iterdir()) == []


def test_parse_frontmatter_scalars_and_lists():
    fm = build_manifest.parse_frontmatter(
        "---\ntool: ruff\ntier: \"baseline\"\nsummary: 'quoted'\n"
        'targets: ["a.toml", "b.toml"]\n---\nbody\n'
    )
    assert fm == {
        "tool": "ruff",
        "tier": "baseline",
        "summary": "quoted",
        "targets": ["a.toml", "b.toml"],
    }


def test_parse_frontmatter_malformed_list_names_key_and_value():
    with pytest.raises(ValueError, match=r"'targets'.*\[\"a\""):
        build_manifest.parse_frontmatter('---\ntargets: ["a"\n---\n')


def test_parse_frontmatter_without_block_returns_none():
    assert build_manifest.parse_frontmatter("# just a page\n") is None
    assert build_manifest.parse_frontmatter("---\ntool: x\nno closing\n") is None


def test_node_repo_with_python_helper_under_scripts_skips_python_tools(
    tmp_path: Path,
) -> None:
    (tmp_path / "package.json").write_text('{"name": "ui"}\n', encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.ts").write_text("export const x = 1;\n", encoding="utf-8")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "helper.py").write_text("", encoding="utf-8")

    pages = [
        _page(
            "ruff",
            "python",
            detect=["**/*.py"],
            targets=["pyproject.toml"],
        ),
        _page(
            "biome",
            "node",
            detect=["**/*.{ts,tsx,js,jsx,mjs,cjs,svelte,vue}"],
            targets=["biome.json"],
        ),
    ]

    plan = scope.scope_pages(
        pages,
        tmp_path,
        ["package.json", "src/app.ts", "scripts/helper.py"],
        {"verdict": "single_project"},
    )
    in_scope = {row["tool"] for row in plan["in_scope"]}
    skipped = {row["tool"] for row in plan["skipped"]}
    assert "biome" in in_scope
    assert "ruff" in skipped
