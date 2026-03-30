# Testing Guide

This document provides comprehensive information about testing the Discord Music Bot.

## Table of Contents

- [Quick Start](#quick-start)
- [Test Structure](#test-structure)
- [Running Tests](#running-tests)
- [Writing Tests](#writing-tests)
- [Coverage Reports](#coverage-reports)
- [Continuous Integration](#continuous-integration)

## Quick Start

### Install Test Dependencies

```bash
# Install all development dependencies including pytest
uv sync --extra dev

# Or install individually
uv add --dev pytest pytest-asyncio pytest-cov pytest-mock
```

### Run All Tests

```bash
# Run all tests
uv run pytest

# Run with verbose output
uv run pytest -v

# Run with coverage
uv run pytest --cov=src --cov-report=html
```

## Test Structure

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

### Test Coverage by Module

| Module | Test File | Coverage Target | Test Count |
|--------|-----------|-----------------|------------|
| `bot.main` | `test_main.py` | 85%+ | 15+ tests |
| `bot.music_cog` | `test_music_cog.py` | 80%+ | 40+ tests |
| `bot.queue_manager` | `test_queue_manager.py` | 95%+ | 25+ tests |
| `bot.youtube_client` | `test_youtube_client.py` | 90%+ | 12+ tests |
| `bot.utils` | `test_utils.py` | 100% | 15+ tests |

**Overall Target: 85%+ code coverage**

## Running Tests

### Basic Commands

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

### Verbose Output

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

### Coverage Reports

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

Tests are organized with markers for selective execution:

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

### Parallel Execution

```bash
# Install pytest-xdist
uv add --dev pytest-xdist

# Run tests in parallel (auto-detect CPU count)
uv run pytest -n auto

# Run tests on 4 workers
uv run pytest -n 4
```

## Writing Tests

### Test Naming Conventions

Follow these naming conventions for consistency:

- **Test files**: `test_<module_name>.py`
- **Test classes**: `Test<FeatureName>`
- **Test functions**: `test_<function_name>_<scenario>`

Examples:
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

### Using Fixtures

Fixtures are defined in `conftest.py` and available to all tests:

```python
import pytest

def test_example(mock_ctx, mock_bot, sample_video_info):
    """Test using shared fixtures."""
    # mock_ctx, mock_bot, and sample_video_info are automatically injected
    assert mock_ctx.bot == mock_bot
    assert sample_video_info["title"] == "Test Song Title"
```

### Testing Async Functions

Use `@pytest.mark.asyncio` decorator for async tests:

```python
import pytest

@pytest.mark.asyncio
async def test_async_function() -> None:
    """Test an async function."""
    result = await some_async_function()
    assert result is not None
```

### Mocking Discord Components

```python
from unittest.mock import AsyncMock, MagicMock, patch

@pytest.mark.asyncio
async def test_play_command(mock_ctx, mock_voice_client):
    """Test play command with mocked Discord components."""
    mock_ctx.voice_client = mock_voice_client
    mock_voice_client.is_playing.return_value = False
    
    # Mock YouTube extraction
    with patch.object(youtube_client, 'extract_info') as mock_extract:
        mock_extract.return_value = {"title": "Test Song", ...}
        await music_cog.play(mock_ctx, query="test")
    
    # Verify interactions
    mock_ctx.send.assert_called_once()
```

### Testing Error Handling

```python
@pytest.mark.asyncio
async def test_error_handling():
    """Test that errors are handled gracefully."""
    with patch.object(client, 'extract_info', side_effect=Exception("Error")):
        result = await client.extract_info("query")
    
    assert result is None  # Should return None on error
```

### Parametrized Tests

Use `@pytest.mark.parametrize` for testing multiple inputs:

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

## Coverage Reports

### Viewing Coverage

After running tests with coverage:

```bash
# Generate HTML report
uv run pytest --cov=src --cov-report=html

# Open in browser (Windows)
start htmlcov/index.html

# Open in browser (Linux/Mac)
open htmlcov/index.html
```

### Coverage Configuration

Coverage settings are in `pyproject.toml`:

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

### Excluding Code from Coverage

```python
def debug_function():  # pragma: no cover
    """This function is excluded from coverage."""
    print("Debug info")
```

## Continuous Integration

### GitHub Actions Example

Create `.github/workflows/tests.yml`:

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
      run: uv sync --extra dev
    
    - name: Run tests with coverage
      run: uv run pytest --cov=src --cov-report=xml
    
    - name: Upload coverage to Codecov
      uses: codecov/codecov-action@v3
      with:
        file: ./coverage.xml
```

## Best Practices

### 1. Test Independence

Each test should be independent and not rely on other tests:

```python
# Good - uses fixture for clean state
def test_add_song(guild_queue):
    guild_queue.add(song)
    assert guild_queue.size == 1

# Bad - relies on previous test state
def test_add_song():
    global_queue.add(song)  # Depends on global state
```

### 2. Arrange-Act-Assert Pattern

Structure tests clearly:

```python
def test_example():
    # Arrange - Set up test data
    queue = GuildQueue(123)
    song = Song(...)
    
    # Act - Perform the action
    queue.add(song)
    
    # Assert - Verify the result
    assert queue.size == 1
```

### 3. Test One Thing

Each test should verify one specific behavior:

```python
# Good - tests one behavior
def test_pause_when_playing():
    voice_client.is_playing.return_value = True
    await music_cog.pause(ctx)
    voice_client.pause.assert_called_once()

# Bad - tests multiple behaviors
def test_pause_and_resume():
    await music_cog.pause(ctx)
    await music_cog.resume(ctx)
    # Testing too much in one test
```

### 4. Use Descriptive Names

Test names should describe what is being tested:

```python
# Good
def test_play_command_adds_song_to_queue_when_not_playing():
    ...

# Bad
def test_play():
    ...
```

### 5. Mock External Dependencies

Always mock external services:

```python
# Good - mocks yt-dlp
with patch.object(youtube_client._ydl, 'extract_info'):
    result = await youtube_client.extract_info("query")

# Bad - makes real network request
result = await youtube_client.extract_info("query")
```

## Troubleshooting

### Common Issues

**Issue: Tests hang on async functions**
```bash
# Solution: Ensure pytest-asyncio is installed and asyncio_mode is set
uv add --dev pytest-asyncio
# Check pytest.ini has: asyncio_mode = auto
```

**Issue: Import errors**
```bash
# Solution: Install the package in development mode
uv sync
```

**Issue: Coverage not working**
```bash
# Solution: Ensure pytest-cov is installed
uv add --dev pytest-cov

# Run with explicit source
uv run pytest --cov=src/bot
```

**Issue: Fixtures not found**
```bash
# Solution: Ensure conftest.py is in tests/ directory
# and tests/__init__.py exists
```

## Additional Resources

- [pytest Documentation](https://docs.pytest.org/)
- [pytest-asyncio Documentation](https://pytest-asyncio.readthedocs.io/)
- [pytest-cov Documentation](https://pytest-cov.readthedocs.io/)
- [discord.py Testing Guide](https://discordpy.readthedocs.io/en/stable/testing.html)

## Test Maintenance

### Running Tests Before Commit

```bash
# Run full test suite with coverage
uv run pytest --cov=src --cov-report=term-missing

# Run only fast tests
uv run pytest -m "not slow"

# Run with fail-fast (stop on first failure)
uv run pytest -x
```

### Updating Tests

When modifying code:

1. Run existing tests to ensure they still pass
2. Add new tests for new functionality
3. Update tests if behavior changes
4. Ensure coverage doesn't decrease

### Performance

```bash
# Show slowest tests
uv run pytest --durations=10

# Profile test execution
uv run pytest --profile
```

---

**Target Coverage: 85%+**

Current coverage can be checked by running:
```bash
uv run pytest --cov=src --cov-report=term-missing
```
