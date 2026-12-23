"""Now playing message with playback controls."""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

import aiohttp
import discord
from discord.ext import commands

from bot import messages as msg
from bot.embeds import queue_embed
from bot.queue_manager import LoopMode, Song

if TYPE_CHECKING:
    from bot.music_cog import MusicCog

logger = logging.getLogger("discord_bot.music")

REFRESH_SECONDS = 15.0
# discord.py lets connection failures through as they are
EDIT_ERRORS = (discord.HTTPException, aiohttp.ClientError, OSError)


class NowPlayingPanel(discord.ui.View):
    """Message for one song, with its progress and buttons to control it."""

    def __init__(
        self, cog: MusicCog, ctx: commands.Context, guild_id: int, song: Song
    ) -> None:
        """Initialize the panel.

        Args:
            cog: Music cog that owns the playback
            ctx: Context the song is playing in
            guild_id: Discord guild ID
            song: Song that has started
        """
        super().__init__(timeout=None)
        self.song = song
        self._cog = cog
        self._ctx = ctx
        self._guild_id = guild_id
        self._title = msg.get_random(msg.NOW_PLAYING)
        self._message: discord.Message | None = None
        self._shown: discord.Embed | None = None
        self._refresher: asyncio.Task[None] | None = None

    def _voice_client(self) -> discord.VoiceClient | None:
        vc = self._ctx.voice_client
        return vc if isinstance(vc, discord.VoiceClient) else None

    def _render(self) -> discord.Embed:
        """Update the buttons and build the embed for the current state."""
        vc = self._voice_client()
        loop = self._cog.queue_manager.get_queue(self._guild_id).loop
        paused = bool(vc and vc.is_paused())
        self.pause_button.label = "Reanudar" if paused else "Pausar"
        self.pause_button.emoji = "▶️" if paused else "⏸️"
        self.pause_button.style = (
            discord.ButtonStyle.success if paused else discord.ButtonStyle.primary
        )
        self.loop_button.label = f"Bucle: {loop.value}"
        self.loop_button.emoji = "🔂" if loop is LoopMode.SONG else "🔁"
        self.loop_button.style = (
            discord.ButtonStyle.secondary
            if loop is LoopMode.OFF
            else discord.ButtonStyle.success
        )
        self._shown = self._cog.build_now_playing_embed(
            self._guild_id, self.song, vc, self._title
        )
        return self._shown

    async def start(self, channel: discord.abc.Messageable) -> None:
        """Send the message and keep its progress up to date.

        Args:
            channel: Channel to send it to
        """
        self._message = await channel.send(embed=self._render(), view=self)
        if self.is_finished():
            # The song ended while the message was being sent
            await self.close()
            return
        self._refresher = asyncio.create_task(self._refresh_periodically())

    async def _refresh_periodically(self) -> None:
        while not self.is_finished():
            await asyncio.sleep(REFRESH_SECONDS)
            await self.refresh()

    async def refresh(self) -> None:
        """Edit the message if what it shows has changed."""
        if not self._message or self.is_finished():
            return
        shown = self._shown
        embed = self._render()
        if embed == shown:
            return
        try:
            await self._message.edit(embed=embed, view=self)
        except discord.NotFound:
            self.stop()  # Someone deleted the message
        except EDIT_ERRORS as e:
            logger.warning(f"Could not update the now playing message: {e}")

    async def close(self) -> None:
        """Remove the controls and leave the message as a record of the song."""
        self.stop()
        if self._refresher:
            self._refresher.cancel()
        if not self._message:
            return
        embed = self._cog.build_now_playing_embed(
            self._guild_id, self.song, None, msg.PLAYER_FINISHED
        )
        try:
            await self._message.edit(embed=embed, view=None)
        except EDIT_ERRORS as e:
            logger.warning(f"Could not close the now playing message: {e}")

    async def _authorize(
        self, interaction: discord.Interaction
    ) -> discord.VoiceClient | None:
        """Require an active song and a user in the bot's voice channel.

        Returns:
            Voice client if the user may control it, otherwise None
        """
        vc = self._voice_client()
        user = interaction.user
        error: str | None = None
        if not vc or not (vc.is_playing() or vc.is_paused()):
            error = msg.get_random(msg.ERROR_NOTHING_PLAYING)
        elif not isinstance(user, discord.Member) or not user.voice:
            error = msg.get_random(msg.ERROR_NOT_IN_VOICE)
        elif user.voice.channel != vc.channel:
            error = msg.ERROR_DIFFERENT_CHANNEL

        if error:
            await interaction.response.send_message(error, ephemeral=True)
            return None
        return vc

    @discord.ui.button(label="Pausar", emoji="⏸️", style=discord.ButtonStyle.primary)
    async def pause_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button[NowPlayingPanel],
    ) -> None:
        """Pause or resume the song."""
        del button
        vc = await self._authorize(interaction)
        if not vc:
            return
        if vc.is_paused():
            self._cog.resume_playback(self._guild_id, vc)
        else:
            vc.pause()
        await interaction.response.edit_message(embed=self._render(), view=self)

    @discord.ui.button(label="Saltar", emoji="⏭️", style=discord.ButtonStyle.secondary)
    async def skip_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button[NowPlayingPanel],
    ) -> None:
        """Skip the song."""
        del button
        vc = await self._authorize(interaction)
        if not vc:
            return
        self._cog.skip_current(self._guild_id, vc)
        await interaction.response.send_message(msg.get_random(msg.SKIPPED))

    @discord.ui.button(label="Bucle", emoji="🔁", style=discord.ButtonStyle.secondary)
    async def loop_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button[NowPlayingPanel],
    ) -> None:
        """Switch between no loop, song loop and queue loop."""
        del button
        if not await self._authorize(interaction):
            return
        self._cog.queue_manager.get_queue(self._guild_id).cycle_loop()
        await interaction.response.edit_message(embed=self._render(), view=self)

    @discord.ui.button(
        label="Ver cola", emoji="📜", style=discord.ButtonStyle.secondary
    )
    async def queue_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button[NowPlayingPanel],
    ) -> None:
        """Show the queue only to the user who asks."""
        del button
        queue = self._cog.queue_manager.get_queue(self._guild_id)
        await interaction.response.send_message(
            embed=queue_embed(queue), ephemeral=True
        )
