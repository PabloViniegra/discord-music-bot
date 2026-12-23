"""Embeds that describe songs and the queue."""

from __future__ import annotations

import discord

from bot.queue_manager import GuildQueue, LoopMode, Song
from bot.utils import format_duration, progress_bar, truncate_string

MAX_TITLE_LENGTH = 256  # Discord limit


def duration_text(seconds: int) -> str:
    """Format a song duration; live streams have none."""
    return format_duration(seconds) if seconds else "En directo"


def now_playing_embed(
    song: Song,
    *,
    title: str,
    position: float | None,
    speed: float,
    volume: float,
    loop: LoopMode,
    active: bool = True,
    paused: bool = False,
    next_song: Song | None = None,
) -> discord.Embed:
    """Describe the current song.

    Args:
        song: Current song
        title: Playback status, shown above the song title
        position: Elapsed seconds, or None if unknown
        speed: Playback speed multiplier
        volume: Volume percentage
        loop: Active loop mode
        active: Whether the song is still loaded in the player
        paused: Whether playback is paused
        next_song: Song that will play afterwards, if any

    Returns:
        Embed with the song, its progress and any non-default setting
    """
    if not active:
        color = discord.Color.dark_grey()
    elif paused:
        color = discord.Color.orange()
    else:
        color = discord.Color.green()

    embed = discord.Embed(
        title=truncate_string(song.title, MAX_TITLE_LENGTH), url=song.url, color=color
    )
    embed.set_author(name=title)
    if position is not None and song.duration:
        elapsed = min(int(position), song.duration)
        embed.description = (
            f"`{format_duration(elapsed)} {progress_bar(elapsed, song.duration)} "
            f"{format_duration(song.duration)}`"
        )
    else:
        embed.add_field(name="Duración", value=duration_text(song.duration))
    embed.add_field(name="Canal", value=song.uploader)
    embed.add_field(name="Solicitado por", value=song.requester)
    if speed != 1.0:
        embed.add_field(name="Velocidad", value=f"{speed}x")
    if volume != 100:
        embed.add_field(name="Volumen", value=f"{volume}%")
    if loop is not LoopMode.OFF:
        embed.add_field(name="Bucle", value=loop.value.capitalize())
    if next_song:
        embed.add_field(
            name="A continuación",
            value=f"**{truncate_string(next_song.title, 80)}** "
            f"({duration_text(next_song.duration)})",
            inline=False,
        )
    if song.thumbnail:
        if active:
            embed.set_image(url=song.thumbnail)
        else:
            # Finished songs stay in the chat, so they take less space
            embed.set_thumbnail(url=song.thumbnail)
    return embed


def added_embed(song: Song, title: str, position: int) -> discord.Embed:
    """Describe a song that has been added to the queue.

    Args:
        song: Added song
        title: Embed title
        position: Position in the queue, starting at 1

    Returns:
        Embed with the song and its position
    """
    embed = discord.Embed(
        title=title,
        description=f"**[{song.title}]({song.url})**",
        color=discord.Color.blue(),
    )
    embed.add_field(name="Puesto en la cola", value=str(position))
    embed.add_field(name="Duración", value=duration_text(song.duration))
    if song.thumbnail:
        embed.set_thumbnail(url=song.thumbnail)
    return embed


def queue_embed(queue: GuildQueue) -> discord.Embed:
    """List the current song and the next ten.

    Args:
        queue: Guild queue

    Returns:
        Embed with the queue
    """
    embed = discord.Embed(title="Cola de reproducción", color=discord.Color.purple())

    current = queue.current
    if current:
        embed.add_field(
            name="Reproduciendo ahora",
            value=f"**[{current.title}]({current.url})**\n"
            f"Duración: {duration_text(current.duration)} | "
            f"Solicitado por: {current.requester}",
            inline=False,
        )

    upcoming = queue.get_upcoming(10)
    if upcoming:
        embed.add_field(
            name=f"Próximas canciones ({queue.size})",
            value="\n".join(
                f"{i}. **{truncate_string(song.title, 50)}** ({duration_text(song.duration)})"
                for i, song in enumerate(upcoming, 1)
            ),
            inline=False,
        )
    return embed
