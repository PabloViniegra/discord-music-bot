"""Tests for music commands cog."""

from __future__ import annotations

import asyncio
import threading
from io import BytesIO
from unittest.mock import AsyncMock, MagicMock, patch

import discord
import pytest
from discord.errors import ConnectionClosed
from discord.ext import commands

from bot import messages as msg
from bot.audio_source import PlaybackSource
from bot.music_cog import MusicCog
from bot.queue_manager import MAX_QUEUE_SIZE, LoopMode, Song
from bot.youtube_client import AudioUnavailableError, SongNotFoundError, YouTubeError


@pytest.fixture
def mock_bot() -> MagicMock:
    """Create a mock bot instance.

    Returns:
        Mock bot instance
    """
    from discord.ext import commands

    bot = MagicMock(spec=commands.Bot)
    bot.loop = MagicMock()
    return bot


@pytest.fixture
def mock_guild() -> MagicMock:
    """Create a mock guild instance.

    Returns:
        Mock guild instance
    """
    guild = MagicMock(spec=discord.Guild)
    guild.id = 123456
    return guild


@pytest.fixture
def mock_author() -> MagicMock:
    """Create a mock author instance.

    Returns:
        Mock author instance
    """
    author = MagicMock(spec=discord.Member)
    author.voice = MagicMock()
    voice_channel = MagicMock(spec=discord.VoiceChannel)
    voice_channel.name = "Test Voice Channel"
    voice_channel.connect = AsyncMock()
    author.voice.channel = voice_channel
    return author


@pytest.fixture
def mock_voice_client(mock_author: MagicMock) -> MagicMock:
    """Create a mock voice client instance.

    Returns:
        Mock voice client instance
    """
    voice_client = MagicMock(spec=discord.VoiceClient)
    voice_client.is_playing = MagicMock(return_value=False)
    voice_client.is_paused = MagicMock(return_value=False)
    voice_client.channel = mock_author.voice.channel
    return voice_client


@pytest.fixture
def mock_ctx(
    mock_bot: MagicMock, mock_guild: MagicMock, mock_author: MagicMock
) -> MagicMock:
    """Create a mock command context.

    Args:
        mock_bot: Bot fixture
        mock_guild: Guild fixture
        mock_author: Author fixture

    Returns:
        Mock context instance
    """
    ctx = MagicMock(spec=commands.Context)
    ctx.bot = mock_bot
    ctx.guild = mock_guild
    ctx.author = mock_author
    ctx.voice_client = None
    ctx.send = AsyncMock()
    ctx.interaction = None
    ctx.channel = MagicMock(spec=discord.TextChannel)
    return ctx


@pytest.fixture
def sample_video_info() -> dict:
    """Create sample video info for testing.

    Returns:
        Sample video info dictionary
    """
    return {
        "title": "Test Song",
        "url": "https://youtube.com/watch?v=test",
        "audio_url": "https://example.com/audio.m4a",
        "duration": 180,
        "thumbnail": "https://example.com/thumb.jpg",
        "uploader": "Test Channel",
    }


@pytest.fixture
def music_cog(mock_bot: MagicMock) -> MusicCog:
    """Create a MusicCog instance for testing.

    Args:
        mock_bot: Bot fixture

    Returns:
        MusicCog instance
    """
    cog = MusicCog(mock_bot)
    # Ensure clean state for each test
    cog.queue_manager._queues = {}
    return cog


class TestMusicCogInitialization:
    """Tests for MusicCog initialization."""

    def test_music_cog_initialization(self, music_cog: MusicCog) -> None:
        """Test MusicCog initialization."""
        assert music_cog.bot is not None
        assert music_cog.queue_manager is not None
        assert music_cog.youtube_client is not None


class TestEnsureVoice:
    """Tests for _ensure_voice method."""

    @pytest.mark.asyncio
    async def test_ensure_voice_user_not_in_voice(
        self, music_cog: MusicCog, mock_ctx: MagicMock
    ) -> None:
        """Test _ensure_voice when user is not in voice channel."""
        mock_ctx.author.voice = None

        result = await music_cog._ensure_voice(mock_ctx)

        assert result is None
        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] in msg.ERROR_NOT_IN_VOICE

    @pytest.mark.asyncio
    async def test_ensure_voice_bot_already_connected_same_channel(
        self, music_cog: MusicCog, mock_ctx: MagicMock, mock_voice_client: MagicMock
    ) -> None:
        """Test _ensure_voice when bot is already in same channel."""
        mock_ctx.voice_client = mock_voice_client
        mock_voice_client.channel = mock_ctx.author.voice.channel

        result = await music_cog._ensure_voice(mock_ctx)

        assert result == mock_voice_client
        mock_ctx.send.assert_not_called()

    @pytest.mark.asyncio
    async def test_ensure_voice_bot_in_different_channel(
        self, music_cog: MusicCog, mock_ctx: MagicMock, mock_voice_client: MagicMock
    ) -> None:
        """Test _ensure_voice when bot is in a different channel."""
        other_channel = MagicMock(spec=discord.VoiceChannel)
        mock_ctx.voice_client = mock_voice_client
        mock_voice_client.channel = other_channel

        result = await music_cog._ensure_voice(mock_ctx)

        assert result is None
        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] == msg.ERROR_DIFFERENT_CHANNEL

    @pytest.mark.asyncio
    async def test_ensure_voice_connects_successfully(
        self, music_cog: MusicCog, mock_ctx: MagicMock, mock_voice_client: MagicMock
    ) -> None:
        """Test _ensure_voice connects successfully."""
        mock_ctx.voice_client = None
        mock_author = MagicMock(spec=discord.Member)
        mock_author.voice.channel = MagicMock(spec=discord.VoiceChannel)
        mock_author.voice.channel.connect = AsyncMock(return_value=mock_voice_client)
        mock_ctx.author = mock_author

        result = await music_cog._ensure_voice(mock_ctx)

        assert result == mock_voice_client
        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] in msg.CONNECTED_VOICE

    @pytest.mark.asyncio
    async def test_ensure_voice_handles_4017_e2ee_required(
        self, music_cog: MusicCog, mock_ctx: MagicMock
    ) -> None:
        """Test _ensure_voice handles voice close code 4017 with friendly message."""
        mock_ctx.voice_client = None

        mock_author = MagicMock(spec=discord.Member)
        mock_author.voice = MagicMock()
        mock_author.voice.channel = MagicMock(spec=discord.VoiceChannel)

        ws = MagicMock()
        ws.close_code = 4017
        close_error = ConnectionClosed(ws, shard_id=None, code=4017)
        mock_author.voice.channel.connect = AsyncMock(side_effect=close_error)
        mock_ctx.author = mock_author

        result = await music_cog._ensure_voice(mock_ctx)

        assert result is None
        mock_ctx.send.assert_called_once()
        sent_message = str(mock_ctx.send.call_args).lower()
        assert "e2ee" in sent_message or "dave" in sent_message
        mock_author.voice.channel.connect.assert_awaited_once_with(
            reconnect=False, timeout=30.0
        )

    @pytest.mark.asyncio
    async def test_ensure_voice_survives_user_leaving_during_connect(
        self, music_cog: MusicCog, mock_ctx: MagicMock, mock_voice_client: MagicMock
    ) -> None:
        """Test _ensure_voice does not crash if author voice changes mid-connect."""
        mock_ctx.voice_client = None

        mock_author = MagicMock(spec=discord.Member)
        voice_state = MagicMock()
        voice_channel = MagicMock(spec=discord.VoiceChannel)

        async def connect_and_clear_voice(*args, **kwargs):
            del args, kwargs
            mock_author.voice = None
            return mock_voice_client

        voice_channel.connect = AsyncMock(side_effect=connect_and_clear_voice)
        voice_state.channel = voice_channel
        mock_author.voice = voice_state
        mock_ctx.author = mock_author

        result = await music_cog._ensure_voice(mock_ctx)

        assert result == mock_voice_client
        mock_ctx.send.assert_called_once()


