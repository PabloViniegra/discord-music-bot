"""Song lyrics from LRCLIB."""

from __future__ import annotations

import logging
import re
from typing import Any, NamedTuple

import aiohttp

from bot.http_client import fetch_json

logger = logging.getLogger("discord_bot.lyrics")

LYRICS_URL = "https://lrclib.net/api/search"
LYRICS_TIMEOUT_SECONDS = 15.0
# Versions of the same recording rarely differ by more than this
MAX_DURATION_DIFFERENCE_SECONDS = 5

_TITLE_NOISE = re.compile(
    r"""
    [(\[][^)\]]*\b(?:official|oficial|video|vídeo|videoclip|audio|lyrics?|letra|
        visuali[sz]er|remaster(?:ed|izado)?|hd|hq|4k|mv|ft|feat)\b[^)\]]*[)\]]
    | \b(?:ft|feat)\b\.?[^()\[\]|-]*
    | \|.*
    """,
    re.IGNORECASE | re.VERBOSE,
)
_CHANNEL_NOISE = re.compile(r"\s+-\s+Topic$|VEVO$", re.IGNORECASE)


class LyricsError(Exception):
    """The lyrics service cannot be queried."""


class Lyrics(NamedTuple):
    """Lyrics found for a song."""

    title: str
    artist: str
    text: str


def clean_title(title: str) -> str:
    """Remove from a video title what is not the song or its artist.

    Args:
        title: YouTube video title

    Returns:
        Title without notes such as "(Official Video)", or the original title if
        nothing else is left
    """
    return " ".join(_TITLE_NOISE.sub(" ", title).split()) or title


def _is_usable(result: Any) -> bool:
    """Check that a search result has a title, an artist and some lyrics."""
    return isinstance(result, dict) and all(
        isinstance(result.get(key), str) and result[key].strip()
        for key in ("trackName", "artistName", "plainLyrics")
    )


async def find_lyrics(query: str, duration: int | None = None) -> Lyrics | None:
    """Find lyrics for a search text.

    Args:
        query: Artist and title
        duration: Song duration in seconds, to prefer the same recording

    Returns:
        Best match or None if there is none

    Raises:
        LyricsError: If the service cannot be queried
    """
    try:
        results = await fetch_json(
            LYRICS_URL, {"q": query}, timeout=LYRICS_TIMEOUT_SECONDS
        )
    except (aiohttp.ClientError, TimeoutError, ValueError) as e:
        logger.warning("Lyrics search failed for %r: %r", query, e)
        raise LyricsError(f"Lyrics search failed for {query!r}") from e

    if not isinstance(results, list):
        logger.warning("Unexpected lyrics response for %r", query)
        raise LyricsError(f"Unexpected lyrics response for {query!r}")
    candidates = [result for result in results if _is_usable(result)]
    if not candidates:
        return None
    best = next(
        (
            result
            for result in candidates
            if duration
            and abs((result.get("duration") or 0) - duration)
            <= MAX_DURATION_DIFFERENCE_SECONDS
        ),
        candidates[0],
    )
    return Lyrics(best["trackName"], best["artistName"], best["plainLyrics"])


async def find_song_lyrics(title: str, uploader: str, duration: int) -> Lyrics | None:
    """Find lyrics for a YouTube video.

    Args:
        title: Video title
        uploader: Channel name, used as the artist if the title lacks one
        duration: Video duration in seconds, to prefer the same recording

    Returns:
        Best match or None if there is none

    Raises:
        LyricsError: If the service cannot be queried
    """
    song = clean_title(title)
    if not re.search(r"\s[-–—]\s", song):
        artist = _CHANNEL_NOISE.sub("", uploader)
        lyrics = await find_lyrics(f"{artist} {song}", duration)
        if lyrics:
            return lyrics
    return await find_lyrics(song, duration)
