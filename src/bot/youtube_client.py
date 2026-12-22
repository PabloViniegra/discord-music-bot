"""YouTube client wrapper for yt-dlp integration."""

from __future__ import annotations

import asyncio
import base64
import binascii
import functools
import logging
import os
import shlex
import tempfile
import time
from typing import Any, NamedTuple, cast

import yt_dlp
from yt_dlp.utils import DownloadError

logger = logging.getLogger("discord_bot.youtube")

AUDIO_FORMATS = "bestaudio[ext=webm][acodec=opus]/bestaudio[acodec=opus]/bestaudio[ext=m4a]/bestaudio/best"

# Longest wait for YouTube to allow streaming a format (see available_at below)
MAX_STREAM_WAIT_SECONDS = 30.0

# yt-dlp options for extracting info. The player client is left to yt-dlp's
# defaults on purpose: forcing one (it used to be "android") breaks playback as
# soon as YouTube stops giving that client plain audio URLs.
YDL_OPTIONS: dict[str, Any] = {
    "format": AUDIO_FORMATS,
    "noplaylist": True,
    "playlist_items": "1",  # A playlist URL would otherwise extract every video
    # Without the generic extractor, users cannot make the bot fetch arbitrary URLs
    "allowed_extractors": ["youtube.*"],
    "quiet": True,
    "extract_flat": False,
    "source_address": "0.0.0.0",  # Bind to IPv4 to avoid IPv6 issues
    "color": "never",  # No ANSI colour codes in logs or exception messages
}

# FFmpeg options for audio streaming
FFMPEG_OPTIONS = {
    "before_options": "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5",
    "options": "-vn",
}


class YouTubeError(Exception):
    """Base error for YouTube lookups."""


class SongNotFoundError(YouTubeError):
    """Nothing matches the query: no search results or an unsupported URL."""


class AudioUnavailableError(YouTubeError):
    """yt-dlp could not get a playable audio stream for the query."""


class _AudioStream(NamedTuple):
    """Audio stream chosen for playback."""

    url: str
    http_headers: dict[str, str]
    available_at: float | None


class YtDlpLogger:
    """Send yt-dlp output to the bot log instead of stdout/stderr.

    Progress messages go to DEBUG. Each distinct warning is logged at WARNING
    level the first time and at DEBUG afterwards, since some of them (such as
    the missing JavaScript runtime notice) repeat on every extraction.
    """

    MAX_REMEMBERED_WARNINGS = 256

    def __init__(self) -> None:
        """Initialize the logger with no warnings seen yet."""
        self._seen_warnings: set[str] = set()

    def debug(self, msg: str) -> None:
        """Log a yt-dlp progress or debug message.

        Args:
            msg: Message from yt-dlp
        """
        logger.debug("yt-dlp: %s", msg)

    def info(self, msg: str) -> None:
        """Log a yt-dlp informational message.

        Args:
            msg: Message from yt-dlp
        """
        logger.debug("yt-dlp: %s", msg)

    def warning(self, msg: str) -> None:
        """Log a yt-dlp warning, at WARNING level only the first time.

        Args:
            msg: Warning from yt-dlp
        """
        if msg in self._seen_warnings:
            logger.debug("yt-dlp: %s", msg)
            return
        if len(self._seen_warnings) >= self.MAX_REMEMBERED_WARNINGS:
            self._seen_warnings.clear()
        self._seen_warnings.add(msg)
        logger.warning("yt-dlp: %s", msg)

    def error(self, msg: str) -> None:
        """Log a yt-dlp error.

        Args:
            msg: Error from yt-dlp
        """
        logger.error("yt-dlp: %s", msg)


def get_ffmpeg_options_with_headers(
    http_headers: dict[str, str] | None = None,
) -> dict[str, str]:
    """Get FFmpeg options with HTTP headers for YouTube streaming.

    discord.py splits ``before_options`` with :func:`shlex.split`, so the header
    block is shell-quoted: it reaches FFmpeg as a single ``-headers`` argument
    with the real CRLF line endings FFmpeg expects.

    Args:
        http_headers: Optional HTTP headers from yt-dlp

    Returns:
        Dictionary with before_options and options for FFmpeg
    """
    before_opts = FFMPEG_OPTIONS["before_options"]

    if http_headers:
        headers = "".join(f"{key}: {value}\r\n" for key, value in http_headers.items())
        before_opts += f" -headers {shlex.quote(headers)}"

    return {
        "before_options": before_opts,
        "options": FFMPEG_OPTIONS["options"],
    }