class TestPauseCommand:
    """Tests for pause command."""

    @pytest.mark.asyncio
    async def test_pause_no_voice_client(
        self, music_cog: MusicCog, mock_ctx: MagicMock
    ) -> None:
        """Test pause when bot is not connected."""
        mock_ctx.voice_client = None

        await music_cog.pause.callback(music_cog, mock_ctx)

        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] == msg.ERROR_BOT_NOT_IN_VOICE

    @pytest.mark.asyncio
    async def test_pause_already_paused(
        self, music_cog: MusicCog, mock_ctx: MagicMock, mock_voice_client: MagicMock
    ) -> None:
        """Test pause when already paused."""
        mock_ctx.voice_client = mock_voice_client
        mock_voice_client.is_paused = MagicMock(return_value=True)

        await music_cog.pause.callback(music_cog, mock_ctx)

        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] == msg.ERROR_ALREADY_PAUSED

    @pytest.mark.asyncio
    async def test_pause_nothing_playing(
        self, music_cog: MusicCog, mock_ctx: MagicMock, mock_voice_client: MagicMock
    ) -> None:
        """Test pause when nothing is playing."""
        mock_ctx.voice_client = mock_voice_client
        mock_voice_client.is_paused = MagicMock(return_value=False)
        mock_voice_client.is_playing = MagicMock(return_value=False)

        await music_cog.pause.callback(music_cog, mock_ctx)

        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] in msg.ERROR_NOTHING_PLAYING

    @pytest.mark.asyncio
    async def test_pause_success(
        self, music_cog: MusicCog, mock_ctx: MagicMock, mock_voice_client: MagicMock
    ) -> None:
        """Test successful pause."""
        mock_ctx.voice_client = mock_voice_client
        mock_voice_client.is_paused = MagicMock(return_value=False)
        mock_voice_client.is_playing = MagicMock(return_value=True)

        await music_cog.pause.callback(music_cog, mock_ctx)

        mock_voice_client.pause.assert_called_once()
        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] in msg.PAUSED


class TestResumeCommand:
    """Tests for resume command."""

    @pytest.mark.asyncio
    async def test_resume_no_voice_client(
        self, music_cog: MusicCog, mock_ctx: MagicMock
    ) -> None:
        """Test resume when bot is not connected."""
        mock_ctx.voice_client = None

        await music_cog.resume.callback(music_cog, mock_ctx)

        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] == msg.ERROR_BOT_NOT_IN_VOICE

    @pytest.mark.asyncio
    async def test_resume_not_paused(
        self, music_cog: MusicCog, mock_ctx: MagicMock, mock_voice_client: MagicMock
    ) -> None:
        """Test resume when not paused."""
        mock_ctx.voice_client = mock_voice_client
        mock_voice_client.is_paused = MagicMock(return_value=False)

        await music_cog.resume.callback(music_cog, mock_ctx)

        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] == msg.ERROR_NOT_PAUSED

    @pytest.mark.asyncio
    async def test_resume_success(
        self, music_cog: MusicCog, mock_ctx: MagicMock, mock_voice_client: MagicMock
    ) -> None:
        """Test successful resume."""
        mock_ctx.voice_client = mock_voice_client
        mock_voice_client.is_paused = MagicMock(return_value=True)

        await music_cog.resume.callback(music_cog, mock_ctx)

        mock_voice_client.resume.assert_called_once()
        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] in msg.RESUMED


class TestSkipCommand:
    """Tests for skip command."""

    @pytest.mark.asyncio
    async def test_skip_no_voice_client(
        self, music_cog: MusicCog, mock_ctx: MagicMock
    ) -> None:
        """Test skip when bot is not connected."""
        mock_ctx.voice_client = None

        await music_cog.skip.callback(music_cog, mock_ctx)

        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] == msg.ERROR_BOT_NOT_IN_VOICE

    @pytest.mark.asyncio
    async def test_skip_nothing_playing(
        self, music_cog: MusicCog, mock_ctx: MagicMock, mock_voice_client: MagicMock
    ) -> None:
        """Test skip when nothing is playing."""
        mock_ctx.voice_client = mock_voice_client
        mock_voice_client.is_paused = MagicMock(return_value=False)
        mock_voice_client.is_playing = MagicMock(return_value=False)

        await music_cog.skip.callback(music_cog, mock_ctx)

        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] in msg.ERROR_NOTHING_PLAYING

    @pytest.mark.asyncio
    async def test_skip_success(
        self, music_cog: MusicCog, mock_ctx: MagicMock, mock_voice_client: MagicMock
    ) -> None:
        """Test successful skip."""
        mock_ctx.voice_client = mock_voice_client
        mock_voice_client.is_paused = MagicMock(return_value=False)
        mock_voice_client.is_playing = MagicMock(return_value=True)

        await music_cog.skip.callback(music_cog, mock_ctx)

        mock_voice_client.stop.assert_called_once()
        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] in msg.SKIPPED


class TestStopCommand:
    """Tests for stop command."""

    @pytest.mark.asyncio
    async def test_stop_no_voice_client(
        self, music_cog: MusicCog, mock_ctx: MagicMock
    ) -> None:
        """Test stop when bot is not connected."""
        mock_ctx.voice_client = None

        await music_cog.stop.callback(music_cog, mock_ctx)

        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] == msg.ERROR_BOT_NOT_IN_VOICE

    @pytest.mark.asyncio
    async def test_stop_success(
        self, music_cog: MusicCog, mock_ctx: MagicMock, mock_voice_client: MagicMock
    ) -> None:
        """Test successful stop."""
        mock_ctx.voice_client = mock_voice_client
        mock_voice_client.is_paused = MagicMock(return_value=True)

        await music_cog.stop.callback(music_cog, mock_ctx)

        mock_voice_client.stop.assert_called_once()
        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] in msg.STOPPED


class TestStopCommandClearsQueue:
    """Tests for stop command clearing queue."""

    @pytest.mark.asyncio
    async def test_stop_clears_queue(
        self,
        music_cog: MusicCog,
        mock_ctx: MagicMock,
        mock_voice_client: MagicMock,
        sample_song: Song,
    ) -> None:
        """Test stop clears the queue."""
        mock_ctx.voice_client = mock_voice_client
        mock_voice_client.is_playing = MagicMock(return_value=True)

        # Add song to queue
        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        queue.add(sample_song)
        queue.last_played = sample_song

        await music_cog.stop.callback(music_cog, mock_ctx)

        # Queue should be empty
        assert queue.is_empty is True
        assert queue.last_played is sample_song


class TestQueueCommand:
    """Tests for queue command."""

    @pytest.mark.asyncio
    async def test_queue_empty(self, music_cog: MusicCog, mock_ctx: MagicMock) -> None:
        """Test queue when empty."""
        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        # Ensure queue is empty
        queue._queue.clear()

        await music_cog.queue.callback(music_cog, mock_ctx)

        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] in msg.QUEUE_EMPTY

    @pytest.mark.asyncio
    async def test_queue_with_current_song(
        self, music_cog: MusicCog, mock_ctx: MagicMock, sample_song: Song
    ) -> None:
        """Test queue with current song."""
        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        queue.add(sample_song)

        await music_cog.queue.callback(music_cog, mock_ctx)

        mock_ctx.send.assert_called_once()
        # Verify embed was sent
        call_args = mock_ctx.send.call_args
        assert "embed" in call_args[1]


