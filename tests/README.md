# Test Suite Documentation

## Overview

This directory contains the comprehensive test suite for the Discord Music Bot. The tests ensure code quality, catch bugs early, and provide confidence when making changes.

## Quick Reference

### Run Tests

```bash
# All tests
uv run pytest

# Specific file
uv run pytest tests/test_utils.py

# With coverage
uv run pytest --cov=src --cov-report=html

# Verbose
uv run pytest -v
```

### Test Files

| File | Purpose | Test Count |
|------|---------|------------|
| `conftest.py` | Shared fixtures and configuration | N/A |
| `test_main.py` | Bot initialization and event handlers | 15+ |
| `test_music_cog.py` | Music commands (play, pause, skip, etc.) | 40+ |
| `test_queue_manager.py` | Queue management and song handling | 25+ |
| `test_youtube_client.py` | YouTube/yt-dlp integration | 12+ |
| `test_utils.py` | Utility functions | 15+ |

**Total: 100+ tests**

## Test Categories

### Unit Tests (`@pytest.mark.unit`)

Test individual functions and methods in isolation with mocked dependencies.

**Examples:**
- `test_format_duration_zero_seconds` - Tests duration formatting
- `test_song_initialization` - Tests Song object creation
- `test_get_ffmpeg_options` - Tests FFmpeg options retrieval

### Integration Tests (`@pytest.mark.integration`)

Test interactions between multiple components.

**Examples:**
- `test_play_command_adds_to_queue_and_plays` - Tests play command flow
- `test_multiple_guilds_independent_queues` - Tests queue isolation

### Async Tests (`@pytest.mark.asyncio`)

Test asynchronous functions (automatically marked by pytest-asyncio).

**Examples:**
- `test_play_command_success` - Tests async play command
- `test_extract_info_with_url` - Tests async YouTube extraction

## Key Fixtures

Defined in `conftest.py`:

### Discord Mocks

- `mock_bot` - Mock Discord bot instance
- `mock_guild` - Mock Discord guild
- `mock_voice_channel` - Mock voice channel
- `mock_voice_client` - Mock voice client with playback methods
- `mock_author` - Mock message author/member
- `mock_ctx` - Mock command context (most commonly used)

### Test Data

- `sample_video_info` - Sample YouTube video metadata
- `sample_ydl_data` - Sample yt-dlp extraction data
- `sample_ydl_search_data` - Sample yt-dlp search results

## Usage Examples

### Basic Test

```python
def test_format_duration_zero_seconds() -> None:
    """Test formatting zero seconds."""
    assert format_duration(0) == "00:00"
```

### Async Test with Fixtures

```python
@pytest.mark.asyncio
async def test_play_command(mock_ctx, mock_voice_client):
    """Test play command with mocked context."""
    mock_ctx.voice_client = mock_voice_client
    
    music_cog = MusicCog(mock_ctx.bot)
    await music_cog.play(mock_ctx, query="test song")
    
    mock_ctx.send.assert_called()
```

### Test with Mocking

```python
@pytest.mark.asyncio
async def test_extract_info(youtube_client, sample_ydl_data):
    """Test YouTube info extraction."""
    with patch.object(youtube_client._ydl, 'extract_info', 
                      return_value=sample_ydl_data):
        result = await youtube_client.extract_info("test query")
    
    assert result["title"] == "Test Song Title"
```

## Coverage Goals

| Module | Target | Current |
|--------|--------|---------|
| `bot.utils` | 100% | - |
| `bot.queue_manager` | 95% | - |
| `bot.youtube_client` | 90% | - |
| `bot.main` | 85% | - |
| `bot.music_cog` | 80% | - |
| **Overall** | **85%** | - |

Run `uv run pytest --cov=src --cov-report=term-missing` to check current coverage.

## Common Patterns

### Testing Error Handling

```python
@pytest.mark.asyncio
async def test_handles_error():
    """Test error is handled gracefully."""
    with patch.object(obj, 'method', side_effect=Exception("Error")):
        result = await function_under_test()
    
    assert result is None  # Should handle error
```

### Testing Discord Commands

```python
@pytest.mark.asyncio
async def test_command_validation(mock_ctx):
    """Test command validates user state."""
    mock_ctx.author.voice = None  # User not in voice
    
    await music_cog.play(mock_ctx, query="test")
    
    # Should send error message
    mock_ctx.send.assert_called_once()
    assert "canal de voz" in mock_ctx.send.call_args[0][0].lower()
```

### Testing Queue Operations

```python
def test_queue_fifo_order(guild_queue):
    """Test queue maintains FIFO order."""
    songs = [create_song(f"Song {i}") for i in range(3)]
    
    for song in songs:
        guild_queue.add(song)
    
    assert guild_queue.next().title == "Song 0"
    assert guild_queue.next().title == "Song 1"
    assert guild_queue.next().title == "Song 2"
```

## Troubleshooting

### Tests Not Found

Ensure:
- Test files start with `test_`
- Test functions start with `test_`
- `tests/__init__.py` exists

### Async Tests Failing

Ensure:
- `pytest-asyncio` is installed: `uv add --dev pytest-asyncio`
- Tests use `@pytest.mark.asyncio` decorator
- `asyncio_mode = auto` in `pytest.ini`

### Import Errors

```bash
# Reinstall in development mode
uv sync
```

### Coverage Not Working

```bash
# Install pytest-cov
uv add --dev pytest-cov

# Run with explicit source path
uv run pytest --cov=src/bot
```

## Best Practices

1. **One assertion per test** (when possible)
2. **Use descriptive test names** that explain what is being tested
3. **Follow Arrange-Act-Assert** pattern
4. **Mock external dependencies** (Discord API, yt-dlp, network)
5. **Test edge cases** (empty queues, None values, errors)
6. **Keep tests independent** (no shared state between tests)
7. **Use fixtures** for common setup
8. **Test error handling** as thoroughly as happy paths

## Contributing

When adding new features:

1. Write tests first (TDD) or alongside implementation
2. Ensure all tests pass: `uv run pytest`
3. Check coverage: `uv run pytest --cov=src --cov-report=term-missing`
4. Aim for 85%+ coverage on new code
5. Update this README if adding new test patterns

## Resources

- [Full Testing Guide](../TESTING.md)
- [pytest Documentation](https://docs.pytest.org/)
- [pytest-asyncio](https://pytest-asyncio.readthedocs.io/)
- [discord.py Testing](https://discordpy.readthedocs.io/en/stable/testing.html)