def _resolve_cookiefile() -> str | None:
    """Resolve an optional yt-dlp cookiefile path from environment variables.

    Supports ``YOUTUBE_COOKIES_FILE`` (path on disk) or ``YOUTUBE_COOKIES``
    (base64-encoded or raw Netscape ``cookies.txt`` content, written to a
    private ``0600`` temp file).

    Returns:
        Path to a Netscape cookies file, or None when no cookies are configured
    """
    cookies_file = os.getenv("YOUTUBE_COOKIES_FILE", "").strip()
    if cookies_file:
        return cookies_file

    raw_env = os.getenv("YOUTUBE_COOKIES", "")
    if not raw_env.strip():
        return None

    stripped = raw_env.strip()
    if "\n" in raw_env or stripped.startswith(("# Netscape", "# HTTP Cookie")):
        content = raw_env
    else:
        try:
            content = base64.b64decode(stripped, validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError):
            logger.warning(
                "YOUTUBE_COOKIES is not valid base64 or Netscape cookie text; ignoring"
            )
            return None

    fd, path = tempfile.mkstemp(prefix="yt_cookies_", suffix=".txt")
    os.chmod(path, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(content)
    return path


class YouTubeClient:
    """Client for interacting with YouTube via yt-dlp."""

    def __init__(self) -> None:
        """Initialize the YouTube client."""
        params: dict[str, Any] = {**YDL_OPTIONS, "logger": YtDlpLogger()}
        cookiefile = _resolve_cookiefile()
        if cookiefile:
            params["cookiefile"] = cookiefile
            logger.info("YouTube cookies enabled for yt-dlp authentication")
        self._ydl = yt_dlp.YoutubeDL(params)  # type: ignore[arg-type]
        # YoutubeDL is not thread-safe; extractions share it from executor threads
        self._extract_lock = asyncio.Lock()

    def _select_audio_format(self, data: dict[str, Any]) -> dict[str, Any] | None:
        """Select a stable direct audio format from yt-dlp formats.

        Args:
            data: yt-dlp extraction dictionary

        Returns:
            Best matching audio-only format with URL, or None
        """
        formats = data.get("formats")
        if not isinstance(formats, list):
            return None

        candidates: list[dict[str, Any]] = []
        for fmt in formats:
            if not isinstance(fmt, dict):
                continue
            if not fmt.get("url"):
                continue
            if fmt.get("vcodec") not in (None, "none"):
                continue
            acodec = fmt.get("acodec")
            if acodec in (None, "none"):
                continue
            protocol = fmt.get("protocol")
            if protocol not in (None, "https", "http"):
                continue
            candidates.append(fmt)

        if not candidates:
            return None

        def score(fmt: dict[str, Any]) -> tuple[int, float]:
            acodec = str(fmt.get("acodec") or "")
            ext = str(fmt.get("ext") or "")
            abr_raw = fmt.get("abr")
            abr = float(abr_raw) if isinstance(abr_raw, (int, float)) else 0.0

            codec_priority = 2 if "opus" in acodec else 1
            ext_priority = 1 if ext == "webm" else 0
            return (codec_priority + ext_priority, abr)

        return max(candidates, key=score)

    def _pick_stream(self, data: dict[str, Any]) -> _AudioStream:
        """Choose the audio stream to play and the HTTP headers it needs.

        Args:
            data: yt-dlp info dict of a single video

        Returns:
            Stream URL, its request headers and when YouTube allows streaming it

        Raises:
            AudioUnavailableError: If yt-dlp returned no playable URL
        """
        fmt = self._select_audio_format(data) or data
        url = fmt.get("url")
        if not url:
            video = data.get("webpage_url") or data.get("title")
            logger.warning("No playable audio stream for %s", video)
            raise AudioUnavailableError(f"No playable audio stream for {video!r}")

        headers = fmt.get("http_headers") or data.get("http_headers") or {}
        available_at = fmt.get("available_at")
        return _AudioStream(
            url=str(url),
            http_headers=(
                {str(key): str(value) for key, value in headers.items()}
                if isinstance(headers, dict)
                else {}
            ),
            available_at=(
                float(available_at) if isinstance(available_at, (int, float)) else None
            ),
        )

    async def _extract(self, query: str) -> dict[str, Any]:
        """Run yt-dlp off the event loop and return the video it resolves to.

        Args:
            query: YouTube URL or search query

        Returns:
            yt-dlp info dict of the video (first result for a search)

        Raises:
            SongNotFoundError: If nothing matches the query
            AudioUnavailableError: If yt-dlp fails to extract the video
            YouTubeError: On any other unexpected failure
        """
        loop = asyncio.get_running_loop()
        is_url = query.lower().startswith(("http://", "https://"))
        target = query if is_url else f"ytsearch1:{query}"
        extract = functools.partial(self._ydl.extract_info, target, download=False)
        try:
            async with self._extract_lock:
                data = await loop.run_in_executor(None, extract)
        except DownloadError as e:
            if "No suitable extractor" in str(e):
                logger.warning("Unsupported URL in query %r", query)
                raise SongNotFoundError(f"Unsupported URL: {query}") from e
            # YtDlpLogger.error has already logged yt-dlp's reason
            logger.warning("yt-dlp could not get audio for query %r", query)
            raise AudioUnavailableError(str(e)) from e
        except Exception as e:
            logger.error("Error extracting info for %r: %s", query, e, exc_info=True)
            raise YouTubeError(f"Unexpected error extracting {query!r}") from e

        info = cast("dict[str, Any] | None", data)
        if info and "entries" in info:
            # Search results: take the first video yt-dlp resolved
            info = next((entry for entry in info["entries"] or () if entry), None)
        if not info:
            logger.warning("No results for query %r", query)
            raise SongNotFoundError(f"No results for {query!r}")
        return info

    async def _wait_until_available(
        self, stream: _AudioStream, webpage_url: str
    ) -> None:
        """Wait until YouTube allows streaming the chosen format.

        With some player clients YouTube only serves a stream once its pre-roll
        ads would have finished (yt-dlp's ``available_at``); asking earlier gets
        HTTP 403, which FFmpeg turns into silence.

        Args:
            stream: Stream chosen for playback
            webpage_url: Video URL, for logging
        """
        if stream.available_at is None:
            return
        delay = stream.available_at - time.time()
        if delay <= 0:
            return
        if delay > MAX_STREAM_WAIT_SECONDS:
            logger.warning(
                "Stream for %s is available in %.0fs; waiting only %.0fs",
                webpage_url,
                delay,
                MAX_STREAM_WAIT_SECONDS,
            )
            delay = MAX_STREAM_WAIT_SECONDS
        else:
            logger.info("Waiting %.1fs for YouTube to allow %s", delay, webpage_url)
        await asyncio.sleep(delay)

    async def extract_info(self, query: str) -> dict[str, Any]:
        """Extract video information from YouTube.

        Args:
            query: YouTube URL or search query

        Returns:
            Dictionary with title, url, audio_url, duration, thumbnail, uploader
            and http_headers

        Raises:
            SongNotFoundError: If nothing matches the query
            AudioUnavailableError: If the video has no playable audio stream
            YouTubeError: On any other unexpected failure
        """
        data = await self._extract(query)
        stream = self._pick_stream(data)
        webpage_url = str(data.get("webpage_url", ""))
        await self._wait_until_available(stream, webpage_url)

        video_info = {
            "title": data.get("title", "Unknown"),
            "url": webpage_url,
            "audio_url": stream.url,
            "duration": data.get("duration", 0),
            "thumbnail": data.get("thumbnail", ""),
            "uploader": data.get("uploader", "Unknown"),
            "http_headers": stream.http_headers,
        }

        logger.info("Successfully extracted info for: %s", video_info["title"])
        return video_info

    async def get_fresh_stream_url(self, webpage_url: str) -> dict[str, Any] | None:
        """Get a fresh stream URL for a video (to avoid expiration).

        Returns once YouTube allows streaming it, waiting at most
        ``MAX_STREAM_WAIT_SECONDS``.

        Args:
            webpage_url: YouTube video URL

        Returns:
            Dictionary with audio_url and http_headers or None if failed
        """
        try:
            stream = self._pick_stream(await self._extract(webpage_url))
        except YouTubeError:
            return None  # Already logged

        await self._wait_until_available(stream, webpage_url)
        return {"audio_url": stream.url, "http_headers": stream.http_headers}

    def get_ffmpeg_options(self) -> dict[str, str]:
        """Get FFmpeg options for audio streaming.

        Returns:
            Dictionary with FFmpeg options
        """
        return FFMPEG_OPTIONS