class TestNowPlayingCommand:
    """Tests for nowplaying command."""

    @pytest.mark.asyncio
    async def test_nowplaying_nothing_playing(
        self, music_cog: MusicCog, mock_ctx: MagicMock
    ) -> None:
        """Test nowplaying when nothing is playing."""
        # No current song

        await music_cog.nowplaying.callback(music_cog, mock_ctx)

        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] in msg.ERROR_NOTHING_PLAYING

    @pytest.mark.asyncio
    async def test_nowplaying_with_song(
        self, music_cog: MusicCog, mock_ctx: MagicMock, sample_song: Song
    ) -> None:
        """Test nowplaying with song playing."""
        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        queue.add(sample_song)
        queue.next()  # Set as current

        await music_cog.nowplaying.callback(music_cog, mock_ctx)

        mock_ctx.send.assert_called_once()
        call_args = mock_ctx.send.call_args
        assert "embed" in call_args[1]


class TestDisconnectCommand:
    """Tests for disconnect command."""

    @pytest.mark.asyncio
    async def test_disconnect_not_connected(
        self, music_cog: MusicCog, mock_ctx: MagicMock
    ) -> None:
        """Test disconnect when bot is not connected."""
        mock_ctx.voice_client = None

        await music_cog.disconnect.callback(music_cog, mock_ctx)

        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] == msg.ERROR_BOT_NOT_IN_VOICE

    @pytest.mark.asyncio
    async def test_disconnect_success(
        self,
        music_cog: MusicCog,
        mock_ctx: MagicMock,
        mock_voice_client: MagicMock,
        sample_song: Song,
    ) -> None:
        """Test successful disconnect."""
        mock_ctx.voice_client = mock_voice_client

        # Add song to queue
        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        queue.add(sample_song)

        await music_cog.disconnect.callback(music_cog, mock_ctx)

        mock_voice_client.disconnect.assert_called_once_with(force=False)
        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] in msg.DISCONNECTED

    @pytest.mark.asyncio
    async def test_disconnect_clears_queue(
        self,
        music_cog: MusicCog,
        mock_ctx: MagicMock,
        mock_voice_client: MagicMock,
        sample_song: Song,
    ) -> None:
        """Test disconnect clears the queue."""
        mock_ctx.voice_client = mock_voice_client

        # Add song to queue
        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        queue.add(sample_song)

        await music_cog.disconnect.callback(music_cog, mock_ctx)

        # Queue should be empty
        assert queue.is_empty is True


class TestPlayCommand:
    """Tests for play command."""

    @pytest.mark.asyncio
    async def test_play_user_not_in_voice(
        self, music_cog: MusicCog, mock_ctx: MagicMock
    ) -> None:
        """Test play when user is not in voice channel."""
        mock_ctx.author.voice = None

        await music_cog.play.callback(music_cog, mock_ctx, query="test song")

        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] in msg.ERROR_NOT_IN_VOICE

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("error", "expected_messages"),
        [
            (SongNotFoundError("No results"), msg.ERROR_VIDEO_NOT_FOUND),
            (
                AudioUnavailableError("Requested format is not available"),
                [msg.ERROR_AUDIO_UNAVAILABLE],
            ),
            (YouTubeError("Unexpected error"), [msg.ERROR_UNEXPECTED]),
        ],
        ids=["not_found", "audio_unavailable", "unexpected"],
    )
    async def test_play_extraction_error(
        self,
        music_cog: MusicCog,
        mock_ctx: MagicMock,
        mock_voice_client: MagicMock,
        error: YouTubeError,
        expected_messages: list[str],
    ) -> None:
        """Each extraction failure gets its own message and queues nothing."""
        music_cog._ensure_voice = AsyncMock(return_value=mock_voice_client)
        music_cog.youtube_client.extract_info = AsyncMock(side_effect=error)

        await music_cog.play.callback(music_cog, mock_ctx, query="some query")

        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] in expected_messages
        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        assert queue.size == 0

    @pytest.mark.asyncio
    async def test_play_success_first_song(
        self,
        music_cog: MusicCog,
        mock_ctx: MagicMock,
        mock_voice_client: MagicMock,
        sample_video_info: dict,
    ) -> None:
        """Test successful play when queue is empty."""
        mock_ctx.voice_client = mock_voice_client
        mock_voice_client.is_playing.return_value = False
        mock_voice_client.is_paused.return_value = False
        music_cog.youtube_client.extract_info = AsyncMock(
            return_value=sample_video_info
        )

        # Mock _ensure_voice to return voice client
        music_cog._ensure_voice = AsyncMock(return_value=mock_voice_client)

        with patch("bot.music_cog.asyncio.run_coroutine_threadsafe") as mock_run:
            await music_cog.play.callback(music_cog, mock_ctx, query="test song")

        # Should add song to queue and start playing (queue becomes empty)
        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        assert queue.size == 0
        assert mock_run.call_count == 1

    @pytest.mark.asyncio
    async def test_play_success_adds_to_queue(
        self,
        music_cog: MusicCog,
        mock_ctx: MagicMock,
        mock_voice_client: MagicMock,
        sample_video_info: dict,
    ) -> None:
        """Test play adds song to queue when already playing."""
        mock_ctx.voice_client = mock_voice_client
        mock_voice_client.is_playing.return_value = True
        music_cog.youtube_client.extract_info = AsyncMock(
            return_value=sample_video_info
        )

        # Mock _ensure_voice to return voice client
        music_cog._ensure_voice = AsyncMock(return_value=mock_voice_client)

        await music_cog.play.callback(music_cog, mock_ctx, query="test song")

        # Should add song to queue
        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        assert queue.size == 1

        # Should send queued message with embed
        assert mock_ctx.send.call_count >= 1
        call_args = mock_ctx.send.call_args_list[-1]
        assert "embed" in call_args[1]


class TestLoopCommand:
    """Tests for loop command."""

    @pytest.mark.asyncio
    async def test_loop_enable(self, music_cog: MusicCog, mock_ctx: MagicMock) -> None:
        """Test loop command to enable loop."""
        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        # Add a song and make it current
        from bot.queue_manager import Song as SongClass

        test_song = SongClass(
            title="Test Song",
            url="https://youtube.com/test",
            audio_url="https://example.com/audio.m4a",
            duration=180,
            thumbnail="https://example.com/thumb.jpg",
            uploader="Test Channel",
            requester="TestUser#1234",
        )
        queue.add(test_song)
        queue.next()

        await music_cog.loop.callback(music_cog, mock_ctx)

        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] == msg.LOOP_ENABLED

    @pytest.mark.asyncio
    async def test_loop_disable(self, music_cog: MusicCog, mock_ctx: MagicMock) -> None:
        """Confirm that disabling the loop with an empty queue just reports its state."""
        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        queue.toggle_loop()

        await music_cog.loop.callback(music_cog, mock_ctx)

        assert queue.loop is LoopMode.OFF
        mock_ctx.send.assert_awaited_once_with("Bucle desactivado.")


