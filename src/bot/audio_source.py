"""Stream selection and FFmpeg sources for Discord voice playback."""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable, Mapping

import discord

from bot.queue_manager import Song
from bot.youtube_client import get_ffmpeg_options_with_headers

logger = logging.getLogger("discord_bot.music")

# Reuse a stream URL extracted by !play when it is newer than this threshold
# instead of running yt-dlp a second time immediately on an empty queue.
FRESH_STREAM_MAX_AGE_SECONDS = 300.0


class PlaybackSource(discord.PCMVolumeTransformer[discord.AudioSource]):
    """PCM source that signals when its first audio frame is read."""

    on_first_frame: Callable[[], None] | None = None

    def read(self) -> bytes:
        audio = super().read()
        if audio and self.on_first_frame is not None:
            on_first_frame = self.on_first_frame
            self.on_first_frame = None
            on_first_frame()
        return audio


async def resolve_stream(
    song: Song,
    refresh: Callable[[str], Awaitable[Mapping[str, object] | None]],
) -> tuple[str, dict[str, str]] | None:
    """Resolve the stream URL and headers for a queued song.

    Args:
        song: Queued song with optional cached stream details.
        refresh: Fetch a fresh stream using the song's page URL.

    Returns:
        The selected URL and headers, or None if no URL is available.
    """
    if (
        song.audio_url
        and song.extracted_at is not None
        and time.monotonic() - song.extracted_at < FRESH_STREAM_MAX_AGE_SECONDS
    ):
        logger.info("Using recently extracted stream URL without re-fetching")
        return song.audio_url, song.http_headers

    fresh_stream = await refresh(song.url)
    if fresh_stream and fresh_stream.get("audio_url"):
        headers = fresh_stream.get("http_headers", {})
        http_headers = (
            {str(key): str(value) for key, value in headers.items()}
            if isinstance(headers, dict)
            else {}
        )
        logger.info("Using fresh stream URL from yt-dlp")
        return str(fresh_stream["audio_url"]), http_headers

    if song.audio_url:
        logger.warning("Fresh stream URL unavailable, using cached URL")
        return song.audio_url, song.http_headers

    logger.error("No stream URL available for song: %s", song.title)
    return None


def _build_atempo_filter(speed: float) -> str:
    """Build a safe FFmpeg atempo filter chain for requested speed.

    FFmpeg's `atempo` accepts values in range [0.5, 2.0], so speeds outside
    that range must be chained (e.g. 0.25 -> atempo=0.5,atempo=0.5).

    Args:
        speed: Playback speed multiplier

    Returns:
        atempo filter expression
    """
    if speed <= 0:
        return "atempo=1.0"

    factors: list[float] = []
    remaining = speed

    while remaining < 0.5:
        factors.append(0.5)
        remaining *= 2.0

    while remaining > 2.0:
        factors.append(2.0)
        remaining /= 2.0

    factors.append(remaining)
    return ",".join(
        f"atempo={factor:.3f}".rstrip("0").rstrip(".") for factor in factors
    )


def create_audio_source(
    stream_url: str,
    http_headers: dict[str, str],
    *,
    speed: float,
    volume: float,
) -> PlaybackSource:
    """Create the FFmpeg source Discord will read from.

    Args:
        stream_url: Direct audio stream URL.
        http_headers: Headers needed to open the stream.
        speed: Playback speed multiplier.
        volume: Volume multiplier.

    Returns:
        PCM source with the requested speed and volume.
    """
    ffmpeg_options = get_ffmpeg_options_with_headers(http_headers)
    if speed != 1.0:
        atempo_filter = _build_atempo_filter(speed)
        ffmpeg_options["options"] = (
            f"{ffmpeg_options['options']} -filter:a {atempo_filter}"
        )

    ffmpeg_source = discord.FFmpegPCMAudio(
        stream_url,
        before_options=ffmpeg_options["before_options"],
        options=ffmpeg_options["options"],
    )
    return PlaybackSource(ffmpeg_source, volume=volume)
