"""Shared fixtures and configuration for pytest.

This module provides common fixtures used across all test files.
"""

from __future__ import annotations

import logging
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest
from discord.ext import commands

from bot.queue_manager import Song


@pytest.fixture(scope="session", autouse=True)
def setup_test_logging() -> None:
    """Configure logging for tests without file handlers.

    This fixture runs once per test session and configures logging
    to only output to console (no file handlers) with reduced verbosity.
    """
    logging.basicConfig(
        level=logging.WARNING,  # Less verbose in tests
        format="%(name)s - %(levelname)s - %(message)s",
        handlers=[logging.StreamHandler()],
        force=True,  # Override any existing configuration
    )


@pytest.fixture
def mock_bot() -> MagicMock:
    """Create a mock Discord bot instance.

    Returns:
        Mock bot with common attributes configured
    """
    bot = MagicMock(spec=commands.Bot)
    bot.user = MagicMock(spec=discord.User)
    bot.user.id = 123456789
    bot.user.name = "TestBot"
    bot.guilds = []
    bot.loop = MagicMock()
    bot.change_presence = AsyncMock()
    bot.load_extension = AsyncMock()
    bot.add_cog = AsyncMock()
    return bot


@pytest.fixture
def mock_guild() -> MagicMock:
    """Create a mock Discord guild.

    Returns:
        Mock guild with common attributes
    """
    guild = MagicMock(spec=discord.Guild)
    guild.id = 987654321
    guild.name = "Test Guild"
    guild.voice_client = None
    return guild


@pytest.fixture
def mock_voice_channel() -> MagicMock:
    """Create a mock voice channel.

    Returns:
        Mock voice channel
    """
    channel = MagicMock(spec=discord.VoiceChannel)
    channel.id = 111222333
    channel.name = "Test Voice Channel"
    channel.members = []
    return channel


@pytest.fixture
def mock_voice_client() -> MagicMock:
    """Create a mock voice client.

    Returns:
        Mock voice client with playback methods
    """
    voice_client = MagicMock(spec=discord.VoiceClient)
    voice_client.is_playing = MagicMock(return_value=False)
    voice_client.is_paused = MagicMock(return_value=False)
    voice_client.is_connected = MagicMock(return_value=True)
    voice_client.play = MagicMock()
    voice_client.pause = MagicMock()
    voice_client.resume = MagicMock()
    voice_client.stop = MagicMock()
    voice_client.disconnect = AsyncMock()
    voice_client.channel = None
    return voice_client


@pytest.fixture
def mock_author(mock_voice_channel: MagicMock) -> MagicMock:
    """Create a mock message author (member).

    Args:
        mock_voice_channel: Voice channel fixture

    Returns:
        Mock member with voice state
    """
    author = MagicMock(spec=discord.Member)
    author.id = 555666777
    author.name = "TestUser"
    author.display_name = "TestUser"
    author.voice = MagicMock(spec=discord.VoiceState)
    author.voice.channel = mock_voice_channel
    return author


@pytest.fixture
def mock_ctx(
    mock_bot: MagicMock,
    mock_guild: MagicMock,
    mock_author: MagicMock,
) -> MagicMock:
    """Create a mock command context.

    Args:
        mock_bot: Bot fixture
        mock_guild: Guild fixture
        mock_author: Author fixture

    Returns:
        Mock context with all common attributes
    """
    ctx = MagicMock(spec=commands.Context)
    ctx.bot = mock_bot
    ctx.guild = mock_guild
    ctx.author = mock_author
    ctx.voice_client = None
    ctx.send = AsyncMock()
    ctx.interaction = None
    ctx.channel = MagicMock(spec=discord.TextChannel)
    ctx.send_help = AsyncMock()
    ctx.typing = MagicMock()
    ctx.typing.return_value.__aenter__ = AsyncMock()
    ctx.typing.return_value.__aexit__ = AsyncMock()
    ctx.command = MagicMock()
    ctx.command.name = "test_command"
    return ctx


@pytest.fixture
def sample_video_info() -> dict[str, Any]:
    """Create sample YouTube video info.

    Returns:
        Dictionary with video metadata
    """
    return {
        "title": "Test Song Title",
        "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "audio_url": "https://example.com/audio.m4a",
        "duration": 213,  # 3:33
        "thumbnail": "https://i.ytimg.com/vi/dQw4w9WgXcQ/maxresdefault.jpg",
        "uploader": "Test Channel",
    }


@pytest.fixture
def sample_ydl_data() -> dict[str, Any]:
    """Create sample yt-dlp extraction data.

    Returns:
        Dictionary with yt-dlp response format
    """
    return {
        "title": "Test Song Title",
        "webpage_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "url": "https://example.com/audio.m4a",
        "duration": 213,
        "thumbnail": "https://i.ytimg.com/vi/dQw4w9WgXcQ/maxresdefault.jpg",
        "uploader": "Test Channel",
        "id": "dQw4w9WgXcQ",
        "ext": "m4a",
    }


@pytest.fixture
def sample_ydl_search_data(sample_ydl_data: dict[str, Any]) -> dict[str, Any]:
    """Create sample yt-dlp search results.

    Args:
        sample_ydl_data: Video data fixture

    Returns:
        Dictionary with search results format
    """
    return {
        "entries": [sample_ydl_data],
        "_type": "playlist",
    }


@pytest.fixture
def sample_song() -> Song:
    """Create a sample song for testing.

    Returns:
        Sample song instance
    """
    return Song(
        title="Test Song",
        url="https://youtube.com/watch?v=test",
        audio_url="https://example.com/audio.m4a",
        duration=180,
        thumbnail="https://example.com/thumb.jpg",
        uploader="Test Channel",
        requester="TestUser#1234",
    )