class TestRepeatCommand:
    @pytest.mark.asyncio
    async def test_repeat_after_queue_finishes(
        self,
        music_cog: MusicCog,
        mock_ctx: MagicMock,
        mock_voice_client: MagicMock,
        sample_song: Song,
    ) -> None:
        mock_ctx.voice_client = mock_voice_client
        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        queue.add(sample_song)
        assert queue.next() is sample_song
        music_cog.youtube_client.get_fresh_stream_url = AsyncMock(return_value=None)
        frame = b"\x01\x00" * 1920
        with (
            patch("bot.music_cog.discord.opus.is_loaded", return_value=True),
            patch(
                "bot.audio_source.discord.FFmpegPCMAudio",
                side_effect=lambda *args, **kwargs: discord.PCMAudio(BytesIO(frame)),
            ),
        ):
            await music_cog._play_song_async(mock_ctx, sample_song)
            assert queue.last_played is None
            source = mock_voice_client.play.call_args.args[0]
            assert await asyncio.to_thread(source.read) == frame
            assert queue.last_played is sample_song
            mock_voice_client.play.call_args.kwargs["after"](None)
            await asyncio.sleep(0)
            assert queue.current is None

            with patch("bot.music_cog.asyncio.run_coroutine_threadsafe") as schedule:
                await music_cog.repeat.callback(music_cog, mock_ctx)
                schedule.assert_called_once()
                await schedule.call_args.args[0]

        assert mock_voice_client.play.call_count == 2
        assert queue.current is not None
        assert queue.current.url == sample_song.url
        assert queue.current.requester == str(mock_ctx.author)
        assert queue.is_empty
        assert queue.loop is LoopMode.OFF

    @pytest.mark.asyncio
    async def test_empty_audio_keeps_previously_played_song(
        self,
        music_cog: MusicCog,
        mock_ctx: MagicMock,
        mock_voice_client: MagicMock,
        sample_song: Song,
    ) -> None:
        mock_ctx.voice_client = mock_voice_client
        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        queue.last_played = sample_song
        unavailable = Song("Unavailable", "watch-url", "audio-url", 60, "", "", "User")
        music_cog.youtube_client.get_fresh_stream_url = AsyncMock(return_value=None)

        with (
            patch("bot.music_cog.discord.opus.is_loaded", return_value=True),
            patch(
                "bot.audio_source.discord.FFmpegPCMAudio",
                return_value=discord.PCMAudio(BytesIO()),
            ),
        ):
            await music_cog._play_song_async(mock_ctx, unavailable)

        source = mock_voice_client.play.call_args.args[0]
        assert await asyncio.to_thread(source.read) == b""
        mock_voice_client.play.call_args.kwargs["after"](None)
        assert queue.last_played is sample_song

    @pytest.mark.asyncio
    @pytest.mark.parametrize("paused", [False, True])
    async def test_repeat_queues_after_upcoming_songs(
        self,
        music_cog: MusicCog,
        mock_ctx: MagicMock,
        mock_voice_client: MagicMock,
        sample_song: Song,
        paused: bool,
    ) -> None:
        mock_ctx.voice_client = mock_voice_client
        mock_voice_client.is_playing.return_value = not paused
        mock_voice_client.is_paused.return_value = paused
        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        queue.last_played = sample_song
        upcoming = Song("Next", "url", "", 0, "", "", "Someone else")
        queue.add(upcoming)

        await music_cog.repeat.callback(music_cog, mock_ctx)

        first, replay = queue.get_upcoming()
        assert first is upcoming
        assert replay.url == sample_song.url
        assert replay is not sample_song
        mock_voice_client.stop.assert_not_called()
        mock_voice_client.play.assert_not_called()

    @pytest.mark.asyncio
    async def test_repeat_without_history(
        self, music_cog: MusicCog, mock_ctx: MagicMock, sample_song: Song
    ) -> None:
        music_cog.queue_manager.get_queue(
            mock_ctx.guild.id + 1
        ).last_played = sample_song
        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        queue.add(sample_song)
        assert queue.next() is sample_song

        await music_cog.repeat.callback(music_cog, mock_ctx)

        mock_ctx.send.assert_awaited_once_with(msg.ERROR_NO_LAST_PLAYED)
        mock_ctx.author.voice.channel.connect.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_repeat_from_another_voice_channel(
        self,
        music_cog: MusicCog,
        mock_ctx: MagicMock,
        mock_voice_client: MagicMock,
        sample_song: Song,
    ) -> None:
        mock_ctx.voice_client = mock_voice_client
        mock_voice_client.channel = MagicMock(spec=discord.VoiceChannel)
        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        queue.last_played = sample_song

        await music_cog.repeat.callback(music_cog, mock_ctx)

        assert mock_ctx.send.call_args.args[0] == msg.ERROR_DIFFERENT_CHANNEL
        assert queue.is_empty


class TestShuffleCommand:
    """Tests for shuffle command."""

    @pytest.mark.asyncio
    async def test_shuffle_success(
        self, music_cog: MusicCog, mock_ctx: MagicMock
    ) -> None:
        """Test shuffle command with songs in queue."""
        from bot.queue_manager import Song as SongClass

        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        # Add multiple songs
        for i in range(3):
            song = SongClass(
                title=f"Song {i}",
                url=f"https://youtube.com/test{i}",
                audio_url=f"https://example.com/audio{i}.m4a",
                duration=180,
                thumbnail="https://example.com/thumb.jpg",
                uploader="Test Channel",
                requester="TestUser#1234",
            )
            queue.add(song)

        await music_cog.shuffle.callback(music_cog, mock_ctx)

        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] in msg.SHUFFLE_DONE

    @pytest.mark.asyncio
    async def test_shuffle_empty_queue(
        self, music_cog: MusicCog, mock_ctx: MagicMock
    ) -> None:
        """Test shuffle command with empty queue."""
        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        # Ensure queue is empty
        queue._queue.clear()

        await music_cog.shuffle.callback(music_cog, mock_ctx)

        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] == msg.ERROR_QUEUE_EMPTY


class TestClearCommand:
    """Tests for clear command."""

    @pytest.mark.asyncio
    async def test_clear_success(
        self, music_cog: MusicCog, mock_ctx: MagicMock
    ) -> None:
        """Test clear command with songs in queue."""
        from bot.queue_manager import Song as SongClass

        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        # Add multiple songs
        for i in range(3):
            song = SongClass(
                title=f"Song {i}",
                url=f"https://youtube.com/test{i}",
                audio_url=f"https://example.com/audio{i}.m4a",
                duration=180,
                thumbnail="https://example.com/thumb.jpg",
                uploader="Test Channel",
                requester="TestUser#1234",
            )
            queue.add(song)

        assert queue.size == 3

        await music_cog.clear.callback(music_cog, mock_ctx)

        mock_ctx.send.assert_called_once()
        sent_message = mock_ctx.send.call_args.args[0]
        assert sent_message.startswith(msg.QUEUE_CLEARED)
        assert "(3 canciones eliminadas)" in sent_message

        # Verify queue is empty
        assert queue.is_empty is True

    @pytest.mark.asyncio
    async def test_clear_empty_queue(
        self, music_cog: MusicCog, mock_ctx: MagicMock
    ) -> None:
        """Test clear command with empty queue."""
        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        # Ensure queue is empty
        queue._queue.clear()

        await music_cog.clear.callback(music_cog, mock_ctx)

        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] == msg.ERROR_QUEUE_EMPTY


