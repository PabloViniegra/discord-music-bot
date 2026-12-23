# Test suite quick reference

Quick commands, fixtures, and patterns for the `tests/` directory.

## Running tests

```bash
# All tests
uv run pytest

# Specific file
uv run pytest tests/test_utils.py

# With HTML coverage report
uv run pytest --cov=src --cov-report=html

# Verbose output
uv run pytest -v
```

## Test files

| File | Purpose |
|------|---------|
| `conftest.py` | Shared fixtures and test logging setup |
| `test_main.py` | Bot initialization, `setup_hook`, Opus loading, and event handlers |
| `test_music_cog.py` | Music commands, voice checks, and playback flow |
| `test_queue_manager.py` | Queue management and `Song` behavior |
| `test_youtube_client.py` | `yt-dlp` integration, format selection, and FFmpeg options |
| `test_player_features.py` | Playlists, search, seek, autoplay, lyrics and queue commands |
| `test_views.py` | Now playing panel, search menu and embeds |
| `test_lyrics.py` | LRCLIB lyrics search and the HTTP helper |
| `test_utils.py` | Utility functions |

## Shared fixtures (`conftest.py`)

Discord mocks: `mock_bot`, `mock_guild`, `mock_voice_channel`, `mock_voice_client`, `mock_author`, `mock_ctx`.

Test data: `sample_video_info`, `sample_ydl_data`, `sample_ydl_search_data`.

## Common patterns

### Testing a Discord command

```python
@pytest.mark.asyncio
async def test_command_validation(mock_ctx):
    """Test command validates user state."""
    mock_ctx.author.voice = None

    await music_cog.play.callback(music_cog, mock_ctx, query="test")

    mock_ctx.send.assert_called_once()
    assert "canal de voz" in mock_ctx.send.call_args[0][0].lower()
```

### Mocking `yt-dlp`

```python
@pytest.mark.asyncio
async def test_extract_info(youtube_client, sample_ydl_data):
    """Test YouTube info extraction."""
    with patch.object(
        youtube_client._ydl, "extract_info", return_value=sample_ydl_data
    ):
        result = await youtube_client.extract_info("test query")

    assert result["title"] == "Test Song Title"
```

## Troubleshooting

- Tests not found: make sure files and functions start with `test_` and `tests/__init__.py` exists.
- Async tests failing: check that `pytest-asyncio` is installed (`uv sync --group dev`) and `asyncio_mode = "auto"` is set in `pyproject.toml`.
- Import errors: run `uv sync`.
- Coverage report: run `uv run pytest --cov=src --cov-report=term-missing`.

## References

- [Full testing guide](../docs/TESTING.md)
- [pytest documentation](https://docs.pytest.org/)
- [pytest-asyncio](https://pytest-asyncio.readthedocs.io/)
- [discord.py testing](https://discordpy.readthedocs.io/en/stable/testing.html)
