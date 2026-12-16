# Testing guide

How to run, write, and maintain tests for the Discord Music Bot.

## Quick start

### Install test dependencies

```bash
# Install all development dependencies including pytest
uv sync --group dev

# Or add packages individually
uv add --dev pytest pytest-asyncio pytest-cov pytest-mock
```

### Run all tests

```bash
# Run all tests
uv run pytest

# Run with verbose output
uv run pytest -v

# Run with coverage
uv run pytest --cov=src --cov-report=html
```

## Test structure

```
tests/
├── __init__.py              # Test package marker
├── conftest.py              # Shared fixtures and configuration
├── test_main.py             # Tests for bot initialization and events
├── test_music_cog.py        # Tests for music commands
├── test_queue_manager.py    # Tests for queue management
├── test_youtube_client.py   # Tests for YouTube integration
└── test_utils.py            # Tests for utility functions
```

### Coverage targets by module

| Module | Test file | Coverage target |
|--------|-----------|-----------------|
| `bot.main` | `test_main.py` | 85%+ |
| `bot.music_cog` | `test_music_cog.py` | 80%+ |
| `bot.queue_manager` | `test_queue_manager.py` | 95%+ |
| `bot.youtube_client` | `test_youtube_client.py` | 90%+ |
| `bot.utils` | `test_utils.py` | 100% |

Overall target: 85%+ code coverage (current suite exceeds 90%).

## Running tests

### Basic commands

```bash
# Run all tests
uv run pytest

# Run specific test file
uv run pytest tests/test_utils.py

# Run specific test class
uv run pytest tests/test_queue_manager.py::TestGuildQueue

# Run specific test function
uv run pytest tests/test_utils.py::TestFormatDuration::test_format_duration_zero_seconds

# Run tests matching a pattern
uv run pytest -k "test_play"
```

### Verbose output

```bash
# Verbose output with test names
uv run pytest -v

# Very verbose with full diff
uv run pytest -vv

# Show local variables in tracebacks
uv run pytest -l

# Show print statements
uv run pytest -s
```

### Coverage reports

```bash
# Run with coverage report in terminal
uv run pytest --cov=src

# Generate HTML coverage report
uv run pytest --cov=src --cov-report=html

# Open HTML report (Windows)
start htmlcov/index.html

# Generate XML report (for CI)
uv run pytest --cov=src --cov-report=xml

# Show missing lines
uv run pytest --cov=src --cov-report=term-missing
```

### Markers

```bash
# Run only unit tests
uv run pytest -m unit

# Run only integration tests
uv run pytest -m integration

# Run only async tests
uv run pytest -m asyncio

# Skip slow tests
uv run pytest -m "not slow"
```

### Parallel execution

```bash
# Install pytest-xdist
uv add --dev pytest-xdist

# Run tests in parallel (auto-detect CPU count)
uv run pytest -n auto

# Run tests on 4 workers
uv run pytest -n 4
```

## Writing tests

### Naming conventions

Use `test_<module_name>.py` for files, `Test<FeatureName>` for classes, and `test_<function_name>_<scenario>` for functions.

```python
# Good
def test_format_duration_zero_seconds() -> None:
    ...

def test_play_command_user_not_in_voice() -> None:
    ...

# Bad
def testDuration() -> None:
    ...

def test1() -> None:
    ...
```

### Using fixtures

Shared fixtures live in `tests/conftest.py`:

```python
def test_example(mock_ctx, mock_bot, sample_video_info):
    """Test using shared fixtures."""
    assert mock_ctx.bot == mock_bot
    assert sample_video_info["title"] == "Test Song Title"
```

### Testing async functions

```python
import pytest

@pytest.mark.asyncio
async def test_async_function() -> None:
    """Test an async function."""
    result = await some_async_function()
    assert result is not None
```

### Mocking Discord components

```python
from unittest.mock import patch

@pytest.mark.asyncio
async def test_play_command(mock_ctx, mock_voice_client):
    """Test play command with mocked Discord components."""
    mock_ctx.voice_client = mock_voice_client
    mock_voice_client.is_playing.return_value = False

    with patch.object(youtube_client, 'extract_info') as mock_extract:
        mock_extract.return_value = {"title": "Test Song", ...}
        await music_cog.play(mock_ctx, query="test")

    mock_ctx.send.assert_called_once()
```

### Parametrized tests

```python
import pytest

@pytest.mark.parametrize("seconds,expected", [
    (0, "00:00"),
    (30, "00:30"),
    (90, "01:30"),
    (3661, "01:01:01"),
])
def test_format_duration_parametrized(seconds: int, expected: str) -> None:
    """Test duration formatting with multiple inputs."""
    assert format_duration(seconds) == expected
```

## Coverage configuration

Coverage settings live in `pyproject.toml`:

```toml
[tool.coverage.run]
source = ["src"]
branch = true

[tool.coverage.report]
precision = 2
show_missing = true
exclude_lines = [
    "pragma: no cover",
    "if __name__ == .__main__.:",
]
```

To exclude debug-only helpers from coverage, mark them with `# pragma: no cover`.

## Continuous integration

Example `.github/workflows/tests.yml`:

```yaml
name: Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest

    steps:
    - uses: actions/checkout@v4

    - name: Install uv
      uses: astral-sh/setup-uv@v1

    - name: Set up Python
      uses: actions/setup-python@v5
      with:
        python-version: '3.11'

    - name: Install dependencies
      run: uv sync --group dev

    - name: Run tests with coverage
      run: uv run pytest --cov=src --cov-report=xml

    - name: Upload coverage to Codecov
      uses: codecov/codecov-action@v3
      with:
        file: ./coverage.xml
```

## Conventions

- Keep tests independent by using fixtures instead of shared mutable state.
- Follow Arrange-Act-Assert and verify one behavior per test.
- Mock external services (Discord, `yt-dlp`) so tests never depend on the network.

## Troubleshooting

Tests hang on async functions:
```bash
uv add --dev pytest-asyncio
# Verify asyncio_mode = "auto" in pyproject.toml
```

Import errors:
```bash
uv sync
```

Coverage not working:
```bash
uv add --dev pytest-cov
uv run pytest --cov=src/bot
```

Fixtures not found: check that `tests/conftest.py` and `tests/__init__.py` exist.

## References

- [pytest documentation](https://docs.pytest.org/)
- [pytest-asyncio documentation](https://pytest-asyncio.readthedocs.io/)
- [pytest-cov documentation](https://pytest-cov.readthedocs.io/)
- [discord.py testing guide](https://discordpy.readthedocs.io/en/stable/testing.html)

## Before committing

```bash
# Full suite with missing lines
uv run pytest --cov=src --cov-report=term-missing

# Stop on first failure
uv run pytest -x

# Show slowest tests
uv run pytest --durations=10
```
