"""Tests for the lyrics search and the HTTP helper."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, patch

import aiohttp
import pytest
from aiohttp import web

from bot.http_client import fetch_json
from bot.lyrics import LyricsError, clean_title, find_lyrics, find_song_lyrics


def result(title: str, duration: float = 200, text: str | None = "la la") -> dict:
    """Build an LRCLIB search result."""
    return {
        "trackName": title,
        "artistName": "Artist",
        "duration": duration,
        "plainLyrics": text,
    }


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Queen - Bohemian Rhapsody (Official Video)", "Queen - Bohemian Rhapsody"),
        ("Rosalía - Malamente [Videoclip Oficial]", "Rosalía - Malamente"),
        ("Artist - Song ft. Someone", "Artist - Song"),
        ("Artist - Song | Channel name", "Artist - Song"),
        ("Artist - Song (Part 2)", "Artist - Song (Part 2)"),
        ("(Official Video)", "(Official Video)"),
    ],
)
def test_clean_title(title: str, expected: str) -> None:
    assert clean_title(title) == expected


async def test_find_lyrics_skips_results_without_text() -> None:
    results = [result("Instrumental", text=None), result("Sung")]
    with patch("bot.lyrics.fetch_json", AsyncMock(return_value=results)):
        lyrics = await find_lyrics("artist song")

    assert lyrics is not None
    assert (lyrics.title, lyrics.artist, lyrics.text) == ("Sung", "Artist", "la la")


async def test_find_song_lyrics_prefers_same_duration() -> None:
    results = [result("Live", duration=400), result("Studio", duration=203)]
    with patch("bot.lyrics.fetch_json", AsyncMock(return_value=results)):
        lyrics = await find_song_lyrics("Artist - Song", "Channel", 200)

    assert lyrics is not None
    assert lyrics.title == "Studio"


async def test_find_song_lyrics_uses_channel_as_artist_then_title_alone() -> None:
    fetch = AsyncMock(side_effect=[[], [result("Song")]])
    with patch("bot.lyrics.fetch_json", fetch):
        lyrics = await find_song_lyrics("Song", "Artist - Topic", 200)

    assert lyrics is not None
    assert [call.args[1]["q"] for call in fetch.await_args_list] == [
        "Artist Song",
        "Song",
    ]


async def test_no_lyrics_found() -> None:
    with patch("bot.lyrics.fetch_json", AsyncMock(return_value=[])):
        assert await find_lyrics("nothing") is None


@pytest.mark.parametrize("error", [aiohttp.ClientError(), TimeoutError(), ValueError()])
async def test_service_failure(error: Exception) -> None:
    with (
        patch("bot.lyrics.fetch_json", AsyncMock(side_effect=error)),
        pytest.raises(LyricsError),
    ):
        await find_lyrics("song")


async def test_unexpected_response_is_a_service_failure() -> None:
    with (
        patch("bot.lyrics.fetch_json", AsyncMock(return_value={"error": "x"})),
        pytest.raises(LyricsError),
    ):
        await find_lyrics("song")


async def test_malformed_and_blank_results_are_skipped() -> None:
    results = ["text", {"plainLyrics": "no title"}, result("Blank", text=" \n ")]
    with patch("bot.lyrics.fetch_json", AsyncMock(return_value=results)):
        assert await find_lyrics("song") is None


@pytest.fixture
async def server_url() -> Any:
    """Local server that mimics the public APIs."""

    async def handle(request: web.Request) -> web.Response:
        if request.query["q"] == "fail":
            return web.Response(status=503)
        return web.Response(
            text='["' + request.query["q"] + '"]', content_type="text/javascript"
        )

    app = web.Application()
    app.router.add_get("/", handle)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    host, port = runner.addresses[0][:2]
    yield f"http://{host}:{port}/"
    await runner.cleanup()


async def test_fetch_json_accepts_any_content_type(server_url: str) -> None:
    assert await fetch_json(server_url, {"q": "canción"}, timeout=5) == ["canción"]


async def test_fetch_json_raises_on_error_status(server_url: str) -> None:
    with pytest.raises(aiohttp.ClientResponseError):
        await fetch_json(server_url, {"q": "fail"}, timeout=5)
