from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

PLAYBOOK = Path(__file__).resolve().parents[1] / "playbook"


@pytest.mark.parametrize(
    ("page", "name"),
    [
        ("node/browser-verify.md", "check-feature-map"),
        ("node/unused-exports.md", "check-unused-exports"),
    ],
)
def test_page_checker_passes_the_page_tests(
    tmp_path: Path, page: str, name: str
) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    text = (PLAYBOOK / page).read_text(encoding="utf-8")
    checker, tests = re.findall(r"```js\n(.*?)\n```", text, re.S)[:2]
    script = tmp_path / f"{name}.mjs"
    script.write_text(checker + "\n", encoding="utf-8")
    spec = tmp_path / f"{name}.test.mjs"
    spec.write_text(tests + "\n", encoding="utf-8")
    result = subprocess.run(
        [node, "--test", spec.name],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
