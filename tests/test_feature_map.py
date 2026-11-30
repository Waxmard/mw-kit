from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

PAGE = Path(__file__).resolve().parents[1] / "playbook/node/browser-verify.md"


def test_page_checker_passes_the_page_tests(tmp_path: Path) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    text = PAGE.read_text(encoding="utf-8")
    checker, tests = re.findall(r"```js\n(.*?)\n```", text, re.S)[:2]
    script = tmp_path / "check-feature-map.mjs"
    script.write_text(checker + "\n", encoding="utf-8")
    spec = tmp_path / "check-feature-map.test.mjs"
    spec.write_text(tests + "\n", encoding="utf-8")
    result = subprocess.run(
        [node, "--test", spec.name],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
