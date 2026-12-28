---
tool: pytest
scope: python
tier: baseline
summary: "pytest config; async settings only where a repo uses them"
targets: ["pyproject.toml"]
detect: ["**/*.py"]
---

# pytest

## What

[pytest](https://docs.pytest.org/) for tests.

## Config

```toml
[dependency-groups]
dev = ["pytest"]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["."]
```

### Only when tests are async (FastAPI / SQLAlchemy services)

```toml
[dependency-groups]
dev = ["pytest-asyncio", "httpx", "aiosqlite"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
asyncio_default_fixture_loop_scope = "function"
```

## Commands

```bash
uv run pytest                                       # all tests
uv run pytest tests/test_items.py                   # one file
uv run pytest -k "test_name"                        # filter
uv run pytest --junitxml=junit.xml                  # CI report (JUnit)
```

## Gotchas

- `asyncio_mode = "auto"` (set above): `async def test_*` runs without `@pytest.mark.asyncio`. This is the baseline default for async-heavy services (FastAPI/SQLAlchemy); small libraries or repos mixing async runners (`anyio`/`trio`) may omit `asyncio_mode` (defaulting to `strict`) and mark async tests explicitly with `@pytest.mark.asyncio`. Setting `asyncio_default_fixture_loop_scope = "function"` silences `pytest-asyncio`'s unset-scope deprecation warning under either mode.
- Use `aiosqlite` as test DB to skip Postgres in unit tests. Integration tests can hit real Postgres.
