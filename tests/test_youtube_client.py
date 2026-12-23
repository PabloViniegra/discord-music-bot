"""Tests for YouTube client integration.

This module tests the YouTubeClient class that wraps yt-dlp
for extracting video information from YouTube.
"""

from __future__ import annotations

import asyncio
import base64
import logging
import os
import shlex
import threading
import time
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from yt_dlp.extractor.common import InfoExtractor
from yt_dlp.utils import DownloadError

from bot.youtube_client import (
    AUDIO_FORMATS,
    FFMPEG_OPTIONS,
    MAX_STREAM_WAIT_SECONDS,
    YDL_OPTIONS,
    AudioUnavailableError,
    SongNotFoundError,
    YouTubeClient,
    YouTubeError,
    YtDlpLogger,
    _resolve_cookiefile,
    fetch_suggestions,
    get_ffmpeg_options_with_headers,
    is_playlist_url,
)

YOUTUBE_LOGGER = "discord_bot.youtube"


def make_audio_format(**overrides: Any) -> dict[str, Any]:
    """Build a direct opus audio format shaped like yt-dlp's.

    Args:
        **overrides: Fields to add or replace

    Returns:
        Format dictionary
    """
    fmt: dict[str, Any] = {
        "format_id": "251",
        "url": "https://example.com/opus",
        "vcodec": "none",
        "acodec": "opus",
        "protocol": "https",
        "ext": "webm",
        "abr": 128,
    }
    fmt.update(overrides)
    return fmt


def make_video_data(**format_overrides: Any) -> dict[str, Any]:
    """Build a yt-dlp video info dict with one direct audio format.

    Args:
        **format_overrides: Fields to add or replace in the audio format

    Returns:
        Video info dictionary
    """
    return {
        "title": "Test Song Title",
        "webpage_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "url": "https://example.com/video-level",
        "http_headers": {"User-Agent": "video-level"},
        "formats": [make_audio_format(**format_overrides)],
    }


@pytest.fixture
def youtube_client() -> YouTubeClient:
    """Create a YouTubeClient instance for testing.

    Returns:
        YouTubeClient instance
    """
    return YouTubeClient()