class TestRemoveCommand:
    """Tests for remove command."""

    @pytest.mark.asyncio
    async def test_remove_success(
        self, music_cog: MusicCog, mock_ctx: MagicMock
    ) -> None:
        """Test remove command removing song at specific index."""
        from bot.queue_manager import Song as SongClass

        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        # Add multiple songs
        for i in range(3):
            song = SongClass(
                title=f"Song {i}",
                url=f"https://youtube.com/test{i}",
                audio_url=f"https://example.com/audio{i}.m4a",
                duration=180,
                thumbnail="https://example.com/thumb.jpg",
                uploader="Test Channel",
                requester="TestUser#1234",
            )
            queue.add(song)

        assert queue.size == 3

        # Remove song at index 1 (second song)
        await music_cog.remove.callback(music_cog, mock_ctx, index=2)

        mock_ctx.send.assert_called_once()
        sent_message = mock_ctx.send.call_args.args[0]
        assert sent_message.startswith(msg.SONG_REMOVED)
        assert "Song 1" in sent_message

        # Verify queue size reduced
        assert queue.size == 2

    @pytest.mark.asyncio
    async def test_remove_invalid_index(
        self, music_cog: MusicCog, mock_ctx: MagicMock
    ) -> None:
        """Test remove command with invalid index."""
        # Try to remove with invalid index
        await music_cog.remove.callback(music_cog, mock_ctx, index=99)

        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] == msg.ERROR_QUEUE_EMPTY

    @pytest.mark.asyncio
    async def test_remove_empty_queue(
        self, music_cog: MusicCog, mock_ctx: MagicMock
    ) -> None:
        """Test remove command with empty queue."""
        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        # Ensure queue is empty
        queue._queue.clear()

        await music_cog.remove.callback(music_cog, mock_ctx, index=1)

        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] == msg.ERROR_QUEUE_EMPTY


class TestSpeedCommand:
    """Tests for speed command."""

    @pytest.mark.asyncio
    async def test_speed_valid(
        self, music_cog: MusicCog, mock_ctx: MagicMock, mock_voice_client: MagicMock
    ) -> None:
        """Test speed command with valid value."""
        mock_ctx.voice_client = mock_voice_client
        mock_voice_client.is_playing = MagicMock(return_value=True)

        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        current_song = Song(
            title="Current Song",
            url="https://youtube.com/watch?v=current",
            audio_url="https://example.com/current.m4a",
            duration=200,
            thumbnail="",
            uploader="Uploader",
            requester="Requester",
        )
        queue._current = current_song

        await music_cog.speed.callback(music_cog, mock_ctx, speed_value=1.5)

        mock_ctx.send.assert_called_once()
        sent_message = str(mock_ctx.send.call_args)
        # Verify speed change message
        assert "1.5" in sent_message

        # Verify speed was saved
        assert music_cog.playback_speeds[mock_ctx.guild.id] == 1.5
        mock_voice_client.stop.assert_called_once()
        assert music_cog._pending_restarts[mock_ctx.guild.id] == (
            current_song,
            0.0,
        )

    @pytest.mark.asyncio
    async def test_speed_valid_without_current_song_does_not_stop(
        self, music_cog: MusicCog, mock_ctx: MagicMock, mock_voice_client: MagicMock
    ) -> None:
        """Do not stop playback when queue has no current song."""
        mock_ctx.voice_client = mock_voice_client
        mock_voice_client.is_playing = MagicMock(return_value=True)

        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        queue._current = None

        await music_cog.speed.callback(music_cog, mock_ctx, speed_value=1.25)

        mock_voice_client.stop.assert_not_called()

    @pytest.mark.asyncio
    async def test_speed_invalid_too_low(
        self, music_cog: MusicCog, mock_ctx: MagicMock
    ) -> None:
        """Test speed command with value too low."""
        mock_ctx.voice_client = None

        await music_cog.speed.callback(music_cog, mock_ctx, speed_value=0.1)

        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] == msg.ERROR_INVALID_SPEED

    @pytest.mark.asyncio
    async def test_speed_invalid_too_high(
        self, music_cog: MusicCog, mock_ctx: MagicMock
    ) -> None:
        """Test speed command with value too high."""
        mock_ctx.voice_client = None

        await music_cog.speed.callback(music_cog, mock_ctx, speed_value=3.0)

        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] == msg.ERROR_INVALID_SPEED


class TestVolumeCommand:
    """Tests for volume command."""

    @pytest.mark.asyncio
    async def test_volume_valid(
        self, music_cog: MusicCog, mock_ctx: MagicMock, mock_voice_client: MagicMock
    ) -> None:
        """Test volume command with valid value."""
        mock_ctx.voice_client = mock_voice_client
        mock_voice_client.is_playing = MagicMock(return_value=True)
        # Mock source to test volume application
        mock_source = MagicMock(spec=discord.PCMVolumeTransformer)
        mock_voice_client.source = mock_source

        await music_cog.volume.callback(music_cog, mock_ctx, volume_value=150)

        mock_ctx.send.assert_called_once()
        sent_message = str(mock_ctx.send.call_args)
        # Verify volume change message
        assert "150" in sent_message

        # Verify volume was saved
        assert music_cog.volumes[mock_ctx.guild.id] == 150

    @pytest.mark.asyncio
    async def test_volume_invalid_too_low(
        self, music_cog: MusicCog, mock_ctx: MagicMock
    ) -> None:
        """Test volume command with value too low."""
        mock_ctx.voice_client = None

        await music_cog.volume.callback(music_cog, mock_ctx, volume_value=-10)

        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] == msg.ERROR_INVALID_VOLUME

    @pytest.mark.asyncio
    async def test_volume_invalid_too_high(
        self, music_cog: MusicCog, mock_ctx: MagicMock
    ) -> None:
        """Test volume command with value too high."""
        mock_ctx.voice_client = None

        await music_cog.volume.callback(music_cog, mock_ctx, volume_value=250)

        mock_ctx.send.assert_called_once()
        assert mock_ctx.send.call_args.args[0] == msg.ERROR_INVALID_VOLUME


class TestPlayNextMethod:
    """Tests for _play_next method."""

    def test_play_next_no_voice_client(
        self, music_cog: MusicCog, mock_ctx: MagicMock
    ) -> None:
        """Test _play_next when voice client is None."""
        mock_ctx.voice_client = None

        music_cog._play_next(mock_ctx)

        # Should return early without error

    def test_play_next_no_guild(
        self, music_cog: MusicCog, mock_ctx: MagicMock, mock_voice_client: MagicMock
    ) -> None:
        """Test _play_next when guild is None."""
        mock_ctx.voice_client = mock_voice_client
        mock_ctx.guild = None

        music_cog._play_next(mock_ctx)

        # Should return early without error

    def test_play_next_empty_queue(
        self, music_cog: MusicCog, mock_ctx: MagicMock, mock_voice_client: MagicMock
    ) -> None:
        """Test _play_next when queue is empty."""
        mock_ctx.voice_client = mock_voice_client

        music_cog._play_next(mock_ctx)

        # Should not start playback
        mock_voice_client.play.assert_not_called()

    def test_play_next_success(
        self,
        music_cog: MusicCog,
        mock_ctx: MagicMock,
        mock_voice_client: MagicMock,
        sample_song: Song,
    ) -> None:
        """Test _play_next schedules async playback for next song."""

        mock_ctx.voice_client = mock_voice_client
        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        queue.add(sample_song)

        with patch("bot.music_cog.asyncio.run_coroutine_threadsafe") as mock_run:
            music_cog._play_next(mock_ctx)

            # Should schedule async playback once
            mock_run.assert_called_once()
            # Should set current song
            assert queue.current == sample_song


