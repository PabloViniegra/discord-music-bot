"""Tests for playlists, search, seek, autoplay, lyrics and queue commands."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Iterator
from io import BytesIO
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import discord
import pytest

from bot import messages as msg
from bot.audio_source import PlaybackSource
from bot.lyrics import Lyrics, LyricsError
from bot.music_cog import MusicCog, suggest_queries
from bot.now_playing import NowPlayingPanel
from bot.queue_manager import MAX_QUEUE_SIZE, GuildQueue, LoopMode, Song
from bot.youtube_client import AudioUnavailableError, YouTubeError

PLAYLIST_URL = "https://www.youtube.com/playlist?list=PL123"


def make_video(name: str) -> dict[str, Any]:
    """Build a listed video, which has no audio URL."""
    return {
        "title": name,
        "url": f"https://www.youtube.com/watch?v={name}",
        "duration": 180,
        "thumbnail": "",
        "uploader": "Uploader",
    }


def make_song(name: str) -> Song:
    """Build a song with a recognizable title."""
    return Song(**make_video(name), audio_url="", requester="Requester")


def titles(queue: GuildQueue) -> list[str]:
    """List the titles of the waiting songs."""
    return [song.title for song in queue.get_upcoming(MAX_QUEUE_SIZE)]


@pytest.fixture
def cog(mock_bot: MagicMock) -> MusicCog:
    """Music cog with a mocked YouTube client."""
    cog = MusicCog(mock_bot)
    cog.youtube_client = MagicMock()
    cog.youtube_client.get_playlist = AsyncMock()
    cog.youtube_client.search = AsyncMock()
    cog.youtube_client.get_related = AsyncMock()
    cog.youtube_client.extract_info = AsyncMock()
    return cog


@pytest.fixture
def vc(mock_voice_client: MagicMock, mock_author: MagicMock) -> MagicMock:
    """Voice client in the author's channel."""
    mock_voice_client.channel = mock_author.voice.channel
    return mock_voice_client


@pytest.fixture
def ctx(mock_ctx: MagicMock, vc: MagicMock) -> MagicMock:
    """Context of a user in the bot's voice channel."""
    mock_ctx.voice_client = vc
    return mock_ctx


@pytest.fixture
def queue(cog: MusicCog, ctx: MagicMock, vc: MagicMock) -> GuildQueue:
    """Queue playing A, with B, C and D waiting."""
    queue = cog.queue_manager.get_queue(ctx.guild.id)
    queue.add_many([make_song(name) for name in "ABCD"])
    queue.next()
    vc.is_playing.return_value = True
    return queue


@pytest.fixture
def schedule() -> Iterator[MagicMock]:
    """Capture the coroutines handed over to the event loop."""
    with patch("bot.music_cog.asyncio.run_coroutine_threadsafe") as mock_run:
        yield mock_run
        for call in mock_run.call_args_list:
            call.args[0].close()


class TestAutocomplete:
    """Tests for the query suggestions."""

    @pytest.mark.parametrize("text", ["", " a ", "https://youtu.be/x"])
    async def test_nothing_to_suggest(self, text: str) -> None:
        with patch("bot.music_cog.fetch_suggestions", AsyncMock()) as fetch:
            assert await suggest_queries(MagicMock(), text) == []
        fetch.assert_not_awaited()

    async def test_choices_fit_discord_limits(self) -> None:
        suggestions = ["x" * 101, *(f"song {i}" for i in range(12))]
        with patch(
            "bot.music_cog.fetch_suggestions", AsyncMock(return_value=suggestions)
        ):
            choices = await suggest_queries(MagicMock(), "song")
        assert [choice.value for choice in choices] == [f"song {i}" for i in range(9)]


