"""Tests for the now playing panel, the search menu and the embeds."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from io import BytesIO
from unittest.mock import AsyncMock, MagicMock, PropertyMock, patch

import aiohttp
import discord
import pytest

from bot import messages as msg
from bot.audio_source import PlaybackSource
from bot.embeds import added_embed, now_playing_embed, queue_embed
from bot.music_cog import MusicCog
from bot.now_playing import NowPlayingPanel
from bot.queue_manager import GuildQueue, LoopMode, Song
from bot.search_view import SearchView

NOT_FOUND = discord.NotFound(MagicMock(status=404, reason="Not Found"), "gone")
SERVER_ERROR = discord.HTTPException(MagicMock(status=500, reason="Error"), "boom")


def fields(embed: discord.Embed) -> dict[str | None, str | None]:
    """Map embed field names to their values."""
    return {field.name: field.value for field in embed.fields}


def make_interaction(user: MagicMock) -> MagicMock:
    """Build an interaction from a user."""
    interaction = MagicMock(spec=discord.Interaction)
    interaction.user = user
    interaction.response = MagicMock(spec=discord.InteractionResponse)
    return interaction


class TestEmbeds:
    """Tests for the embed builders."""

    def test_now_playing_shows_progress_and_changed_settings(
        self, sample_song: Song
    ) -> None:
        embed = now_playing_embed(
            sample_song,
            title="Suena",
            position=90.0,
            speed=1.5,
            volume=80,
            loop=LoopMode.QUEUE,
        )

        values = fields(embed)
        assert (embed.description or "").startswith("`01:30 ")
        assert (embed.description or "").endswith(" 03:00`")
        assert values["Velocidad"] == "1.5x"
        assert values["Volumen"] == "80%"
        assert values["Bucle"] == "Cola"
        assert embed.author.name == "Suena"
        assert embed.title == sample_song.title
        assert embed.url == sample_song.url
        assert embed.image.url == sample_song.thumbnail

    @pytest.mark.parametrize(
        ("active", "paused", "color"),
        [
            (True, False, discord.Color.green()),
            (True, True, discord.Color.orange()),
            (False, False, discord.Color.dark_grey()),
        ],
    )
    def test_now_playing_look_follows_state(
        self, sample_song: Song, active: bool, paused: bool, color: discord.Color
    ) -> None:
        embed = now_playing_embed(
            sample_song,
            title="Suena",
            position=None,
            speed=1.0,
            volume=100,
            loop=LoopMode.OFF,
            active=active,
            paused=paused,
        )
        assert embed.color == color
        assert bool(embed.image.url) is active
        assert bool(embed.thumbnail.url) is not active

    def test_live_stream_has_no_progress(self, sample_song: Song) -> None:
        sample_song.duration = 0
        embed = now_playing_embed(
            sample_song,
            title="Suena",
            position=90.0,
            speed=1.0,
            volume=100,
            loop=LoopMode.OFF,
        )
        assert list(fields(embed)) == ["Duración", "Canal", "Solicitado por"]
        assert fields(embed)["Duración"] == "En directo"

    def test_added_shows_position(self, sample_song: Song) -> None:
        assert (
            fields(added_embed(sample_song, "Añadida", 3))["Puesto en la cola"] == "3"
        )

    def test_queue_lists_current_and_upcoming(self, sample_song: Song) -> None:
        queue = GuildQueue(1)
        queue.add(sample_song)
        queue.next()
        queue.add(sample_song)
        assert list(fields(queue_embed(queue))) == [
            "Reproduciendo ahora",
            "Próximas canciones (1)",
        ]


class TestNowPlayingPanel:
    """Tests for NowPlayingPanel."""

    @pytest.fixture
    def vc(self, mock_voice_client: MagicMock, mock_author: MagicMock) -> MagicMock:
        """Voice client playing in the author's channel."""
        mock_voice_client.is_playing.return_value = True
        mock_voice_client.channel = mock_author.voice.channel
        mock_voice_client.source = PlaybackSource(discord.PCMAudio(BytesIO()))
        return mock_voice_client

    @pytest.fixture
    async def panel(
        self,
        mock_bot: MagicMock,
        mock_ctx: MagicMock,
        vc: MagicMock,
        sample_song: Song,
    ) -> AsyncIterator[NowPlayingPanel]:
        """Panel that has not been sent yet."""
        mock_ctx.voice_client = vc
        cog = MusicCog(mock_bot)
        panel = NowPlayingPanel(cog, mock_ctx, mock_ctx.guild.id, sample_song)
        yield panel
        await panel.close()

    async def test_start_sends_controls(
        self, panel: NowPlayingPanel, mock_ctx: MagicMock
    ) -> None:
        await panel.start(mock_ctx.channel)

        assert mock_ctx.channel.send.call_args.kwargs["view"] is panel
        assert [item.label for item in panel.children] == [  # type: ignore[attr-defined]
            "Pausar",
            "Saltar",
            "Bucle: off",
            "Ver cola",
        ]

    async def test_shows_next_song_unless_it_repeats(
        self, panel: NowPlayingPanel, sample_song: Song
    ) -> None:
        queue = panel._cog.queue_manager.get_queue(panel._guild_id)
        assert "A continuación" not in fields(panel._render())
        queue.add(sample_song)
        assert sample_song.title in (fields(panel._render())["A continuación"] or "")
        queue.loop = LoopMode.SONG
        assert "A continuación" not in fields(panel._render())

    async def test_song_ended_while_sending(
        self, panel: NowPlayingPanel, mock_ctx: MagicMock
    ) -> None:
        await panel.close()
        await panel.start(mock_ctx.channel)

        message = mock_ctx.channel.send.return_value
        assert message.edit.call_args.kwargs["view"] is None
        embed = message.edit.call_args.kwargs["embed"]
        assert embed.author.name == msg.PLAYER_FINISHED

    async def test_refresh_edits_only_on_change(
        self, panel: NowPlayingPanel, mock_ctx: MagicMock
    ) -> None:
        await panel.refresh()  # Not sent yet: nothing to edit
        await panel.start(mock_ctx.channel)
        message = mock_ctx.channel.send.return_value

        await panel.refresh()
        message.edit.assert_not_awaited()

        with patch.object(
            PlaybackSource, "position", new_callable=PropertyMock, return_value=60.0
        ):
            await panel.refresh()
        message.edit.assert_awaited_once()

    async def test_refreshes_periodically(
        self, panel: NowPlayingPanel, mock_ctx: MagicMock
    ) -> None:
        panel.refresh = AsyncMock(side_effect=panel.stop)  # type: ignore[method-assign]
        with patch("bot.now_playing.REFRESH_SECONDS", 0):
            await panel.start(mock_ctx.channel)
            assert panel._refresher is not None
            await asyncio.wait_for(panel._refresher, 1)
        panel.refresh.assert_awaited_once()

    @pytest.mark.parametrize(
        ("error", "finished"),
        [
            (NOT_FOUND, True),
            (SERVER_ERROR, False),
            (OSError("reset"), False),
            (aiohttp.ServerDisconnectedError(), False),
        ],
    )
    async def test_refresh_failure(
        self,
        panel: NowPlayingPanel,
        mock_ctx: MagicMock,
        vc: MagicMock,
        error: Exception,
        finished: bool,
    ) -> None:
        """A deleted message ends the panel; other failures may be temporary."""
        await panel.start(mock_ctx.channel)
        mock_ctx.channel.send.return_value.edit.side_effect = error
        vc.is_paused.return_value = True

        await panel.refresh()

        assert panel.is_finished() is finished

    async def test_pause_button_toggles(
        self, panel: NowPlayingPanel, mock_author: MagicMock, vc: MagicMock
    ) -> None:
        interaction = make_interaction(mock_author)
        vc.pause.side_effect = lambda: setattr(vc.is_paused, "return_value", True)

        await panel.pause_button.callback(interaction)
        vc.pause.assert_called_once()
        assert panel.pause_button.label == "Reanudar"
        embed = interaction.response.edit_message.call_args.kwargs["embed"]
        assert embed.author.name == msg.PLAYER_PAUSED
        assert str(panel.pause_button.emoji) == "▶️"

        await panel.pause_button.callback(interaction)
        vc.resume.assert_called_once()

    async def test_skip_button(
        self, panel: NowPlayingPanel, mock_author: MagicMock, vc: MagicMock
    ) -> None:
        interaction = make_interaction(mock_author)
        await panel.skip_button.callback(interaction)

        vc.stop.assert_called_once()
        assert interaction.response.send_message.call_args.args[0] in msg.SKIPPED

    async def test_loop_button_cycles(
        self, panel: NowPlayingPanel, mock_author: MagicMock
    ) -> None:
        interaction = make_interaction(mock_author)
        labels = []
        for _ in range(3):
            await panel.loop_button.callback(interaction)
            labels.append(panel.loop_button.label)
        assert labels == ["Bucle: canción", "Bucle: cola", "Bucle: off"]

    async def test_queue_button_is_private(
        self, panel: NowPlayingPanel, mock_author: MagicMock
    ) -> None:
        interaction = make_interaction(mock_author)
        await panel.queue_button.callback(interaction)
        assert interaction.response.send_message.call_args.kwargs["ephemeral"] is True

    @pytest.mark.parametrize("problem", ["idle", "no voice", "other channel"])
    async def test_controls_reject(
        self,
        panel: NowPlayingPanel,
        mock_author: MagicMock,
        vc: MagicMock,
        problem: str,
    ) -> None:
        if problem == "idle":
            vc.is_playing.return_value = False
        elif problem == "no voice":
            mock_author.voice = None
        else:
            vc.channel = MagicMock(spec=discord.VoiceChannel)
        interaction = make_interaction(mock_author)

        await panel.pause_button.callback(interaction)
        await panel.skip_button.callback(interaction)
        await panel.loop_button.callback(interaction)

        vc.pause.assert_not_called()
        vc.stop.assert_not_called()
        assert interaction.response.send_message.await_count == 3
        assert interaction.response.send_message.call_args.kwargs["ephemeral"] is True

    async def test_resume_button_applies_pending_seek(
        self,
        panel: NowPlayingPanel,
        mock_ctx: MagicMock,
        mock_author: MagicMock,
        vc: MagicMock,
        sample_song: Song,
    ) -> None:
        vc.is_paused.return_value = True
        panel._cog._pending_restarts[mock_ctx.guild.id] = (sample_song, 90.0)
        await panel.pause_button.callback(make_interaction(mock_author))
        vc.stop.assert_called_once()
        vc.resume.assert_not_called()

    @pytest.mark.parametrize("error", [NOT_FOUND, OSError("reset")])
    async def test_close_survives_failed_edit(
        self, panel: NowPlayingPanel, mock_ctx: MagicMock, error: Exception
    ) -> None:
        await panel.start(mock_ctx.channel)
        mock_ctx.channel.send.return_value.edit.side_effect = error
        await panel.close()
        assert panel.is_finished()


