# Test suite summary

Summary of the automated test suite for the Discord Music Bot.

- Generated: January 2026
- Target coverage: 85%+
- Scope: 5 test modules plus shared fixtures in `tests/conftest.py`

## Test structure

```
tests/
├── __init__.py                 # Package marker
├── conftest.py                 # Shared fixtures
├── test_main.py                # Bot initialization, events, Opus loader
├── test_music_cog.py           # Music commands and playback flow
├── test_queue_manager.py       # Queue operations
├── test_youtube_client.py      # YouTube / yt-dlp integration
└── test_utils.py               # Utility functions
```

## Modules and targets

| Module | Test file | Target | Areas covered |
|--------|-----------|--------|---------------|
| `bot.main` | `test_main.py` | 85% | Bot creation, `setup_hook`, event handlers, logging, Opus loading |
| `bot.music_cog` | `test_music_cog.py` | 80% | Commands, voice checks, audio source building, playback callbacks |
| `bot.queue_manager` | `test_queue_manager.py` | 95% | Queue operations, FIFO ordering, loop, shuffle, remove |
| `bot.youtube_client` | `test_youtube_client.py` | 90% | `yt-dlp` extraction, format selection, stream wait, FFmpeg headers |
| `bot.utils` | `test_utils.py` | 100% | Duration formatting, string truncation |

## Test categories

- Unit tests: isolated checks for utilities, queue methods, format scoring, and FFmpeg option builders.
- Integration tests: multi-step flows such as queuing songs, guild isolation, and auto-disconnect cleanup.
- Async tests: Discord command callbacks, voice connections, and `yt-dlp` executor calls.

## Shared fixtures (`tests/conftest.py`)

| Fixture | Type | Purpose |
|---------|------|---------|
| `mock_bot` | `MagicMock` | Discord bot instance |
| `mock_guild` | `MagicMock` | Discord guild |
| `mock_voice_channel` | `MagicMock` | Voice channel |
| `mock_voice_client` | `MagicMock` | Voice client with playback methods |
| `mock_author` | `MagicMock` | Member with voice state |
| `mock_ctx` | `MagicMock` | Command context |
| `sample_video_info` | `dict` | Normalized YouTube metadata |
| `sample_ydl_data` | `dict` | Raw `yt-dlp` response |
| `sample_ydl_search_data` | `dict` | Raw `yt-dlp` search results |

## Scenarios covered

### Music commands
- `play`: user not in voice, video not found, audio unavailable, unexpected error, first song starts playback, subsequent songs queued, voice connection errors (including code 4017).
- `pause`, `resume`, `skip`, `stop`, `disconnect`: not connected, user not in voice or in another channel, invalid state (already paused, nothing playing, not paused), queue cleanup on stop/disconnect.
- `queue`, `nowplaying`: empty state, current song, upcoming list.
- `loop`, `shuffle`, `clear`, `remove`, `speed`, `volume`: valid changes, empty queue handling, out-of-range inputs, pending speed restart.

### Queue management
- `Song`: initialization and `repr`.
- `GuildQueue`: add, FIFO `next`, empty queue, `clear`, `get_upcoming`, loop toggle/repeat, `shuffle`, `remove`.
- `QueueManager`: create/get per guild, guild isolation, `remove_queue`.

### YouTube client
- Direct URLs and search queries, empty/missing results, format selection (Opus/WebM priority), HTTP headers propagation, `available_at` wait and cap, `DownloadError` handling, rejection of URLs outside YouTube, playlists limited to their first video, `YtDlpLogger` warning deduplication.

### Utilities and bot lifecycle
- `format_duration` (zero, negative, seconds, minutes, hours) and `truncate_string` (normal, exact length, unicode, `max_length <= 3`).
- `setup_logging`, `create_bot`, `MusicBot.setup_hook`, `load_extensions`, `load_opus`, `MyHelp`, `on_ready`, `on_command_error`, `on_voice_state_update`, and `main`.

## Running the suite

```bash
# Install dev dependencies
uv sync --group dev

# Run all tests
uv run pytest

# Run with HTML and terminal coverage
uv run pytest --cov=src --cov-report=html --cov-report=term-missing

# Using Makefile
make test
make test-cov
```

All test, coverage, ruff, and mypy settings live in `pyproject.toml`.