class TestRequests:
    """Tests for play, playnext and search."""

    async def test_playlist_starts_and_reports_count(
        self, cog: MusicCog, ctx: MagicMock, schedule: MagicMock
    ) -> None:
        cog.youtube_client.get_playlist.return_value = [make_video(n) for n in "ABC"]

        await cog.play.callback(cog, ctx, query=PLAYLIST_URL)

        ctx.defer.assert_awaited_once()
        assert titles(cog.queue_manager.get_queue(ctx.guild.id)) == ["B", "C"]
        schedule.assert_called_once()
        ctx.send.assert_awaited_once_with(
            msg.format_message(msg.PLAYLIST_ADDED, count=3)
        )

    async def test_playlist_is_cut_at_queue_limit(
        self, cog: MusicCog, ctx: MagicMock, queue: GuildQueue
    ) -> None:
        cog.youtube_client.get_playlist.return_value = [
            make_video(str(i)) for i in range(MAX_QUEUE_SIZE)
        ]
        await cog.play.callback(cog, ctx, query=PLAYLIST_URL)

        assert queue.is_full
        assert str(MAX_QUEUE_SIZE - 3) in ctx.send.call_args.args[0]
        assert "límite" in ctx.send.call_args.args[0]

        ctx.send.reset_mock()
        await cog.play.callback(cog, ctx, query=PLAYLIST_URL)
        ctx.send.assert_awaited_once_with(msg.ERROR_QUEUE_FULL)

    async def test_private_videos_do_not_hide_playlist_cut(
        self, cog: MusicCog, ctx: MagicMock
    ) -> None:
        async def list_videos(_url: str, limit: int) -> list[dict[str, Any]]:
            # YouTube counts the first five, which are private, towards the limit
            return [make_video(str(i)) for i in range(5, min(limit, 150))]

        cog.youtube_client.get_playlist.side_effect = list_videos
        await cog.play.callback(cog, ctx, query=PLAYLIST_URL)

        assert "límite" in ctx.send.call_args.args[0]

    async def test_unavailable_playlist(self, cog: MusicCog, ctx: MagicMock) -> None:
        cog.youtube_client.get_playlist.side_effect = AudioUnavailableError("private")
        await cog.play.callback(cog, ctx, query=PLAYLIST_URL)
        ctx.send.assert_awaited_once_with(msg.ERROR_PLAYLIST_UNAVAILABLE)

    async def test_playnext_goes_first(
        self, cog: MusicCog, ctx: MagicMock, queue: GuildQueue
    ) -> None:
        cog.youtube_client.extract_info.return_value = {
            **make_video("X"),
            "audio_url": "https://audio",
        }
        await cog.playnext.callback(cog, ctx, query="x")

        assert titles(queue) == ["X", "B", "C", "D"]
        assert ctx.send.call_args.kwargs["embed"].fields[0].value == "1"
        assert queue.get_upcoming(1)[0].extracted_at is not None

    async def test_slash_play_is_always_answered(
        self, cog: MusicCog, ctx: MagicMock, schedule: MagicMock
    ) -> None:
        ctx.interaction = MagicMock(spec=discord.Interaction)
        cog.youtube_client.extract_info.return_value = make_video("X")
        await cog.play.callback(cog, ctx, query="x")
        schedule.assert_called_once()
        ctx.send.assert_awaited_once_with(
            msg.format_message(msg.PREPARING_SONG, title="X")
        )

    async def test_search_queues_choice(
        self, cog: MusicCog, ctx: MagicMock, queue: GuildQueue
    ) -> None:
        videos = [make_video("X"), make_video("Y")]
        cog.youtube_client.search.return_value = videos
        await cog.search.callback(cog, ctx, query="x")
        view = ctx.send.call_args.kwargs["view"]
        assert view.message is ctx.send.return_value

        await view._on_choice(videos[1])
        view.stop()

        assert titles(queue) == ["B", "C", "D", "Y"]

    async def test_search_choice_requires_voice(
        self, cog: MusicCog, ctx: MagicMock, queue: GuildQueue
    ) -> None:
        cog.youtube_client.search.return_value = [make_video("X")]
        await cog.search.callback(cog, ctx, query="x")
        view = ctx.send.call_args.kwargs["view"]
        ctx.author.voice = None

        await view._on_choice(make_video("X"))
        view.stop()

        assert titles(queue) == ["B", "C", "D"]

    async def test_search_failures(self, cog: MusicCog, ctx: MagicMock) -> None:
        cog.youtube_client.search.return_value = []
        await cog.search.callback(cog, ctx, query="x")
        assert ctx.send.call_args.args[0] in msg.ERROR_VIDEO_NOT_FOUND

        cog.youtube_client.search.side_effect = YouTubeError("down")
        await cog.search.callback(cog, ctx, query="x")
        assert ctx.send.call_args.args[0] == msg.ERROR_UNEXPECTED