class TestSearchView:
    """Tests for SearchView."""

    @pytest.fixture
    def videos(self) -> list[dict]:
        """Two results, one of them with a very long title and live."""
        return [
            {"title": "A" * 300, "url": "https://a", "duration": 0, "uploader": "X"},
            {"title": "B", "url": "https://b", "duration": 60, "uploader": "Y"},
        ]

    async def test_options_fit_discord_limits(self, videos: list[dict]) -> None:
        view = SearchView(1, videos, AsyncMock())
        assert [len(option.label) for option in view.menu.options] == [100, 4]
        assert "En directo" in (view.embed.description or "")
        assert "01:00" in (view.embed.description or "")

    async def test_only_requester_can_choose(
        self, videos: list[dict], mock_author: MagicMock
    ) -> None:
        interaction = make_interaction(mock_author)
        assert await SearchView(mock_author.id, videos, AsyncMock()).interaction_check(
            interaction
        )
        assert not await SearchView(1, videos, AsyncMock()).interaction_check(
            interaction
        )
        interaction.response.send_message.assert_awaited_once_with(
            msg.ERROR_NOT_YOUR_SEARCH, ephemeral=True
        )

    async def test_choice_closes_menu_and_plays(
        self, videos: list[dict], mock_author: MagicMock
    ) -> None:
        on_choice = AsyncMock()
        view = SearchView(mock_author.id, videos, on_choice)
        interaction = make_interaction(mock_author)
        with patch.object(
            type(view.menu), "values", new_callable=PropertyMock, return_value=["1"]
        ):
            await view.menu.callback(interaction)

        on_choice.assert_awaited_once_with(videos[1])
        assert view.is_finished()
        assert interaction.response.edit_message.call_args.kwargs["view"] is None

    @pytest.mark.parametrize("error", [NOT_FOUND, OSError("reset")])
    async def test_timeout(self, videos: list[dict], error: Exception) -> None:
        view = SearchView(1, videos, AsyncMock())
        await view.on_timeout()  # Never sent

        view.message = MagicMock(spec=discord.Message)
        view.message.edit.side_effect = error
        await view.on_timeout()
        assert view.message.edit.call_args.kwargs["content"] == msg.SEARCH_EXPIRED
