"""Tests for YouTube client integration.

This module tests the YouTubeClient class that wraps yt-dlp
for extracting video information from YouTube.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

import pytest

from bot.youtube_client import AUDIO_FORMATS, FFMPEG_OPTIONS, YDL_OPTIONS, YouTubeClient


class TestYouTubeClient:
    """Tests for YouTubeClient class."""

    @pytest.fixture
    def youtube_client(self) -> YouTubeClient:
        """Create a YouTubeClient instance for testing.

        Returns:
            YouTubeClient instance
        """
        return YouTubeClient()

    def test_youtube_client_initialization(self, youtube_client: YouTubeClient) -> None:
        """Test YouTubeClient initialization."""
        assert youtube_client._ydl is not None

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

        assert result is not None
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

        assert result is not None
        assert result["title"] == "Test Song Title"
        assert "youtube.com" in result["url"]

    @pytest.mark.asyncio
    async def test_extract_info_no_data(self, youtube_client: YouTubeClient) -> None:
        """Test extraction when yt-dlp returns None."""
        with patch.object(youtube_client._ydl, "extract_info", return_value=None):
            result = await youtube_client.extract_info("invalid query")

        assert result is None

    @pytest.mark.asyncio
    async def test_extract_info_empty_search_results(
        self, youtube_client: YouTubeClient
    ) -> None:
        """Test extraction when search returns no results."""
        empty_search = {"entries": [], "_type": "playlist"}

        with patch.object(
            youtube_client._ydl, "extract_info", return_value=empty_search
        ):
            result = await youtube_client.extract_info("nonexistent video")

        assert result is None

    @pytest.mark.asyncio
    async def test_extract_info_missing_fields(
        self, youtube_client: YouTubeClient
    ) -> None:
        """Test extraction with missing optional fields."""
        incomplete_data = {
            "title": "Test Video",
            "webpage_url": "https://youtube.com/watch?v=test",
            # Missing: url, duration, thumbnail, uploader
        }

        with patch.object(
            youtube_client._ydl, "extract_info", return_value=incomplete_data
        ):
            result = await youtube_client.extract_info("test query")

        assert result is not None
        assert result["title"] == "Test Video"
        assert result["url"] == "https://youtube.com/watch?v=test"
        # Should have defaults for missing fields
        assert result["audio_url"] == ""
        assert result["duration"] == 0
        assert result["thumbnail"] == ""
        assert result["uploader"] == "Unknown"

    @pytest.mark.asyncio
    async def test_extract_info_exception_handling(
        self, youtube_client: YouTubeClient
    ) -> None:
        """Test extraction handles exceptions gracefully."""
        with patch.object(
            youtube_client._ydl,
            "extract_info",
            side_effect=Exception("Network error"),
        ):
            result = await youtube_client.extract_info("test query")

        assert result is None

    @pytest.mark.asyncio
    async def test_extract_info_download_error(
        self, youtube_client: YouTubeClient
    ) -> None:
        """Test extraction handles yt-dlp DownloadError."""

        # Create a mock DownloadError
        class MockDownloadError(Exception):
            """Mock DownloadError for testing."""

            pass

        MockDownloadError.__name__ = "DownloadError"

        with patch.object(
            youtube_client._ydl,
            "extract_info",
            side_effect=MockDownloadError("Video unavailable"),
        ):
            result = await youtube_client.extract_info("unavailable video")

        assert result is None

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
            mock_extract.assert_called_once_with(query, download=False)

    def test_ydl_options_configuration(self) -> None:
        """Test that YDL_OPTIONS are configured correctly."""
        assert YDL_OPTIONS["format"] == AUDIO_FORMATS
        assert YDL_OPTIONS["noplaylist"] is True
        assert YDL_OPTIONS["quiet"] is True
        assert YDL_OPTIONS["no_warnings"] is True
        assert YDL_OPTIONS["default_search"] == "ytsearch"
        assert YDL_OPTIONS["extract_flat"] is False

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