class TestQueueCommands:
    """Tests for move, skipto and loop."""

    async def test_move(self, cog: MusicCog, ctx: MagicMock, queue: GuildQueue) -> None:
        await cog.move.callback(cog, ctx, origin=3, destination=1)
        assert titles(queue) == ["D", "B", "C"]

        await cog.move.callback(cog, ctx, origin=0, destination=1)
        assert ctx.send.call_args.args[0] == msg.ERROR_INVALID_INDEX

    async def test_skipto(
        self, cog: MusicCog, ctx: MagicMock, vc: MagicMock, queue: GuildQueue
    ) -> None:
        assert queue.current
        cog._pending_restarts[ctx.guild.id] = (queue.current, 90.0)
        await cog.skipto.callback(cog, ctx, index=2)
        vc.stop.assert_called_once()
        assert ctx.guild.id not in cog._pending_restarts
        song = queue.next()
        assert song is not None
        assert song.title == "C"
        assert titles(queue) == ["D"]

        await cog.skipto.callback(cog, ctx, index=9)
        assert ctx.send.call_args.args[0] == msg.ERROR_INVALID_INDEX

    async def test_skipto_requires_playback(
        self, cog: MusicCog, ctx: MagicMock, vc: MagicMock, queue: GuildQueue
    ) -> None:
        vc.is_playing.return_value = False
        await cog.skipto.callback(cog, ctx, index=1)
        assert ctx.send.call_args.args[0] in msg.ERROR_NOTHING_PLAYING
        assert queue.size == 3

    @pytest.mark.parametrize(
        ("mode", "expected"),
        [
            ("cola", LoopMode.QUEUE),
            ("Canción", LoopMode.SONG),
            ("cancion", LoopMode.SONG),
            ("off", LoopMode.OFF),
            (None, LoopMode.SONG),
        ],
    )
    async def test_loop_modes(
        self,
        cog: MusicCog,
        ctx: MagicMock,
        queue: GuildQueue,
        mode: str | None,
        expected: LoopMode,
    ) -> None:
        await cog.loop.callback(cog, ctx, mode)
        assert queue.loop is expected

    async def test_invalid_loop_changes_nothing(
        self, cog: MusicCog, ctx: MagicMock, queue: GuildQueue
    ) -> None:
        queue.loop = LoopMode.QUEUE
        await cog.loop.callback(cog, ctx, "todo")
        ctx.send.assert_awaited_once_with(msg.ERROR_INVALID_LOOP)
        assert queue.loop is LoopMode.QUEUE