class TestAfterPlayMethod:
    """Tests for _after_play callback."""

    def test_after_play_no_error(
        self, music_cog: MusicCog, mock_ctx: MagicMock
    ) -> None:
        """Test _after_play with no error."""
        music_cog._play_next = MagicMock()

        music_cog._after_play(mock_ctx, None)

        # Should call _play_next
        music_cog._play_next.assert_called_once()

    def test_after_play_with_error(
        self, music_cog: MusicCog, mock_ctx: MagicMock
    ) -> None:
        """Test _after_play with playback error."""
        music_cog._play_next = MagicMock()

        music_cog._after_play(mock_ctx, Exception("Test error"))

        # Should still call _play_next
        music_cog._play_next.assert_called_once()

    def test_after_play_restarts_pending_speed_song(
        self, music_cog: MusicCog, mock_ctx: MagicMock
    ) -> None:
        """If speed restart is pending, replay same song instead of next queue song."""
        song = Song(
            title="Replay Song",
            url="https://youtube.com/watch?v=replay",
            audio_url="https://example.com/replay.m4a",
            duration=180,
            thumbnail="",
            uploader="Uploader",
            requester="Requester",
        )
        music_cog._pending_restarts[mock_ctx.guild.id] = (song, 0.0)
        music_cog._play_next = MagicMock()

        with patch("bot.music_cog.asyncio.run_coroutine_threadsafe") as mock_run:
            music_cog._after_play(mock_ctx, None)

            mock_run.assert_called_once()
            music_cog._play_next.assert_not_called()
            assert mock_ctx.guild.id not in music_cog._pending_restarts


class TestPlaySongAsync:
    """Tests for _play_song_async playback flow."""

    @pytest.mark.asyncio
    async def test_play_song_async_opus_not_loaded(
        self,
        music_cog: MusicCog,
        mock_ctx: MagicMock,
        mock_voice_client: MagicMock,
        sample_song: Song,
    ) -> None:
        """Notify user and abort when Opus is not loaded."""
        mock_ctx.voice_client = mock_voice_client

        with patch("bot.music_cog.discord.opus.is_loaded", return_value=False):
            await music_cog._play_song_async(mock_ctx, sample_song)

        mock_ctx.send.assert_awaited_once()
        assert "Opus" in mock_ctx.send.call_args.args[0]
        mock_voice_client.play.assert_not_called()

    @pytest.mark.asyncio
    async def test_play_song_async_no_voice_client(
        self, music_cog: MusicCog, mock_ctx: MagicMock, sample_song: Song
    ) -> None:
        """Return early when voice client is missing."""
        mock_ctx.voice_client = None

        with patch("bot.music_cog.discord.opus.is_loaded", return_value=True):
            await music_cog._play_song_async(mock_ctx, sample_song)

        mock_ctx.send.assert_not_called()

    @pytest.mark.asyncio
    async def test_play_song_async_audio_source_none_skips_to_next(
        self,
        music_cog: MusicCog,
        mock_ctx: MagicMock,
        mock_voice_client: MagicMock,
        sample_song: Song,
    ) -> None:
        """Send error and trigger next song when source creation fails."""
        mock_ctx.voice_client = mock_voice_client
        music_cog._build_audio_source = AsyncMock(return_value=None)
        music_cog._play_next = MagicMock()

        with patch("bot.music_cog.discord.opus.is_loaded", return_value=True):
            await music_cog._play_song_async(mock_ctx, sample_song)

        mock_ctx.send.assert_awaited_once()
        assert "No pude preparar el audio" in mock_ctx.send.call_args.args[0]
        music_cog._play_next.assert_called_once_with(mock_ctx)

    @pytest.mark.asyncio
    async def test_play_song_async_success_with_speed_and_volume(
        self,
        music_cog: MusicCog,
        mock_ctx: MagicMock,
        mock_voice_client: MagicMock,
        sample_song: Song,
    ) -> None:
        """Play audio source and send Now Playing embed with non-default speed/volume."""
        mock_ctx.voice_client = mock_voice_client
        music_cog.playback_speeds[mock_ctx.guild.id] = 1.5
        music_cog.volumes[mock_ctx.guild.id] = 80
        music_cog.youtube_client.get_fresh_stream_url = AsyncMock(return_value=None)

        with (
            patch("bot.music_cog.discord.opus.is_loaded", return_value=True),
            patch(
                "bot.audio_source.discord.FFmpegPCMAudio",
                return_value=discord.PCMAudio(BytesIO()),
            ) as ffmpeg,
        ):
            await music_cog._play_song_async(mock_ctx, sample_song)

        mock_voice_client.play.assert_called_once()
        source = mock_voice_client.play.call_args.args[0]
        assert source.volume == 0.8
        assert "-filter:a atempo=1.5" in ffmpeg.call_args.kwargs["options"]
        mock_ctx.channel.send.assert_awaited_once()
        embed = mock_ctx.channel.send.call_args.kwargs["embed"]
        field_names = [f.name for f in embed.fields]
        assert "Velocidad" in field_names
        assert "Volumen" in field_names

    @pytest.mark.asyncio
    async def test_play_song_async_disconnected_during_build_cleans_up(
        self,
        music_cog: MusicCog,
        mock_ctx: MagicMock,
        mock_voice_client: MagicMock,
        sample_song: Song,
    ) -> None:
        """Clean up audio source if voice client disconnects while building source."""
        mock_ctx.voice_client = mock_voice_client
        fake_source = MagicMock(spec=discord.PCMVolumeTransformer)

        async def disconnect_while_building(*args, **kwargs):
            del args, kwargs
            mock_ctx.voice_client = None
            return fake_source

        music_cog._build_audio_source = AsyncMock(side_effect=disconnect_while_building)

        with patch("bot.music_cog.discord.opus.is_loaded", return_value=True):
            await music_cog._play_song_async(mock_ctx, sample_song)

        fake_source.cleanup.assert_called_once()
        mock_voice_client.play.assert_not_called()

    @pytest.mark.asyncio
    async def test_play_song_async_handles_play_exception(
        self,
        music_cog: MusicCog,
        mock_ctx: MagicMock,
        mock_voice_client: MagicMock,
        sample_song: Song,
    ) -> None:
        """Send error and advance queue when voice_client.play raises."""
        mock_ctx.voice_client = mock_voice_client
        fake_source = MagicMock(spec=discord.PCMVolumeTransformer)
        music_cog._build_audio_source = AsyncMock(return_value=fake_source)
        mock_voice_client.play.side_effect = RuntimeError("ffmpeg failed")
        music_cog._play_next = MagicMock()

        with patch("bot.music_cog.discord.opus.is_loaded", return_value=True):
            await music_cog._play_song_async(mock_ctx, sample_song)

        mock_ctx.send.assert_awaited_once()
        assert "No pude reproducir" in mock_ctx.send.call_args.args[0]
        fake_source.cleanup.assert_called_once()
        music_cog._play_next.assert_called_once_with(mock_ctx)
        assert music_cog.queue_manager.get_queue(mock_ctx.guild.id).last_played is None

    @pytest.mark.asyncio
    async def test_play_song_async_aborts_if_stopped_during_build(
        self,
        music_cog: MusicCog,
        mock_ctx: MagicMock,
        mock_voice_client: MagicMock,
        sample_song: Song,
    ) -> None:
        """Clean up and abort playback if !stop runs while building the audio source."""
        mock_ctx.voice_client = mock_voice_client
        fake_source = MagicMock(spec=discord.PCMVolumeTransformer)

        async def stop_while_building(*args, **kwargs):
            del args, kwargs
            music_cog.cleanup_guild(mock_ctx.guild.id)
            return fake_source

        music_cog._build_audio_source = AsyncMock(side_effect=stop_while_building)

        with patch("bot.music_cog.discord.opus.is_loaded", return_value=True):
            await music_cog._play_song_async(mock_ctx, sample_song)

        fake_source.cleanup.assert_called_once()
        mock_voice_client.play.assert_not_called()

    @pytest.mark.asyncio
    async def test_play_queues_second_song_while_first_is_starting(
        self,
        music_cog: MusicCog,
        mock_ctx: MagicMock,
        mock_voice_client: MagicMock,
        sample_video_info: dict,
    ) -> None:
        """Queue second !play instead of calling _play_next while first is starting."""
        mock_ctx.voice_client = mock_voice_client
        mock_voice_client.is_playing.return_value = False
        mock_voice_client.is_paused.return_value = False
        music_cog._ensure_voice = AsyncMock(return_value=mock_voice_client)
        music_cog.youtube_client.extract_info = AsyncMock(
            return_value=sample_video_info
        )
        music_cog._starting_playback.add(mock_ctx.guild.id)

        with patch("bot.music_cog.asyncio.run_coroutine_threadsafe") as mock_run:
            await music_cog.play.callback(music_cog, mock_ctx, query="second song")

        mock_run.assert_not_called()
        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        assert queue.size == 1
        assert "embed" in mock_ctx.send.call_args.kwargs


