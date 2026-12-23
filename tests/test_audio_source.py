"""Tests for stream selection and FFmpeg source construction."""

import time
from io import BytesIO
from unittest.mock import AsyncMock, MagicMock, patch

import discord
import pytest

from bot.audio_source import (
    PlaybackSource,
    _build_atempo_filter,
    create_audio_source,
    resolve_stream,
)
from bot.queue_manager import Song


async def test_resolve_stream_uses_refreshed_url_and_headers(sample_song: Song) -> None:
    headers = {"User-Agent": "TestAgent"}
    refresh = AsyncMock(
        return_value={
            "audio_url": "https://fresh.example/audio",
            "http_headers": headers,
        }
    )

    assert await resolve_stream(sample_song, refresh) == (
        "https://fresh.example/audio",
        headers,
    )
    refresh.assert_awaited_once_with(sample_song.url)


async def test_resolve_stream_reuses_recent_url(sample_song: Song) -> None:
    sample_song.extracted_at = time.monotonic()
    sample_song.http_headers = {"User-Agent": "FreshAgent"}
    refresh = AsyncMock()

    assert await resolve_stream(sample_song, refresh) == (
        sample_song.audio_url,
        sample_song.http_headers,
    )
    refresh.assert_not_awaited()


async def test_resolve_stream_refreshes_stale_url(sample_song: Song) -> None:
    sample_song.extracted_at = time.monotonic() - 600.0
    refresh = AsyncMock(return_value={"audio_url": "https://refreshed.example/audio"})

    assert await resolve_stream(sample_song, refresh) == (
        "https://refreshed.example/audio",
        {},
    )
    refresh.assert_awaited_once_with(sample_song.url)


async def test_resolve_stream_falls_back_to_cached_url(sample_song: Song) -> None:
    sample_song.http_headers = {"Referer": "https://youtube.com/"}
    refresh = AsyncMock(return_value=None)

    assert await resolve_stream(sample_song, refresh) == (
        sample_song.audio_url,
        sample_song.http_headers,
    )


async def test_resolve_stream_returns_none_without_urls(sample_song: Song) -> None:
    sample_song.audio_url = ""
    refresh = AsyncMock(return_value=None)

    assert await resolve_stream(sample_song, refresh) is None


@pytest.mark.parametrize(
    ("speed", "expected"),
    [(1.0, "atempo=1"), (2.0, "atempo=2"), (0.25, "atempo=0.5,atempo=0.5")],
)
def test_build_atempo_filter(speed: float, expected: str) -> None:
    assert _build_atempo_filter(speed) == expected


def test_create_audio_source_applies_headers_speed_and_volume() -> None:
    ffmpeg_source = MagicMock(spec=discord.AudioSource)
    ffmpeg_source.is_opus.return_value = False

    with patch(
        "bot.audio_source.discord.FFmpegPCMAudio", return_value=ffmpeg_source
    ) as ffmpeg:
        source = create_audio_source(
            "https://fresh.example/audio",
            {"User-Agent": "TestAgent"},
            speed=1.5,
            volume=0.8,
        )

    assert isinstance(source, discord.PCMVolumeTransformer)
    assert source.volume == 0.8
    assert ffmpeg.call_args.args[0] == "https://fresh.example/audio"
    assert "User-Agent: TestAgent" in ffmpeg.call_args.kwargs["before_options"]
    assert "-filter:a atempo=1.5" in ffmpeg.call_args.kwargs["options"]


async def test_resolve_stream_keeps_refreshed_url(sample_song: Song) -> None:
    """Seeking right after a refresh does not run yt-dlp again."""
    refresh = AsyncMock(return_value={"audio_url": "https://fresh.example/audio"})
    first = await resolve_stream(sample_song, refresh)
    assert await resolve_stream(sample_song, refresh) == first
    refresh.assert_awaited_once()


def test_source_starts_at_position() -> None:
    frame = b"\x01\x00" * 1920
    with patch(
        "bot.audio_source.discord.FFmpegPCMAudio",
        return_value=discord.PCMAudio(BytesIO(frame * 2)),
    ) as ffmpeg:
        source = create_audio_source(
            "https://audio", {}, speed=2.0, volume=1.0, start=90.0
        )

    assert "-ss 90.00" in ffmpeg.call_args.kwargs["before_options"]
    assert isinstance(source, PlaybackSource)
    assert source.position == 90.0
    for _ in range(3):  # The third read finds no audio
        source.read()
    # Two 20 ms frames at double speed
    assert source.position == pytest.approx(90.08)
