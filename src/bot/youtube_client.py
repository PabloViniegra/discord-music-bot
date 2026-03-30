"""YouTube client wrapper for yt-dlp integration."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import yt_dlp

logger = logging.getLogger("discord_bot.youtube")

AUDIO_FORMATS = "bestaudio[ext=webm][acodec=opus]/bestaudio[acodec=opus]/bestaudio[ext=m4a]/bestaudio/best"

# yt-dlp options for extracting info
YDL_OPTIONS = {
    "format": AUDIO_FORMATS,
    "noplaylist": True,
    "quiet": True,
    "no_warnings": True,
    "default_search": "ytsearch",
    "extract_flat": False,
    "source_address": "0.0.0.0",  # Bind to IPv4 to avoid IPv6 issues
}

# FFmpeg options for audio streaming
FFMPEG_OPTIONS = {
    "before_options": "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5",
    "options": "-vn",
}


def get_ffmpeg_options_with_headers(
    http_headers: dict[str, str] | None = None,
) -> dict[str, str]:
    """Get FFmpeg options with HTTP headers for YouTube streaming.

    Args:
        http_headers: Optional HTTP headers from yt-dlp

    Returns:
        Dictionary with before_options and options for FFmpeg
    """
    before_opts = "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5"

    # Add headers if provided
    if http_headers:
        # Build headers string - FFmpeg format: "Name: Value\r\n"
        headers_list = []
        for key, value in http_headers.items():
            # Escape special characters
            clean_value = value.replace("\\", "\\\\").replace('"', '\\"')
            headers_list.append(f"{key}: {clean_value}")

        if headers_list:
            headers_str = "\\r\\n".join(headers_list) + "\\r\\n"
            before_opts += f' -headers "{headers_str}"'

    return {
        "before_options": before_opts,
        "options": "-vn",
    }


class YouTubeClient:
    """Client for interacting with YouTube via yt-dlp."""

    def __init__(self) -> None:
        """Initialize the YouTube client."""
        self._ydl = yt_dlp.YoutubeDL(YDL_OPTIONS)  # type: ignore[arg-type]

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

    async def extract_info(self, query: str) -> dict[str, Any] | None:
        """Extract video information from YouTube.

        Args:
            query: YouTube URL or search query

        Returns:
            Dictionary with video info or None if extraction failed
        """
        loop = asyncio.get_event_loop()

        try:
            # Run yt-dlp in executor to avoid blocking
            data = await loop.run_in_executor(
                None, lambda: self._ydl.extract_info(query, download=False)
            )

            if not data:
                logger.warning(f"No data extracted for query: {query}")
                return None

            # If it's a search result, get the first entry
            # yt-dlp types don't fully cover playlist/search results
            if isinstance(data, dict) and "entries" in data:
                entries = data.get("entries", [])
                if not entries or not isinstance(entries, list):
                    logger.warning(f"No search results for query: {query}")
                    return None
                data = entries[0]

            # Extract relevant information
            selected_format = self._select_audio_format(data)
            audio_url = data.get("url", "")

            if selected_format and selected_format.get("url"):
                audio_url = selected_format["url"]

            video_info = {
                "title": data.get("title", "Unknown"),
                "url": data.get("webpage_url", ""),
                "audio_url": audio_url,
                "duration": data.get("duration", 0),
                "thumbnail": data.get("thumbnail", ""),
                "uploader": data.get("uploader", "Unknown"),
                "http_headers": data.get("http_headers", {}),
            }

            logger.info(f"Successfully extracted info for: {video_info['title']}")
            return video_info

        except Exception as e:
            # Catch all yt-dlp errors
            if "DownloadError" in type(e).__name__:
                logger.error(f"yt-dlp download error for query '{query}': {e}")
            else:
                logger.error(f"Error extracting info for '{query}': {e}", exc_info=True)
            return None

    async def get_fresh_stream_url(self, webpage_url: str) -> dict[str, Any] | None:
        """Get a fresh stream URL for a video (to avoid expiration).

        Args:
            webpage_url: YouTube video URL

        Returns:
            Dictionary with audio_url and http_headers or None if failed
        """
        loop = asyncio.get_event_loop()

        try:
            # Extract fresh info (this gets a new, non-expired URL)
            data = await loop.run_in_executor(
                None, lambda: self._ydl.extract_info(webpage_url, download=False)
            )

            if not data:
                logger.warning(f"Could not get fresh URL for: {webpage_url}")
                return None

            selected_format = self._select_audio_format(data)
            audio_url = data.get("url", "")

            if selected_format and selected_format.get("url"):
                audio_url = selected_format["url"]

            return {
                "audio_url": audio_url,
                "http_headers": data.get("http_headers", {}),
            }

        except Exception as e:
            logger.error(f"Error getting fresh stream URL: {e}", exc_info=True)
            return None

    def get_ffmpeg_options(self) -> dict[str, str]:
        """Get FFmpeg options for audio streaming.

        Returns:
            Dictionary with FFmpeg options
        """
        return FFMPEG_OPTIONS