class TestSeek:
    """Tests for the seek command."""

    async def test_restarts_at_position(
        self,
        cog: MusicCog,
        ctx: MagicMock,
        vc: MagicMock,
        queue: GuildQueue,
        schedule: MagicMock,
    ) -> None:
        song = queue.current
        await cog.seek.callback(cog, ctx, "1:30")
        vc.stop.assert_called_once()

        cog._play_song_async = MagicMock()  # type: ignore[method-assign]
        cog._after_play(ctx, None)

        cog._play_song_async.assert_called_once_with(ctx, song, 90.0)
        schedule.assert_called_once()
        assert queue.current is song

    async def test_paused_song_moves_on_resume(
        self, cog: MusicCog, ctx: MagicMock, vc: MagicMock, queue: GuildQueue
    ) -> None:
        vc.is_playing.return_value = False
        vc.is_paused.return_value = True
        await cog.seek.callback(cog, ctx, "90")
        vc.stop.assert_not_called()
        assert ctx.send.call_args.args[0] == msg.format_message(
            msg.SEEK_ON_RESUME, time="01:30"
        )

        await cog.resume.callback(cog, ctx)
        vc.stop.assert_called_once()

    @pytest.mark.parametrize(
        ("position", "duration", "error"),
        [
            ("abc", 180, msg.ERROR_INVALID_TIME),
            ("10", 0, msg.ERROR_SEEK_LIVE),
            ("3:00", 180, msg.ERROR_SEEK_OUT_OF_RANGE.format(duration="03:00")),
        ],
    )
    async def test_rejected(
        self,
        cog: MusicCog,
        ctx: MagicMock,
        vc: MagicMock,
        queue: GuildQueue,
        position: str,
        duration: int,
        error: str,
    ) -> None:
        assert queue.current
        queue.current.duration = duration
        await cog.seek.callback(cog, ctx, position)
        ctx.send.assert_awaited_once_with(error)
        vc.stop.assert_not_called()

    async def test_nothing_playing(self, cog: MusicCog, ctx: MagicMock) -> None:
        await cog.seek.callback(cog, ctx, "10")
        assert ctx.send.call_args.args[0] in msg.ERROR_NOTHING_PLAYING


class TestAutoplay:
    """Tests for autoplay."""

    @pytest.fixture
    def finished(self, cog: MusicCog, ctx: MagicMock) -> GuildQueue:
        """Queue that has just run out after playing A, with autoplay on."""
        cog._autoplay_guilds.add(ctx.guild.id)
        queue = cog.queue_manager.get_queue(ctx.guild.id)
        queue.mark_played(make_song("A"))
        return queue

    async def test_command_toggles(self, cog: MusicCog, ctx: MagicMock) -> None:
        await cog.autoplay.callback(cog, ctx)
        ctx.send.assert_awaited_with(msg.AUTOPLAY_ENABLED)
        await cog.autoplay.callback(cog, ctx)
        ctx.send.assert_awaited_with(msg.AUTOPLAY_DISABLED)

    async def test_continues_with_unplayed_related_song(
        self,
        cog: MusicCog,
        ctx: MagicMock,
        finished: GuildQueue,
        schedule: MagicMock,
    ) -> None:
        cog.youtube_client.get_related.return_value = [
            make_video("A"),
            make_video("B"),
        ]
        cog._play_next(ctx)
        # Nothing else may start during the lookup
        assert ctx.guild.id in cog._starting_playback
        await schedule.call_args.args[0]

        assert cog._autoplay_attempts[ctx.guild.id] == 1
        assert finished.current is not None
        assert finished.current.title == "B"
        assert finished.current.requester == msg.AUTOPLAY_REQUESTER

    @pytest.mark.parametrize("failure", ["error", "all played", "too many attempts"])
    async def test_gives_up(
        self,
        cog: MusicCog,
        ctx: MagicMock,
        finished: GuildQueue,
        failure: str,
    ) -> None:
        related = cog.youtube_client.get_related
        related.return_value = [make_video("A")]
        if failure == "error":
            related.side_effect = YouTubeError("down")
        elif failure == "too many attempts":
            related.return_value = [make_video("B")]
            cog._autoplay_attempts[ctx.guild.id] = 3

        await cog._autoplay_next(ctx, ctx.guild.id, make_song("A"))

        ctx.send.assert_awaited_once_with(msg.ERROR_AUTOPLAY_EMPTY)
        assert finished.is_empty
        assert ctx.guild.id not in cog._starting_playback

    async def test_stop_during_lookup_cancels_it(
        self, cog: MusicCog, ctx: MagicMock, finished: GuildQueue
    ) -> None:
        async def stop_meanwhile(_url: str) -> list[dict[str, Any]]:
            cog.cleanup_guild(ctx.guild.id)
            return [make_video("B")]

        cog.youtube_client.get_related.side_effect = stop_meanwhile
        cog._play_next = MagicMock()  # type: ignore[method-assign]
        await cog._autoplay_next(ctx, ctx.guild.id, make_song("A"))

        cog._play_next.assert_not_called()
        assert finished.is_empty
        ctx.send.assert_not_awaited()

    async def test_requested_song_goes_first(
        self,
        cog: MusicCog,
        ctx: MagicMock,
        finished: GuildQueue,
        schedule: MagicMock,
    ) -> None:
        async def request_meanwhile(_url: str) -> list[dict[str, Any]]:
            finished.add(make_song("X"))
            return [make_video("B")]

        cog.youtube_client.get_related.side_effect = request_meanwhile
        await cog._autoplay_next(ctx, ctx.guild.id, make_song("A"))

        assert finished.current is not None
        assert finished.current.title == "X"
        assert finished.is_empty

    async def test_nothing_follows_a_stop(
        self, cog: MusicCog, ctx: MagicMock, vc: MagicMock, finished: GuildQueue
    ) -> None:
        """The end of a stopped song must not start autoplay again."""
        source = PlaybackSource(discord.PCMAudio(BytesIO()))
        cog._build_audio_source = AsyncMock(return_value=source)  # type: ignore[method-assign]
        cog._after_play = MagicMock()  # type: ignore[method-assign]
        with patch("bot.music_cog.discord.opus.is_loaded", return_value=True):
            await cog._play_song_async(ctx, make_song("A"))
        panel = cog._panels[ctx.guild.id]

        with patch("bot.music_cog.asyncio.run_coroutine_threadsafe") as schedule:
            cog.cleanup_guild(ctx.guild.id)
            await schedule.call_args.args[0]
        vc.play.call_args.kwargs["after"](None)
        await asyncio.sleep(0)

        cog._after_play.assert_not_called()
        assert panel.is_finished()


