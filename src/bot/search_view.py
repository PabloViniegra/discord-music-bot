"""Menu to choose one of several search results."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

import discord

from bot import messages as msg
from bot.embeds import duration_text
from bot.now_playing import EDIT_ERRORS
from bot.utils import truncate_string

logger = logging.getLogger("discord_bot.music")

SEARCH_TIMEOUT_SECONDS = 60.0


class SearchView(discord.ui.View):
    """Drop-down with search results that only the requester can use."""

    def __init__(
        self,
        requester_id: int,
        videos: list[dict[str, Any]],
        on_choice: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        """Initialize the menu.

        Args:
            requester_id: Discord ID of the user who searched
            videos: Search results
            on_choice: Called with the chosen result
        """
        super().__init__(timeout=SEARCH_TIMEOUT_SECONDS)
        self.message: discord.Message | None = None
        self._requester_id = requester_id
        self._videos = videos
        self._on_choice = on_choice
        self.embed = discord.Embed(
            title=msg.SEARCH_TITLE,
            description="\n".join(
                f"{i}. **[{truncate_string(video['title'], 100)}]({video['url']})** "
                f"({duration_text(video['duration'])})"
                for i, video in enumerate(videos, 1)
            ),
            color=discord.Color.blue(),
        )
        self.menu: discord.ui.Select[SearchView] = discord.ui.Select(
            placeholder=msg.SEARCH_PLACEHOLDER,
            options=[
                discord.SelectOption(
                    label=truncate_string(f"{i}. {video['title']}", 100),
                    description=truncate_string(video["uploader"], 100),
                    value=str(i - 1),
                )
                for i, video in enumerate(videos, 1)
            ],
        )
        self.menu.callback = self._choose  # type: ignore[method-assign]
        self.add_item(self.menu)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        """Reject anyone but the user who searched."""
        if interaction.user.id == self._requester_id:
            return True
        await interaction.response.send_message(
            msg.ERROR_NOT_YOUR_SEARCH, ephemeral=True
        )
        return False

    async def _choose(self, interaction: discord.Interaction) -> None:
        video = self._videos[int(self.menu.values[0])]
        self.stop()
        await interaction.response.edit_message(
            content=msg.format_message(msg.SEARCH_CHOSEN, title=video["title"]),
            embed=None,
            view=None,
        )
        await self._on_choice(video)

    async def on_timeout(self) -> None:
        """Remove the menu when nobody chooses."""
        if not self.message:
            return
        try:
            await self.message.edit(content=msg.SEARCH_EXPIRED, embed=None, view=None)
        except EDIT_ERRORS as e:
            logger.warning(f"Could not close an expired search: {e}")
