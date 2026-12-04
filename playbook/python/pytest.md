---
tool: pytest
scope: python
tier: baseline
summary: "pytest config; coverage and async settings only where a repo uses them"
targets: ["pyproject.toml"]
detect: ["**/*.py"]
---

# pytest

## What

[pytest](https://docs.pytest.org/) for tests; `pytest-cov` for coverage in repos that run it.

## Config

```toml
[dependency-groups]
dev = ["pytest"]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["."]
```

### Only when a command runs coverage

A Makefile target, CI step, hook, or pytest `addopts` passes `--cov`. Without one, the dependency and both tables are never read; leave them out.

```toml
[dependency-groups]
dev = ["pytest-cov"]

[tool.coverage.run]
source = ["app"]

[tool.coverage.report]
exclude_lines = [
    "pragma: no cover",
    "def __repr__",
    "raise AssertionError",
    "raise NotImplementedError",
    "if __name__ == .__main__.:",
    "if TYPE_CHECKING:",
]
```

### Only when tests are async (FastAPI / SQLAlchemy services)

```toml
[dependency-groups]
dev = ["pytest-asyncio", "httpx", "aiosqlite"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
asyncio_default_fixture_loop_scope = "function"
```

When the coverage block also applies, add to `[tool.coverage.run]`:

```toml
concurrency = ["greenlet", "thread"]
omit = [
    "app/__init__.py",
    "app/main.py",
    "app/settings.py",
    "app/db/database.py",
    "app/*/__init__.py",
]
```

### Omit list

Bootstrap files (`main.py`, `settings.py`, `database.py`) wire dependencies and have meaningful test value only via integration runs. Excluding them gives a meaningful unit-test coverage number.

### `concurrency = ["greenlet", "thread"]`

Required for async SQLAlchemy with greenlet executors. Without it, coverage doesn't see code that runs inside greenlet contexts.

## Commands

```bash
uv run pytest                                       # all tests
uv run pytest tests/test_items.py                   # one file
uv run pytest -k "test_name"                        # filter
uv run pytest --cov=app --cov-report=term-missing   # with coverage
uv run pytest --junitxml=junit.xml --cov --cov-report=term-missing --cov-report=xml:coverage.xml  # CI reports (JUnit + Cobertura)
```

## Gotchas

- `asyncio_mode = "auto"` (set above): `async def test_*` runs without `@pytest.mark.asyncio`. This is the baseline default for async-heavy services (FastAPI/SQLAlchemy); small libraries or repos mixing async runners (`anyio`/`trio`) may omit `asyncio_mode` (defaulting to `strict`) and mark async tests explicitly with `@pytest.mark.asyncio`. Setting `asyncio_default_fixture_loop_scope = "function"` silences `pytest-asyncio`'s unset-scope deprecation warning under either mode.
- Use `aiosqlite` as test DB to skip Postgres in unit tests. Integration tests can hit real Postgres.