class TestVoiceControlAndEdgeCases:
    """Tests for voice channel validation, cleanup, and remaining edge cases."""

    @pytest.mark.asyncio
    async def test_pause_rejects_user_not_in_voice(
        self, music_cog: MusicCog, mock_ctx: MagicMock, mock_voice_client: MagicMock
    ) -> None:
        """Reject control commands if user is not in a voice channel."""
        mock_ctx.voice_client = mock_voice_client
        mock_ctx.author.voice = None

        await music_cog.pause.callback(music_cog, mock_ctx)

        mock_voice_client.pause.assert_not_called()
        assert mock_ctx.send.call_args.args[0] in msg.ERROR_NOT_IN_VOICE

    @pytest.mark.asyncio
    async def test_skip_rejects_user_in_different_channel(
        self, music_cog: MusicCog, mock_ctx: MagicMock, mock_voice_client: MagicMock
    ) -> None:
        """Reject control commands if user is in a different voice channel."""
        mock_ctx.voice_client = mock_voice_client
        mock_voice_client.channel = MagicMock(spec=discord.VoiceChannel)

        await music_cog.skip.callback(music_cog, mock_ctx)

        mock_voice_client.stop.assert_not_called()
        assert mock_ctx.send.call_args.args[0] == msg.ERROR_DIFFERENT_CHANNEL

    @pytest.mark.asyncio
    async def test_shuffle_rejects_user_in_different_channel_when_connected(
        self,
        music_cog: MusicCog,
        mock_ctx: MagicMock,
        mock_voice_client: MagicMock,
        sample_song: Song,
    ) -> None:
        """Reject queue mutation if bot is connected and user is in another channel."""
        mock_ctx.voice_client = mock_voice_client
        mock_voice_client.channel = MagicMock(spec=discord.VoiceChannel)
        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        queue.add(sample_song)

        await music_cog.shuffle.callback(music_cog, mock_ctx)

        assert mock_ctx.send.call_args.args[0] == msg.ERROR_DIFFERENT_CHANNEL

    @pytest.mark.asyncio
    async def test_ensure_voice_timeout_and_client_errors(
        self, music_cog: MusicCog, mock_ctx: MagicMock
    ) -> None:
        """Handle TimeoutError, ClientException, and generic errors on connect."""
        for err in (
            TimeoutError(),
            discord.ClientException("already connected"),
            RuntimeError("unexpected"),
        ):
            mock_ctx.send.reset_mock()
            mock_ctx.author.voice.channel.connect = AsyncMock(side_effect=err)

            result = await music_cog._ensure_voice(mock_ctx)

            assert result is None
            assert mock_ctx.send.call_args.args[0] == msg.ERROR_UNEXPECTED

    @pytest.mark.asyncio
    async def test_ensure_voice_non_4017_connection_closed(
        self, music_cog: MusicCog, mock_ctx: MagicMock
    ) -> None:
        """Handle non-4017 ConnectionClosed with generic unexpected error."""
        ws = MagicMock()
        ws.close_code = 4006
        err = ConnectionClosed(ws, shard_id=None, code=4006)
        mock_ctx.author.voice.channel.connect = AsyncMock(side_effect=err)

        result = await music_cog._ensure_voice(mock_ctx)

        assert result is None
        assert mock_ctx.send.call_args.args[0] == msg.ERROR_UNEXPECTED

    @pytest.mark.asyncio
    async def test_remove_out_of_range_index_on_non_empty_queue(
        self, music_cog: MusicCog, mock_ctx: MagicMock, sample_song: Song
    ) -> None:
        """Return invalid index message when queue is non-empty and index is out of range."""
        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        queue.add(sample_song)

        await music_cog.remove.callback(music_cog, mock_ctx, index=5)

        assert mock_ctx.send.call_args.args[0] == msg.ERROR_INVALID_INDEX

    @pytest.mark.asyncio
    async def test_queue_displays_current_and_upcoming(
        self, music_cog: MusicCog, mock_ctx: MagicMock, sample_song: Song
    ) -> None:
        """Queue embed shows both currently playing and upcoming songs."""
        queue = music_cog.queue_manager.get_queue(mock_ctx.guild.id)
        queue.add(sample_song)
        queue.next()
        queue.add(sample_song)

        await music_cog.queue.callback(music_cog, mock_ctx)

        embed = mock_ctx.send.call_args.kwargs["embed"]
        assert len(embed.fields) == 2

    def test_cleanup_guild_clears_queue_and_pending_restarts(
        self, music_cog: MusicCog, sample_song: Song
    ) -> None:
        """cleanup_guild clears both queue and pending speed restarts."""
        queue = music_cog.queue_manager.get_queue(123)
        queue.add(sample_song)
        music_cog._pending_restarts[123] = (sample_song, 0.0)

        music_cog.cleanup_guild(123)

        assert queue.is_empty is True
        assert 123 not in music_cog._pending_restarts

    @pytest.mark.asyncio
    async def test_setup_registers_cog(self, mock_bot: MagicMock) -> None:
        """setup() adds MusicCog to the bot."""
        from bot.music_cog import setup

        mock_bot.add_cog = AsyncMock()
        await setup(mock_bot)

        mock_bot.add_cog.assert_awaited_once()
        assert isinstance(mock_bot.add_cog.call_args.args[0], MusicCog)


def make_song(title: str) -> Song:
    """Build a song with a recognizable title.

    Args:
        title: Song title

    Returns:
        Song instance
    """
    return Song(
        title=title,
        url=f"https://youtube.com/watch?v={title}",
        audio_url="https://example.com/audio.m4a",
        duration=180,
        thumbnail="",
        uploader="Uploader",
        requester="Requester",
    )