class FakeVoice:
    """Voice playback state driven by the test instead of an audio thread."""

    def __init__(self, vc: MagicMock) -> None:
        self.vc = vc
        self.sources: list[Any] = []
        vc.play.side_effect = self.play
        vc.stop.side_effect = self.finish

    def play(self, source: Any, *, after: Any) -> None:
        self.sources.append(source)
        self.after = after
        self.vc.is_playing.return_value = True

    def finish(self) -> None:
        self.vc.is_playing.return_value = False
        self.after(None)


async def settle() -> None:
    """Let every ready task of the event loop advance."""
    for _ in range(20):
        await asyncio.sleep(0)


class TestPlaybackInterleavings:
    """Real scheduling, with slow or failing messages and audio."""

    @pytest.fixture
    async def played(
        self, cog: MusicCog, ctx: MagicMock, vc: MagicMock
    ) -> AsyncIterator[list[str]]:
        """Titles in the order their audio starts being prepared."""
        order: list[str] = []

        async def build(song: Song, *_args: object) -> PlaybackSource | None:
            if song.title.startswith("broken"):
                return None
            order.append(song.title)
            source = PlaybackSource(discord.PCMAudio(BytesIO()))
            source.on_first_frame = None  # As if it had produced audio
            return source

        cog.bot.loop = asyncio.get_running_loop()
        cog._build_audio_source = build  # type: ignore[method-assign, assignment]
        with patch("bot.music_cog.discord.opus.is_loaded", return_value=True):
            yield order
            cog.cleanup_guild(ctx.guild.id)
            await settle()

    async def test_failed_notice_does_not_stall_queue(
        self, cog: MusicCog, ctx: MagicMock, vc: MagicMock, played: list[str]
    ) -> None:
        FakeVoice(vc)
        ctx.send.side_effect = discord.Forbidden(
            MagicMock(status=403, reason="Forbidden"), "Missing Permissions"
        )
        queue = cog.queue_manager.get_queue(ctx.guild.id)
        queue.add_many([make_song("broken"), make_song("C")])
        cog._play_next(ctx)
        await settle()

        assert played == ["C"]
        assert queue.current is not None
        assert queue.current.title == "C"

    async def test_song_requested_while_next_one_loads_is_kept(
        self, cog: MusicCog, ctx: MagicMock, vc: MagicMock, played: list[str]
    ) -> None:
        """A slow panel message neither delays nor loses songs."""
        voice = FakeVoice(vc)
        release = asyncio.Event()

        async def slow_send(**_kwargs: object) -> MagicMock:
            await release.wait()
            return MagicMock(spec=discord.Message)

        ctx.channel.send.side_effect = slow_send
        queue = cog.queue_manager.get_queue(ctx.guild.id)
        queue.add_many([make_song("A"), make_song("B")])
        cog._play_next(ctx)
        await settle()

        voice.finish()
        await asyncio.sleep(0)
        await cog._enqueue_song(ctx, vc, make_song("X"))
        await settle()
        assert played == ["A", "B"]
        assert titles(queue) == ["X"]

        release.set()
        await settle()
        assert cog._panels[ctx.guild.id].song.title == "B"

    async def test_autoplay_lookup_blocks_other_starts(
        self, cog: MusicCog, ctx: MagicMock, vc: MagicMock, played: list[str]
    ) -> None:
        """A song requested during the lookup plays instead of a related one."""
        voice = FakeVoice(vc)
        found = asyncio.Event()

        async def slow_lookup(_url: str) -> list[dict[str, Any]]:
            await found.wait()
            return [make_video("R")]

        cog.youtube_client.get_related.side_effect = slow_lookup
        cog._autoplay_guilds.add(ctx.guild.id)
        queue = cog.queue_manager.get_queue(ctx.guild.id)
        queue.add(make_song("A"))
        cog._play_next(ctx)
        await settle()
        queue.mark_played(make_song("A"))
        voice.finish()
        await settle()

        await cog._enqueue_song(ctx, vc, make_song("X"))
        found.set()
        await settle()

        assert played == ["A", "X"]
        assert queue.current is not None
        assert queue.current.title == "X"

    async def test_stop_cancels_song_waiting_for_the_lock(
        self, cog: MusicCog, ctx: MagicMock, vc: MagicMock, played: list[str]
    ) -> None:
        lock = cog._play_locks.setdefault(ctx.guild.id, asyncio.Lock())
        async with lock:
            start = asyncio.create_task(cog._play_song_async(ctx, make_song("A")))
            await settle()
            cog.cleanup_guild(ctx.guild.id)
            # A new request made after the stop
            cog._starting_playback.add(ctx.guild.id)
        await start

        assert played == []
        vc.play.assert_not_called()
        assert ctx.guild.id in cog._starting_playback

    async def test_failure_after_stop_leaves_new_request_alone(
        self, cog: MusicCog, ctx: MagicMock, vc: MagicMock, played: list[str]
    ) -> None:
        release = asyncio.Event()

        async def fail_slowly(*_args: object) -> None:
            await release.wait()

        cog._build_audio_source = fail_slowly  # type: ignore[method-assign]
        start = asyncio.create_task(cog._play_song_async(ctx, make_song("A")))
        await settle()
        cog.cleanup_guild(ctx.guild.id)
        queue = cog.queue_manager.get_queue(ctx.guild.id)
        queue.add(make_song("X"))
        cog._starting_playback.add(ctx.guild.id)
        release.set()
        await start

        assert titles(queue) == ["X"]
        assert ctx.guild.id in cog._starting_playback

    async def test_autoplay_stops_after_repeated_failures(
        self, cog: MusicCog, ctx: MagicMock, vc: MagicMock, played: list[str]
    ) -> None:
        cog.youtube_client.get_related.return_value = [
            make_video(f"broken{i}") for i in range(10)
        ]
        cog._autoplay_guilds.add(ctx.guild.id)
        cog.queue_manager.get_queue(ctx.guild.id).mark_played(make_song("A"))
        cog._play_next(ctx)
        for _ in range(5):
            await settle()

        assert cog.youtube_client.get_related.await_count == 3
        assert ctx.send.call_args.args[0] == msg.ERROR_AUTOPLAY_EMPTY
        assert ctx.guild.id not in cog._starting_playback

    async def test_panel_closes_when_song_ends(
        self, cog: MusicCog, ctx: MagicMock, vc: MagicMock, played: list[str]
    ) -> None:
        voice = FakeVoice(vc)
        cog.queue_manager.get_queue(ctx.guild.id).add(make_song("A"))
        cog._play_next(ctx)
        await settle()
        panel = cog._panels[ctx.guild.id]

        voice.finish()
        await settle()

        assert panel.is_finished()
        assert ctx.guild.id not in cog._panels


