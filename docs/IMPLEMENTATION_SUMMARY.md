# Implementation summary

Overview of the Discord Music Bot architecture, modules, and technical decisions.

## Core modules

- `src/bot/main.py`: bot initialization (`MusicBot`, `create_bot`), `setup_hook` extension loading, `setup_logging`, Opus loader, custom help command, and event handlers (`on_ready`, `on_command_error`, `on_voice_state_update`).
- `src/bot/music_cog.py`: music playback cog with commands (`play`, `pause`, `resume`, `skip`, `stop`, `queue`, `nowplaying`, `loop`, `shuffle`, `clear`, `remove`, `speed`, `volume`, `disconnect`), voice channel checks, and FFmpeg source creation.
- `src/bot/queue_manager.py`: `Song`, `GuildQueue` (FIFO queue based on `deque` with loop, shuffle, and remove), and `QueueManager` (per-guild isolation).
- `src/bot/youtube_client.py`: async `yt-dlp` wrapper using `run_in_executor`, direct audio format selection, HTTP header quoting for FFmpeg, and stream availability waits.
- `src/bot/messages.py`: Spanish user-facing message templates.
- `src/bot/utils.py`: `format_duration` and `truncate_string`.

## Supporting files

- `README.md`, `docs/QUICKSTART.md`, `docs/TESTING.md`: setup, usage, and testing documentation.
- `.env.example`, `.gitignore`, `pyproject.toml`, `Makefile`, `make.ps1`: environment, packaging, and development tooling.

## Architecture decisions

- Cogs (`MusicCog`): keeps command handlers modular and easy to extend.
- Dedicated `QueueManager`: separates queue state from Discord command handling so queue logic is easy to test in isolation.
- `YouTubeClient` wrapper: isolates `yt-dlp` options, error translation, and executor calls in one place.
- `Song` class: gives queue items explicit attributes and type safety instead of raw dictionaries.
- Dual logging (`StreamHandler` + `FileHandler`): configured inside `setup_logging()` rather than at module import time so tests can disable file logging cleanly.

## Implemented features

- YouTube playback by direct URL or search query
- Independent queues per guild
- Playback and queue controls: `play`, `pause`, `resume`, `skip`, `stop`, `queue`, `nowplaying`, `loop`, `shuffle`, `clear`, `remove`, `speed`, `volume`, `disconnect`, `help`
- Auto-join on `!play` and auto-disconnect with queue cleanup when left alone in voice
- Spanish error handling for voice state, missing videos, unavailable audio, invalid arguments, and cooldowns

## Performance and security notes

- `yt-dlp` runs in a thread pool via `run_in_executor` so the event loop stays responsive.
- Queues use `collections.deque` for O(1) appends and pops.
- `.env` is ignored by git and the Discord token is never logged.
- User-facing errors hide internal tracebacks while full details go to `bot.log`.

## Known limitations

- Single videos only (no playlist expansion)
- YouTube only (no Spotify or SoundCloud)
- Prefix commands only (no slash commands)
- No web dashboard