class TestQueueProgression:
    """The queue advances correctly around skips, failures and loop mode."""

    @pytest.fixture
    def playing_ctx(self, mock_ctx: MagicMock, mock_voice_client: MagicMock):
        """Context whose voice client starts playing when play() is called."""
        mock_ctx.voice_client = mock_voice_client
        mock_voice_client.play.side_effect = lambda *_args, **_kwargs: setattr(
            mock_voice_client.is_playing, "return_value", True
        )
        with patch("bot.music_cog.discord.opus.is_loaded", return_value=True):
            yield mock_ctx

    @pytest.mark.asyncio
    async def test_skip_advances_in_loop_mode(
        self, music_cog: MusicCog, playing_ctx: MagicMock
    ) -> None:
        """Skipping leaves the looped song and loops the next one."""
        queue = music_cog.queue_manager.get_queue(playing_ctx.guild.id)
        queue.add(make_song("A"))
        queue.add(make_song("B"))
        queue.next()
        queue.toggle_loop()
        playing_ctx.voice_client.is_playing.return_value = True

        await music_cog.skip.callback(music_cog, playing_ctx)

        assert queue.next().title == "B"
        assert queue.next().title == "B"

    @pytest.mark.asyncio
    async def test_skip_cancels_pending_speed_restart(
        self, music_cog: MusicCog, playing_ctx: MagicMock
    ) -> None:
        """A skipped song is not restarted by an earlier speed change."""
        guild_id = playing_ctx.guild.id
        music_cog._pending_restarts[guild_id] = (make_song("A"), 0.0)
        playing_ctx.voice_client.is_playing.return_value = True

        await music_cog.skip.callback(music_cog, playing_ctx)

        assert guild_id not in music_cog._pending_restarts

    @pytest.mark.asyncio
    async def test_clear_keeps_current_song(
        self, music_cog: MusicCog, playing_ctx: MagicMock
    ) -> None:
        """!clear empties the waiting songs but not the one playing."""
        queue = music_cog.queue_manager.get_queue(playing_ctx.guild.id)
        queue.add(make_song("A"))
        queue.add(make_song("B"))
        current = queue.next()

        await music_cog.clear.callback(music_cog, playing_ctx)

        assert queue.is_empty is True
        assert queue.current is current

    @pytest.mark.asyncio
    async def test_failed_source_is_not_retried_in_loop_mode(
        self, music_cog: MusicCog, playing_ctx: MagicMock
    ) -> None:
        """A looped song whose audio cannot be prepared is reported once."""
        music_cog.bot.loop = asyncio.get_running_loop()
        music_cog._build_audio_source = AsyncMock(return_value=None)
        queue = music_cog.queue_manager.get_queue(playing_ctx.guild.id)
        queue.add(make_song("A"))
        queue.toggle_loop()

        music_cog._play_next(playing_ctx)
        await asyncio.sleep(0.05)

        assert queue.current is None
        playing_ctx.send.assert_awaited_once()

    @pytest.mark.asyncio
    @pytest.mark.parametrize(("audio", "expected"), [(b"", None), (b"\0" * 3840, "A")])
    async def test_loop_only_repeats_songs_that_produced_audio(
        self,
        music_cog: MusicCog,
        playing_ctx: MagicMock,
        audio: bytes,
        expected: str | None,
    ) -> None:
        """A stream that ends without a single frame is not looped."""
        source = PlaybackSource(discord.PCMAudio(BytesIO(audio)))
        music_cog._build_audio_source = AsyncMock(return_value=source)
        music_cog._play_next = MagicMock()
        queue = music_cog.queue_manager.get_queue(playing_ctx.guild.id)
        queue.add(make_song("A"))
        queue.toggle_loop()
        song = queue.next()
        await music_cog._play_song_async(playing_ctx, song)

        source.read()
        playing_ctx.voice_client.play.call_args.kwargs["after"](None)
        await asyncio.sleep(0)

        upcoming = queue.next()
        assert (upcoming.title if upcoming else None) == expected

    @pytest.mark.asyncio
    async def test_announcement_failure_does_not_lose_next_song(
        self, music_cog: MusicCog, playing_ctx: MagicMock
    ) -> None:
        """Playback and queue survive a rejected now playing message."""
        source = PlaybackSource(discord.PCMAudio(BytesIO()))
        source.cleanup = MagicMock()
        music_cog._build_audio_source = AsyncMock(return_value=source)
        playing_ctx.channel.send.side_effect = discord.Forbidden(
            MagicMock(status=403, reason="Forbidden"), "Missing Permissions"
        )
        queue = music_cog.queue_manager.get_queue(playing_ctx.guild.id)
        queue.add(make_song("A"))
        queue.add(make_song("B"))
        song = queue.next()

        await music_cog._play_song_async(playing_ctx, song)

        assert queue.current is song
        assert queue.size == 1
        source.cleanup.assert_not_called()

    @pytest.mark.asyncio
    async def test_full_queue_rejects_new_songs(
        self, music_cog: MusicCog, playing_ctx: MagicMock
    ) -> None:
        """No song is added once the queue holds MAX_QUEUE_SIZE."""
        queue = music_cog.queue_manager.get_queue(playing_ctx.guild.id)
        for _ in range(MAX_QUEUE_SIZE):
            queue.add(make_song("A"))

        await music_cog._enqueue_song(
            playing_ctx, playing_ctx.voice_client, make_song("B")
        )

        assert queue.size == MAX_QUEUE_SIZE
        playing_ctx.send.assert_awaited_once_with(msg.ERROR_QUEUE_FULL)

    @pytest.mark.asyncio
    async def test_song_end_is_handled_in_the_event_loop(
        self, music_cog: MusicCog, playing_ctx: MagicMock
    ) -> None:
        """The audio thread never touches the queue directly."""
        source = PlaybackSource(discord.PCMAudio(BytesIO()))
        music_cog._build_audio_source = AsyncMock(return_value=source)
        threads: list[int] = []
        music_cog._play_next = MagicMock(
            side_effect=lambda _ctx: threads.append(threading.get_ident())
        )
        await music_cog._play_song_async(playing_ctx, make_song("A"))

        after = playing_ctx.voice_client.play.call_args.kwargs["after"]
        await asyncio.to_thread(after, None)
        await asyncio.sleep(0)

        assert threads == [threading.get_ident()]

    @pytest.mark.asyncio
    async def test_starts_are_serialized_per_guild(
        self, music_cog: MusicCog, playing_ctx: MagicMock
    ) -> None:
        """Two starts in the same guild never prepare audio at the same time."""
        preparing = 0
        overlaps = 0

        async def build(*_args: object) -> PlaybackSource:
            nonlocal preparing, overlaps
            preparing += 1
            overlaps += preparing > 1
            await asyncio.sleep(0)
            preparing -= 1
            return PlaybackSource(discord.PCMAudio(BytesIO()))

        music_cog._build_audio_source = build

        await asyncio.gather(
            music_cog._play_song_async(playing_ctx, make_song("A")),
            music_cog._play_song_async(playing_ctx, make_song("B")),
        )

        assert overlaps == 0
        playing_ctx.voice_client.play.assert_called_once()

    @pytest.mark.asyncio
    async def test_speed_change_while_paused_restarts_on_resume(
        self, music_cog: MusicCog, playing_ctx: MagicMock
    ) -> None:
        """A paused song stays paused after !speed and restarts on !resume."""
        vc = playing_ctx.voice_client
        vc.is_paused.return_value = True
        queue = music_cog.queue_manager.get_queue(playing_ctx.guild.id)
        queue.add(make_song("A"))
        song = queue.next()

        await music_cog.speed.callback(music_cog, playing_ctx, speed_value=2.0)
        vc.stop.assert_not_called()

        await music_cog.resume.callback(music_cog, playing_ctx)
        vc.stop.assert_called_once()
        vc.resume.assert_not_called()
        assert music_cog._pending_restarts[playing_ctx.guild.id] == (song, 0.0)

    @pytest.mark.asyncio
    async def test_queue_shows_total_of_waiting_songs(
        self, music_cog: MusicCog, playing_ctx: MagicMock
    ) -> None:
        """The heading counts every waiting song, not only the ten listed."""
        queue = music_cog.queue_manager.get_queue(playing_ctx.guild.id)
        for i in range(12):
            queue.add(make_song(str(i)))

        await music_cog.queue.callback(music_cog, playing_ctx)

        embed = playing_ctx.send.call_args.kwargs["embed"]
        assert embed.fields[0].name == "Próximas canciones (12)"
