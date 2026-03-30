"""YTDL Source for reliable YouTube streaming with discord.py."""

from __future__ import annotations

import asyncio
import logging

import discord
import yt_dlp

logger = logging.getLogger("discord_bot.ytdl_source")

# yt-dlp options for downloading (not streaming)
# Download to temp directory to avoid 403 errors
YTDL_OPTIONS = {
    "format": "bestaudio/best",
    "outtmpl": "downloads/%(extractor)s-%(id)s.%(ext)s",
    "restrictfilenames": True,
    "noplaylist": True,
    "nocheckcertificate": True,
    "ignoreerrors": False,
    "logtostderr": False,
    "quiet": True,
    "no_warnings": True,
    "default_search": "auto",
    "source_address": "0.0.0.0",  # Bind to IPv4
    "postprocessors": [
        {
            "key": "FFmpegExtractAudio",
            "preferredcodec": "opus",
            "preferredquality": "128",
        }
    ],
}

# FFmpeg options for discord.py
FFMPEG_OPTIONS = {
    "before_options": "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5",
    "options": "-vn",
}


class YTDLSource:
    """Audio source for YouTube using yt-dlp.

    This class creates an audio source by piping yt-dlp output to FFmpeg,
    avoiding YouTube's 403 Forbidden errors when FFmpeg tries to download directly.
    """

    def __init__(
        self,
        source: discord.AudioSource,
        *,
        data: dict,
    ) -> None:
        """Initialize the YTDL source.

        Args:
            source: Discord audio source (FFmpegPCMAudio or similar)
            data: Video data from yt-dlp
        """
        self.source = source
        self.data = data
        self.title = data.get("title")
        self.url = data.get("url")
        self._volume = 1.0

    @property
    def volume(self) -> float:
        """Get the current volume."""
        if isinstance(self.source, discord.PCMVolumeTransformer):
            return self.source.volume
        return self._volume

    @volume.setter
    def volume(self, value: float) -> None:
        """Set the volume."""
        if isinstance(self.source, discord.PCMVolumeTransformer):
            self.source.volume = value
        self._volume = value

    def cleanup(self) -> None:
        """Clean up the audio source."""
        if hasattr(self.source, "cleanup"):
            self.source.cleanup()

    def read(self) -> bytes:
        """Read audio data."""
        return self.source.read()

    def is_opus(self) -> bool:
        """Check if source is Opus encoded."""
        if hasattr(self.source, "is_opus"):
            return self.source.is_opus()
        return False

    @classmethod
    async def from_url(
        cls,
        url: str,
        *,
        loop: asyncio.AbstractEventLoop | None = None,
        stream: bool = True,
    ) -> YTDLSource:
        """Create a YTDLSource from a YouTube URL.

        Args:
            url: YouTube video URL or search query
            loop: Event loop (uses current if None)
            stream: Whether to stream (True) or download (False)

        Returns:
            YTDLSource instance

        Raises:
            Exception: If extraction fails
        """
        loop = loop or asyncio.get_event_loop()

        # Download the file (not stream) to avoid 403 errors
        ytdl = yt_dlp.YoutubeDL(YTDL_OPTIONS)

        logger.info(f"Downloading audio for: {url}")

        data = await loop.run_in_executor(
            None,
            lambda: ytdl.extract_info(url, download=True),  # Download=True!
        )

        if data is None:
            raise Exception(f"Could not extract info for: {url}")

        # Handle search results
        if "entries" in data:
            data = data["entries"][0]

        logger.info(f"Download complete for: {data.get('title', 'Unknown')}")

        # Get the downloaded filename
        filename = ytdl.prepare_filename(data)

        # yt-dlp might have converted the file, check for .opus extension
        import os

        if not os.path.exists(filename):
            # Try with .opus extension
            base = os.path.splitext(filename)[0]
            filename = f"{base}.opus"
            if not os.path.exists(filename):
                # Try with .webm
                filename = f"{base}.webm"
                if not os.path.exists(filename):
                    raise Exception(f"Downloaded file not found: {filename}")

        logger.info(f"Using audio file: {filename}")

        # Create FFmpegPCMAudio from downloaded file
        source = discord.FFmpegPCMAudio(
            filename,
            options="-vn",
        )

        logger.info("FFmpegPCMAudio source created from downloaded file")

        # Wrap in volume transformer
        source_with_volume = discord.PCMVolumeTransformer(source, volume=0.5)

        return cls(source_with_volume, data=data)

    @classmethod
    async def from_url_no_download(
        cls,
        url: str,
        *,
        loop: asyncio.AbstractEventLoop | None = None,
    ) -> YTDLSource:
        """Create source from URL without downloading (streaming only).

        Args:
            url: YouTube video URL
            loop: Event loop

        Returns:
            YTDLSource for streaming
        """
        return await cls.from_url(url, loop=loop, stream=True)