class TestYouTubeClient:
    """Tests for YouTubeClient class."""

    def test_youtube_client_initialization(self, youtube_client: YouTubeClient) -> None:
        """Test YouTubeClient initialization."""
        assert youtube_client._ydl is not None
        assert isinstance(youtube_client._ydl.params["logger"], YtDlpLogger)

    def test_get_ffmpeg_options(self, youtube_client: YouTubeClient) -> None:
        """Test getting FFmpeg options."""
        options = youtube_client.get_ffmpeg_options()

        assert options == FFMPEG_OPTIONS
        assert "before_options" in options
        assert "options" in options
        assert "-vn" in options["options"]

    @pytest.mark.asyncio
    async def test_extract_info_with_url(
        self, youtube_client: YouTubeClient, sample_ydl_data: dict[str, Any]
    ) -> None:
        """Test extracting info from a direct YouTube URL."""
        with patch.object(
            youtube_client._ydl, "extract_info", return_value=sample_ydl_data
        ):
            result = await youtube_client.extract_info(
                "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
            )

        assert result["title"] == "Test Song Title"
        assert result["url"] == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
        assert result["audio_url"] == "https://example.com/audio.m4a"
        assert result["duration"] == 213
        assert (
            result["thumbnail"]
            == "https://i.ytimg.com/vi/dQw4w9WgXcQ/maxresdefault.jpg"
        )
        assert result["uploader"] == "Test Channel"

    @pytest.mark.asyncio
    async def test_extract_info_with_search_query(
        self,
        youtube_client: YouTubeClient,
        sample_ydl_search_data: dict[str, Any],
    ) -> None:
        """Test extracting info from a search query."""
        with patch.object(
            youtube_client._ydl,
            "extract_info",
            return_value=sample_ydl_search_data,
        ):
            result = await youtube_client.extract_info("never gonna give you up")

        assert result["title"] == "Test Song Title"
        assert "youtube.com" in result["url"]

    @pytest.mark.asyncio
    async def test_extract_info_skips_empty_search_entries(
        self, youtube_client: YouTubeClient, sample_ydl_data: dict[str, Any]
    ) -> None:
        """Use the first search entry yt-dlp actually resolved."""
        search = {"entries": [None, sample_ydl_data], "_type": "playlist"}

        with patch.object(youtube_client._ydl, "extract_info", return_value=search):
            result = await youtube_client.extract_info("never gonna give you up")

        assert result["title"] == "Test Song Title"

    @pytest.mark.asyncio
    async def test_extract_info_no_data(self, youtube_client: YouTubeClient) -> None:
        """Test extraction when yt-dlp returns None."""
        with (
            patch.object(youtube_client._ydl, "extract_info", return_value=None),
            pytest.raises(SongNotFoundError),
        ):
            await youtube_client.extract_info("invalid query")

    @pytest.mark.asyncio
    async def test_extract_info_empty_search_results(
        self, youtube_client: YouTubeClient
    ) -> None:
        """Test extraction when search returns no results."""
        empty_search = {"entries": [], "_type": "playlist"}

        with (
            patch.object(
                youtube_client._ydl, "extract_info", return_value=empty_search
            ),
            pytest.raises(SongNotFoundError),
        ):
            await youtube_client.extract_info("nonexistent video")

    @pytest.mark.asyncio
    async def test_extract_info_missing_fields(
        self, youtube_client: YouTubeClient
    ) -> None:
        """Test extraction with missing optional fields."""
        incomplete_data = {
            "title": "Test Video",
            "webpage_url": "https://youtube.com/watch?v=test",
            "url": "https://example.com/audio",
            # Missing: duration, thumbnail, uploader, http_headers, formats
        }

        with patch.object(
            youtube_client._ydl, "extract_info", return_value=incomplete_data
        ):
            result = await youtube_client.extract_info("test query")

        assert result["title"] == "Test Video"
        assert result["url"] == "https://youtube.com/watch?v=test"
        assert result["audio_url"] == "https://example.com/audio"
        # Should have defaults for missing fields
        assert result["duration"] == 0
        assert result["thumbnail"] == ""
        assert result["uploader"] == "Unknown"
        assert result["http_headers"] == {}

    @pytest.mark.asyncio
    async def test_extract_info_without_audio_url(
        self, youtube_client: YouTubeClient
    ) -> None:
        """A video found without any playable URL is reported as no audio."""
        data = {
            "title": "Test Video",
            "webpage_url": "https://youtube.com/watch?v=test",
            "formats": [make_audio_format(url=None)],
        }

        with (
            patch.object(youtube_client._ydl, "extract_info", return_value=data),
            pytest.raises(AudioUnavailableError),
        ):
            await youtube_client.extract_info("test query")

    @pytest.mark.asyncio
    async def test_extract_info_exception_handling(
        self, youtube_client: YouTubeClient
    ) -> None:
        """Unexpected errors are wrapped in the base YouTubeError."""
        with (
            patch.object(
                youtube_client._ydl,
                "extract_info",
                side_effect=Exception("Network error"),
            ),
            pytest.raises(YouTubeError) as excinfo,
        ):
            await youtube_client.extract_info("test query")

        assert excinfo.type is YouTubeError
        assert str(excinfo.value.__cause__) == "Network error"

    @pytest.mark.asyncio
    async def test_extract_info_download_error(
        self, youtube_client: YouTubeClient, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A yt-dlp DownloadError means the audio could not be obtained."""
        error = DownloadError(
            "ERROR: [youtube] dQw4w9WgXcQ: Requested format is not available"
        )

        with (
            patch.object(youtube_client._ydl, "extract_info", side_effect=error),
            pytest.raises(AudioUnavailableError) as excinfo,
        ):
            await youtube_client.extract_info("unavailable video")

        assert excinfo.value.__cause__ is error
        assert any(
            record.levelno == logging.WARNING
            and "unavailable video" in record.getMessage()
            for record in caplog.records
        )

    @pytest.mark.asyncio
    async def test_extract_info_unsupported_url(
        self, youtube_client: YouTubeClient
    ) -> None:
        """A URL outside YouTube is rejected without any network request."""
        with (
            patch.object(youtube_client._ydl, "urlopen") as urlopen,
            pytest.raises(SongNotFoundError),
        ):
            await youtube_client.extract_info("http://127.0.0.1:8080/internal.webm")

        urlopen.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "query", ["ytsearch50:lofi", "scsearch:lofi", "localhost:8080/a", "//host/a"]
    )
    async def test_extract_info_treats_non_urls_as_search_text(
        self,
        youtube_client: YouTubeClient,
        sample_ydl_data: dict[str, Any],
        query: str,
    ) -> None:
        """yt-dlp prefixes and scheme-less URLs cannot select an extractor."""
        with patch.object(
            youtube_client._ydl, "extract_info", return_value=sample_ydl_data
        ) as mock_extract:
            await youtube_client.extract_info(query)

        mock_extract.assert_called_once_with(f"ytsearch1:{query}", download=False)

    @pytest.mark.asyncio
    async def test_extract_info_playlist_extracts_only_first_video(
        self, youtube_client: YouTubeClient
    ) -> None:
        """A playlist URL does not extract the videos that will not be played."""
        extracted: list[str] = []

        class FakeVideoIE(InfoExtractor):
            _VALID_URL = r"https://fake\.test/video/(?P<id>\d+)"

            def _real_extract(self, url: str) -> dict[str, Any]:
                extracted.append(url)
                return {
                    "id": self._match_id(url),
                    "title": url,
                    "formats": [make_audio_format()],
                }

        class FakePlaylistIE(InfoExtractor):
            _VALID_URL = r"https://fake\.test/playlist"

            def _real_extract(self, url: str) -> dict[str, Any]:
                return self.playlist_result(
                    [self.url_result(f"https://fake.test/video/{i}") for i in range(5)],
                    "playlist",
                )

        youtube_client._ydl.add_info_extractor(FakeVideoIE())
        youtube_client._ydl.add_info_extractor(FakePlaylistIE())

        result = await youtube_client.extract_info("https://fake.test/playlist")

        assert result["title"] == "https://fake.test/video/0"
        assert extracted == ["https://fake.test/video/0"]

    @pytest.mark.asyncio
    async def test_extract_info_calls_ydl_correctly(
        self, youtube_client: YouTubeClient, sample_ydl_data: dict[str, Any]
    ) -> None:
        """Test that extract_info calls yt-dlp with correct parameters."""
        query = "test query"

        with patch.object(
            youtube_client._ydl, "extract_info", return_value=sample_ydl_data
        ) as mock_extract:
            await youtube_client.extract_info(query)

            # Verify yt-dlp was called with correct parameters
            mock_extract.assert_called_once_with(f"ytsearch1:{query}", download=False)

    @pytest.mark.asyncio
    async def test_concurrent_extractions_do_not_overlap(
        self, youtube_client: YouTubeClient, sample_ydl_data: dict[str, Any]
    ) -> None:
        """The shared YoutubeDL instance is never used by two threads at once."""
        active = 0
        max_active = 0
        guard = threading.Lock()

        def slow_extract(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
            nonlocal active, max_active
            with guard:
                active += 1
                max_active = max(max_active, active)
            time.sleep(0.05)
            with guard:
                active -= 1
            return sample_ydl_data

        with patch.object(
            youtube_client._ydl, "extract_info", side_effect=slow_extract
        ):
            await asyncio.gather(
                *(youtube_client.extract_info(f"query {i}") for i in range(3))
            )

        assert max_active == 1

    @pytest.mark.asyncio
    async def test_extract_info_uses_selected_format_headers(
        self, youtube_client: YouTubeClient
    ) -> None:
        """URL and headers come from the chosen audio format."""
        data = make_video_data(http_headers={"User-Agent": "format-level"})

        with patch.object(youtube_client._ydl, "extract_info", return_value=data):
            result = await youtube_client.extract_info("test query")

        assert result["audio_url"] == "https://example.com/opus"
        assert result["http_headers"] == {"User-Agent": "format-level"}

    @pytest.mark.asyncio
    async def test_extract_info_falls_back_to_video_headers(
        self, youtube_client: YouTubeClient
    ) -> None:
        """Use the video-level headers when the format has none."""
        data = make_video_data()

        with patch.object(youtube_client._ydl, "extract_info", return_value=data):
            result = await youtube_client.extract_info("test query")

        assert result["audio_url"] == "https://example.com/opus"
        assert result["http_headers"] == {"User-Agent": "video-level"}

    def test_ydl_options_configuration(self) -> None:
        """Test that YDL_OPTIONS are configured correctly."""
        assert YDL_OPTIONS["format"] == AUDIO_FORMATS
        assert YDL_OPTIONS["noplaylist"] is True
        assert YDL_OPTIONS["quiet"] is True
        assert YDL_OPTIONS["playlist_items"] == "1"
        assert YDL_OPTIONS["allowed_extractors"] == ["youtube.*"]
        assert YDL_OPTIONS["extract_flat"] is False
        assert YDL_OPTIONS["color"] == "never"
        # yt-dlp picks the player clients: forcing one broke playback before
        assert "extractor_args" not in YDL_OPTIONS

    def test_select_audio_format_prefers_opus_webm(
        self, youtube_client: YouTubeClient
    ) -> None:
        """Prefer direct audio-only opus/webm formats when available."""
        data = {
            "formats": [
                {
                    "format_id": "140",
                    "url": "https://example.com/m4a",
                    "vcodec": "none",
                    "acodec": "mp4a.40.2",
                    "protocol": "https",
                    "ext": "m4a",
                    "abr": 128,
                },
                {
                    "format_id": "251",
                    "url": "https://example.com/opus",
                    "vcodec": "none",
                    "acodec": "opus",
                    "protocol": "https",
                    "ext": "webm",
                    "abr": 128,
                },
            ]
        }

        selected = youtube_client._select_audio_format(data)

        assert selected is not None
        assert selected["format_id"] == "251"

    def test_select_audio_format_ignores_non_audio(
        self, youtube_client: YouTubeClient
    ) -> None:
        """Ignore formats without direct URL or with video codec."""
        data = {
            "formats": [
                {
                    "format_id": "sb3",
                    "url": "https://example.com/sabr",
                    "vcodec": "vp9",
                    "acodec": "opus",
                    "protocol": "https",
                    "ext": "webm",
                },
                {
                    "format_id": "251",
                    "url": "https://example.com/audio",
                    "vcodec": "none",
                    "acodec": "opus",
                    "protocol": "https",
                    "ext": "webm",
                },
            ]
        }

        selected = youtube_client._select_audio_format(data)

        assert selected is not None
        assert selected["format_id"] == "251"

    def test_ffmpeg_options_configuration(self) -> None:
        """Test that FFMPEG_OPTIONS are configured correctly."""
        assert "before_options" in FFMPEG_OPTIONS
        assert "options" in FFMPEG_OPTIONS
        assert "-reconnect 1" in FFMPEG_OPTIONS["before_options"]
        assert "-vn" in FFMPEG_OPTIONS["options"]


class TestGetFreshStreamUrl:
    """Tests for YouTubeClient.get_fresh_stream_url."""

    VIDEO_URL = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"

    @pytest.mark.asyncio
    async def test_returns_stream_without_waiting(
        self, youtube_client: YouTubeClient
    ) -> None:
        """Return URL and headers at once when no wait is needed."""
        data = make_video_data(http_headers={"User-Agent": "format-level"})

        with (
            patch.object(youtube_client._ydl, "extract_info", return_value=data),
            patch("bot.youtube_client.asyncio.sleep", new=AsyncMock()) as sleep,
        ):
            result = await youtube_client.get_fresh_stream_url(self.VIDEO_URL)

        assert result == {
            "audio_url": "https://example.com/opus",
            "http_headers": {"User-Agent": "format-level"},
        }
        sleep.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_waits_until_stream_is_available(
        self, youtube_client: YouTubeClient
    ) -> None:
        """Wait for available_at: YouTube answers 403 before that time."""
        data = make_video_data(available_at=int(time.time()) + 5)

        with (
            patch.object(youtube_client._ydl, "extract_info", return_value=data),
            patch("bot.youtube_client.asyncio.sleep", new=AsyncMock()) as sleep,
        ):
            result = await youtube_client.get_fresh_stream_url(self.VIDEO_URL)

        assert result is not None
        sleep.assert_awaited_once()
        assert 3 < sleep.await_args.args[0] <= 5

    @pytest.mark.asyncio
    async def test_wait_is_capped(self, youtube_client: YouTubeClient) -> None:
        """Never wait longer than MAX_STREAM_WAIT_SECONDS."""
        data = make_video_data(available_at=int(time.time()) + 600)

        with (
            patch.object(youtube_client._ydl, "extract_info", return_value=data),
            patch("bot.youtube_client.asyncio.sleep", new=AsyncMock()) as sleep,
        ):
            await youtube_client.get_fresh_stream_url(self.VIDEO_URL)

        sleep.assert_awaited_once_with(MAX_STREAM_WAIT_SECONDS)

    @pytest.mark.asyncio
    async def test_no_wait_when_already_available(
        self, youtube_client: YouTubeClient
    ) -> None:
        """Do not wait when available_at is in the past."""
        data = make_video_data(available_at=int(time.time()) - 10)

        with (
            patch.object(youtube_client._ydl, "extract_info", return_value=data),
            patch("bot.youtube_client.asyncio.sleep", new=AsyncMock()) as sleep,
        ):
            result = await youtube_client.get_fresh_stream_url(self.VIDEO_URL)

        assert result is not None
        sleep.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_returns_none_on_download_error(
        self, youtube_client: YouTubeClient
    ) -> None:
        """Return None so the caller can fall back to the cached URL."""
        error = DownloadError("ERROR: [youtube] dQw4w9WgXcQ: Video unavailable")

        with patch.object(youtube_client._ydl, "extract_info", side_effect=error):
            assert await youtube_client.get_fresh_stream_url(self.VIDEO_URL) is None

    @pytest.mark.asyncio
    async def test_returns_none_without_audio_url(
        self, youtube_client: YouTubeClient
    ) -> None:
        """Return None when the video has no playable URL."""
        data = {"title": "Test Video", "formats": []}

        with patch.object(youtube_client._ydl, "extract_info", return_value=data):
            assert await youtube_client.get_fresh_stream_url(self.VIDEO_URL) is None


class TestFfmpegOptionsWithHeaders:
    """Tests for get_ffmpeg_options_with_headers."""

    @pytest.mark.parametrize("headers", [None, {}])
    def test_without_headers(self, headers: dict[str, str] | None) -> None:
        """No headers means the plain streaming options."""
        assert get_ffmpeg_options_with_headers(headers) == FFMPEG_OPTIONS

    def test_headers_reach_ffmpeg_as_one_crlf_argument(self) -> None:
        """discord.py shlex-splits before_options; headers must survive intact."""
        headers = {
            "User-Agent": 'Mozilla/5.0 (X11; Linux) "quoted" it\'s',
            "Accept-Language": "en-us,en;q=0.5",
        }

        options = get_ffmpeg_options_with_headers(headers)
        args = shlex.split(options["before_options"])

        assert args[: args.index("-headers")] == shlex.split(
            FFMPEG_OPTIONS["before_options"]
        )
        assert args[args.index("-headers") + 1] == (
            'User-Agent: Mozilla/5.0 (X11; Linux) "quoted" it\'s\r\n'
            "Accept-Language: en-us,en;q=0.5\r\n"
        )
        assert options["options"] == FFMPEG_OPTIONS["options"]


class TestYtDlpLogger:
    """Tests for the yt-dlp to logging adapter."""

    def levels(self, caplog: pytest.LogCaptureFixture) -> list[int]:
        """Return the levels logged by the YouTube logger.

        Args:
            caplog: Pytest log capture

        Returns:
            Log levels in order
        """
        return [r.levelno for r in caplog.records if r.name == YOUTUBE_LOGGER]

    def test_debug_and_info_go_to_debug(self, caplog: pytest.LogCaptureFixture) -> None:
        """yt-dlp progress chatter stays out of the normal log."""
        caplog.set_level(logging.DEBUG, logger=YOUTUBE_LOGGER)
        ytdlp_logger = YtDlpLogger()

        ytdlp_logger.debug("[youtube] Extracting URL")
        ytdlp_logger.info("[info] Downloading 1 format(s): 251")

        assert self.levels(caplog) == [logging.DEBUG, logging.DEBUG]

    def test_repeated_warning_logged_once_at_warning_level(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A warning repeated on every extraction is reported once."""
        caplog.set_level(logging.DEBUG, logger=YOUTUBE_LOGGER)
        ytdlp_logger = YtDlpLogger()

        ytdlp_logger.warning("No supported JavaScript runtime could be found")
        ytdlp_logger.warning("No supported JavaScript runtime could be found")
        ytdlp_logger.warning("[youtube] abc: Some other warning")

        assert self.levels(caplog) == [logging.WARNING, logging.DEBUG, logging.WARNING]

    def test_remembered_warnings_are_bounded(self) -> None:
        """The memory of seen warnings does not grow without limit."""
        ytdlp_logger = YtDlpLogger()

        for i in range(YtDlpLogger.MAX_REMEMBERED_WARNINGS + 5):
            ytdlp_logger.warning(f"[youtube] video{i}: warning")

        assert len(ytdlp_logger._seen_warnings) <= YtDlpLogger.MAX_REMEMBERED_WARNINGS

    def test_error_logged_as_error(self, caplog: pytest.LogCaptureFixture) -> None:
        """yt-dlp errors keep their level, including non-fatal ones."""
        caplog.set_level(logging.DEBUG, logger=YOUTUBE_LOGGER)

        YtDlpLogger().error("ERROR: [youtube] abc: Video unavailable")

        assert self.levels(caplog) == [logging.ERROR]


class TestYouTubeCookies:
    """Tests for optional YouTube cookiefile resolution."""

    def test_no_env_vars_returns_none(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """No cookiefile is configured when cookie env vars are absent."""
        monkeypatch.delenv("YOUTUBE_COOKIES_FILE", raising=False)
        monkeypatch.delenv("YOUTUBE_COOKIES", raising=False)

        assert _resolve_cookiefile() is None
        client = YouTubeClient()
        assert "cookiefile" not in client._ydl.params

    def test_cookies_file_env_var_takes_precedence(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """YOUTUBE_COOKIES_FILE is passed directly to yt-dlp."""
        cookie_path = tmp_path / "cookies.txt"
        cookie_path.write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")
        monkeypatch.setenv("YOUTUBE_COOKIES_FILE", str(cookie_path))
        monkeypatch.setenv("YOUTUBE_COOKIES", "ignored")

        client = YouTubeClient()
        assert client._ydl.params["cookiefile"] == str(cookie_path)

    def test_base64_cookies_env_var_written_to_private_temp_file(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Base64-encoded YOUTUBE_COOKIES is decoded to a 0600 temp file."""
        raw = "# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t0\tSID\tabc\n"
        encoded = base64.b64encode(raw.encode("utf-8")).decode("ascii")
        monkeypatch.delenv("YOUTUBE_COOKIES_FILE", raising=False)
        monkeypatch.setenv("YOUTUBE_COOKIES", encoded)

        path_str = _resolve_cookiefile()
        assert path_str is not None
        path = Path(path_str)
        try:
            assert path.read_text(encoding="utf-8") == raw
            assert (os.stat(path).st_mode & 0o777) == 0o600
        finally:
            path.unlink(missing_ok=True)

    def test_raw_netscape_cookies_env_var_supported(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Raw Netscape cookie text in YOUTUBE_COOKIES is written verbatim."""
        raw = "# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t0\tSID\txyz\n"
        monkeypatch.delenv("YOUTUBE_COOKIES_FILE", raising=False)
        monkeypatch.setenv("YOUTUBE_COOKIES", raw)

        path_str = _resolve_cookiefile()
        assert path_str is not None
        path = Path(path_str)
        try:
            assert path.read_text(encoding="utf-8") == raw
        finally:
            path.unlink(missing_ok=True)

    def test_invalid_base64_cookies_logs_warning_and_returns_none(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Malformed YOUTUBE_COOKIES logs a warning without crashing startup."""
        monkeypatch.delenv("YOUTUBE_COOKIES_FILE", raising=False)
        monkeypatch.setenv("YOUTUBE_COOKIES", "!!!not-valid-base64!!!")
        caplog.set_level(logging.WARNING, logger=YOUTUBE_LOGGER)

        assert _resolve_cookiefile() is None
        assert any("YOUTUBE_COOKIES" in r.message for r in caplog.records)


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("https://www.youtube.com/playlist?list=PL1", True),
        ("https://music.youtube.com/playlist?list=PL1", True),
        ("https://www.youtube.com/watch?v=x&list=PL1", False),
        ("https://www.youtube.com/playlist", False),
        ("playlist de rock", False),
        ("http://[broken", False),
    ],
)
def test_is_playlist_url(query: str, expected: bool) -> None:
    assert is_playlist_url(query) is expected


async def test_fetch_suggestions() -> None:
    with patch(
        "bot.youtube_client.fetch_json", AsyncMock(return_value=["q", ["q1", "q2"]])
    ):
        assert await fetch_suggestions("q") == ["q1", "q2"]


@pytest.mark.parametrize(
    "outcome", [{"side_effect": TimeoutError()}, {"return_value": []}]
)
async def test_fetch_suggestions_failure(outcome: dict[str, Any]) -> None:
    with patch("bot.youtube_client.fetch_json", AsyncMock(**outcome)):
        assert await fetch_suggestions("q") == []


class TestListings:
    """Tests for search, playlists and related songs."""

    ENTRIES = [
        {
            "id": "one",
            "title": "One",
            "duration": 61.0,
            "uploader": "Channel",
            "thumbnails": [{"url": "small"}, {"url": "big"}],
        },
        {"id": "gone", "title": "[Private video]"},
        None,
        {"id": "live", "title": "Live", "duration": None},
    ]

    async def test_get_playlist(self) -> None:
        with patch("bot.youtube_client.yt_dlp.YoutubeDL") as ydl:
            ydl.return_value.extract_info.return_value = {"entries": self.ENTRIES}
            videos = await YouTubeClient().get_playlist("https://list", 30)

        assert ydl.call_args.args[0]["playlistend"] == 30
        assert videos == [
            {
                "title": "One",
                "url": "https://www.youtube.com/watch?v=one",
                "duration": 61,
                "thumbnail": "big",
                "uploader": "Channel",
            },
            {
                "title": "Live",
                "url": "https://www.youtube.com/watch?v=live",
                "duration": 0,
                "thumbnail": "",
                "uploader": "Unknown",
            },
        ]

    async def test_search_and_related_targets(self) -> None:
        with patch("bot.youtube_client.yt_dlp.YoutubeDL") as ydl:
            extract = ydl.return_value.extract_info
            extract.return_value = None
            client = YouTubeClient()
            assert await client.search("some song") == []
            assert await client.get_related("https://www.youtube.com/watch?v=abc") == []
            assert await client.get_related("https://example.com/") == []

        assert [call.args[0] for call in extract.call_args_list] == [
            "ytsearch5:some song",
            "https://www.youtube.com/watch?v=abc&list=RDabc",
        ]

    async def test_private_playlist(self) -> None:
        with patch("bot.youtube_client.yt_dlp.YoutubeDL") as ydl:
            ydl.return_value.extract_info.side_effect = DownloadError("private")
            with pytest.raises(YouTubeError):
                await YouTubeClient().get_playlist("https://list", 30)