class TestPanelLifecycle:
    """The cog keeps one panel per song."""

    async def test_restart_keeps_panel_and_next_song_replaces_it(
        self, cog: MusicCog, ctx: MagicMock, queue: GuildQueue
    ) -> None:
        song = make_song("A")
        await cog._announce_now_playing(ctx, song, ctx.guild.id)
        first = cog._panels[ctx.guild.id]
        await cog._announce_now_playing(ctx, song, ctx.guild.id)
        assert cog._panels[ctx.guild.id] is first
        ctx.channel.send.assert_awaited_once()

        with patch("bot.music_cog.asyncio.run_coroutine_threadsafe") as schedule:
            await cog._announce_now_playing(ctx, make_song("B"), ctx.guild.id)
            await schedule.call_args.args[0]
        assert first.is_finished()
        second = cog._panels[ctx.guild.id]
        assert second is not first
        await second.close()

    async def test_pause_command_updates_panel(
        self, cog: MusicCog, ctx: MagicMock, queue: GuildQueue
    ) -> None:
        panel = MagicMock(spec=NowPlayingPanel)
        cog._panels[ctx.guild.id] = panel
        await cog.pause.callback(cog, ctx)
        panel.refresh.assert_awaited_once()


class TestLyricsCommand:
    """Tests for the lyrics command."""

    async def test_current_song_in_several_messages(
        self, cog: MusicCog, ctx: MagicMock, queue: GuildQueue
    ) -> None:
        text = "\n".join(["line"] * 1500)
        find = AsyncMock(return_value=Lyrics("Song", "Artist", text))
        with patch("bot.music_cog.find_song_lyrics", find):
            await cog.lyrics.callback(cog, ctx)

        find.assert_awaited_once_with("A", "Uploader", 180)
        embeds = [call.kwargs["embed"] for call in ctx.send.await_args_list]
        assert len(embeds) == 2
        assert all(len(embed.description) <= 4096 for embed in embeds)

    @pytest.mark.parametrize(
        ("outcome", "expected"),
        [
            ({"return_value": None}, msg.ERROR_LYRICS_NOT_FOUND),
            ({"side_effect": LyricsError("down")}, msg.ERROR_LYRICS_UNAVAILABLE),
        ],
    )
    async def test_failures(
        self, cog: MusicCog, ctx: MagicMock, outcome: dict[str, Any], expected: str
    ) -> None:
        with patch("bot.music_cog.find_lyrics", AsyncMock(**outcome)):
            await cog.lyrics.callback(cog, ctx, query="x")
        ctx.send.assert_awaited_once_with(expected)

    async def test_nothing_playing(self, cog: MusicCog, ctx: MagicMock) -> None:
        await cog.lyrics.callback(cog, ctx)
        ctx.send.assert_awaited_once_with(msg.ERROR_LYRICS_NO_SONG)
