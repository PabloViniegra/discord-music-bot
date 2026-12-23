"""Music commands cog for the Discord bot."""

from __future__ import annotations

import asyncio
import logging
import time
from copy import copy
from typing import Any

import discord
from discord import app_commands
from discord.errors import ConnectionClosed
from discord.ext import commands

from bot import messages as msg
from bot.audio_source import PlaybackSource, create_audio_source, resolve_stream
from bot.embeds import added_embed, now_playing_embed, queue_embed
from bot.lyrics import LyricsError, find_lyrics, find_song_lyrics
from bot.now_playing import NowPlayingPanel
from bot.queue_manager import MAX_QUEUE_SIZE, LoopMode, QueueManager, Song
from bot.search_view import SearchView
from bot.utils import format_duration, parse_time, split_text, truncate_string
from bot.youtube_client import (
    AudioUnavailableError,
    SongNotFoundError,
    YouTubeClient,
    YouTubeError,
    fetch_suggestions,
    is_playlist_url,
)

logger = logging.getLogger("discord_bot.music")

# Consecutive autoplay songs without audio before giving up
MAX_AUTOPLAY_ATTEMPTS = 3
MIN_AUTOCOMPLETE_LENGTH = 2
MAX_CHOICES = 10
# Discord limits
MAX_CHOICE_LENGTH = 100
MAX_EMBED_TITLE = 256
MAX_EMBED_DESCRIPTION = 4096

LOOP_MODES = {
    "cancion": LoopMode.SONG,
    "canción": LoopMode.SONG,
    "cola": LoopMode.QUEUE,
    "off": LoopMode.OFF,
}
LOOP_MESSAGES = {
    LoopMode.OFF: msg.LOOP_DISABLED,
    LoopMode.SONG: msg.LOOP_ENABLED,
    LoopMode.QUEUE: msg.LOOP_QUEUE_ENABLED,
}


async def suggest_queries(
    interaction: discord.Interaction, current: str
) -> list[app_commands.Choice[str]]:
    """Autocomplete a song query with YouTube suggestions."""
    del interaction
    text = current.strip()
    if len(text) < MIN_AUTOCOMPLETE_LENGTH or text.startswith(("http://", "https://")):
        return []
    return [
        app_commands.Choice(name=suggestion, value=suggestion)
        for suggestion in (await fetch_suggestions(text))[:MAX_CHOICES]
        if len(suggestion) <= MAX_CHOICE_LENGTH
    ]


class MusicCog(commands.Cog):
    """Music playback commands."""

    def __init__(self, bot: commands.Bot) -> None:
        """Initialize the music cog.

        Args:
            bot: Discord bot instance
        """
        self.bot = bot
        self.queue_manager = QueueManager()
        self.youtube_client = YouTubeClient()
        # Playback speed per guild (1.0 = normal speed)
        self.playback_speeds: dict[int, float] = {}
        # Volume per guild (100 = default)
        self.volumes: dict[int, float] = {}
        # Pending current-song restart (speed change or seek) and its start position
        self._pending_restarts: dict[int, tuple[Song, float]] = {}
        # Message with playback controls per guild
        self._panels: dict[int, NowPlayingPanel] = {}
        # Guilds where related songs follow when the queue runs out
        self._autoplay_guilds: set[int] = set()
        self._autoplay_attempts: dict[int, int] = {}
        # Per-guild locks to serialize playback startup
        self._play_locks: dict[int, asyncio.Lock] = {}
        # Guilds currently preparing a song before vc.play() starts
        self._starting_playback: set[int] = set()
        # Monotonic counter incremented on stop/disconnect to cancel in-flight starts
        self._playback_generations: dict[int, int] = {}

    def cleanup_guild(self, guild_id: int) -> None:
        """Clear queue and transient playback state for a guild.

        Args:
            guild_id: Discord guild ID
        """
        queue = self.queue_manager.get_queue(guild_id)
        queue.clear()
        self._pending_restarts.pop(guild_id, None)
        self._starting_playback.discard(guild_id)
        self._playback_generations[guild_id] = (
            self._playback_generations.get(guild_id, 0) + 1
        )
        self._autoplay_attempts.pop(guild_id, None)
        self._close_panel(guild_id)

    def _generation(self, guild_id: int | None) -> int:
        """Get a number that changes when the guild stops or disconnects."""
        return self._playback_generations.get(guild_id, 0) if guild_id else 0

    async def _notify(self, ctx: commands.Context, text: str) -> None:
        """Send a message whose failure must not interrupt playback."""
        try:
            await ctx.send(text)
        except Exception as e:
            logger.error(f"Could not send a playback notice: {e}", exc_info=True)

    def _close_panel(self, guild_id: int) -> None:
        """Remove the controls from the guild's now playing message, if any."""
        panel = self._panels.pop(guild_id, None)
        if panel:
            asyncio.run_coroutine_threadsafe(panel.close(), self.bot.loop)

    async def _refresh_panel(self, guild_id: int) -> None:
        """Show the current playback state in the now playing message, if any."""
        panel = self._panels.get(guild_id)
        if panel:
            await panel.refresh()

    def resume_playback(self, guild_id: int, vc: discord.VoiceClient) -> None:
        """Resume a paused song, applying a restart requested while paused.

        Args:
            guild_id: Discord guild ID
            vc: Paused voice client
        """
        if guild_id in self._pending_restarts:
            # Stopping triggers the pending restart
            vc.stop()
        else:
            vc.resume()

    def skip_current(self, guild_id: int, vc: discord.VoiceClient) -> None:
        """Stop the current song so that the next one starts.

        Args:
            guild_id: Discord guild ID
            vc: Voice client that is playing or paused
        """
        self._pending_restarts.pop(guild_id, None)
        # Song loop would play the skipped song again
        self.queue_manager.get_queue(guild_id).skip_current()
        vc.stop()

    def build_now_playing_embed(
        self,
        guild_id: int,
        song: Song,
        vc: discord.VoiceClient | None,
        title: str,
    ) -> discord.Embed:
        """Describe the current song and playback state.

        Args:
            guild_id: Discord guild ID
            song: Current song
            vc: Voice client, or None if the song is no longer playing
            title: Playback status while the song is not paused

        Returns:
            Now playing embed
        """
        position: float | None = None
        if vc and isinstance(vc.source, PlaybackSource):
            position = vc.source.position
        paused = bool(vc and vc.is_paused())
        queue = self.queue_manager.get_queue(guild_id)
        upcoming = queue.get_upcoming(1)
        shows_next = vc and upcoming and queue.loop is not LoopMode.SONG
        return now_playing_embed(
            song,
            title=msg.PLAYER_PAUSED if paused else title,
            position=position,
            speed=self.playback_speeds.get(guild_id, 1.0),
            volume=self.volumes.get(guild_id, 100),
            loop=queue.loop,
            active=vc is not None,
            paused=paused,
            next_song=upcoming[0] if shows_next else None,
        )

    def _get_voice_client(self, ctx: commands.Context) -> discord.VoiceClient | None:
        """Get voice client with proper type narrowing.

        Args:
            ctx: Command context

        Returns:
            VoiceClient or None
        """
        vc = ctx.voice_client
        if isinstance(vc, discord.VoiceClient):
            return vc
        return None

    async def _validate_voice_control(
        self, ctx: commands.Context
    ) -> discord.VoiceClient | None:
        """Validate that the bot is in voice and the author is in the same channel.

        Args:
            ctx: Command context

        Returns:
            VoiceClient if valid, otherwise None
        """
        vc = self._get_voice_client(ctx)
        if not vc:
            await ctx.send(msg.ERROR_BOT_NOT_IN_VOICE)
            return None

        if (
            not isinstance(ctx.author, discord.Member)
            or not ctx.author.voice
            or not ctx.author.voice.channel
        ):
            await ctx.send(msg.get_random(msg.ERROR_NOT_IN_VOICE))
            return None

        if vc.channel != ctx.author.voice.channel:
            await ctx.send(msg.ERROR_DIFFERENT_CHANNEL)
            return None

        return vc

    async def _check_same_voice_if_connected(self, ctx: commands.Context) -> bool:
        """If the bot is connected to voice, require the author to be in the same channel.

        Args:
            ctx: Command context

        Returns:
            True if allowed to proceed, False otherwise
        """
        if not self._get_voice_client(ctx):
            return True
        return (await self._validate_voice_control(ctx)) is not None

    async def _ensure_voice(self, ctx: commands.Context) -> discord.VoiceClient | None:
        """Ensure bot is connected to a voice channel.

        Args:
            ctx: Command context

        Returns:
            Voice client or None if connection failed
        """
        # Check if author is a Member (not User) and has voice state
        if not isinstance(ctx.author, discord.Member) or not ctx.author.voice:
            await ctx.send(msg.get_random(msg.ERROR_NOT_IN_VOICE))
            return None

        # Get or create voice client
        if ctx.voice_client:
            # Bot is already connected
            if ctx.voice_client.channel != ctx.author.voice.channel:
                await ctx.send(msg.ERROR_DIFFERENT_CHANNEL)
                return None
            # Type narrow to VoiceClient
            vc = ctx.voice_client
            if isinstance(vc, discord.VoiceClient):
                return vc
            return None

        # Connect to user's voice channel
        user_channel = ctx.author.voice.channel
        if not user_channel:
            await ctx.send(msg.get_random(msg.ERROR_NOT_IN_VOICE))
            return None

        try:
            voice_client: discord.VoiceProtocol = await user_channel.connect(
                reconnect=False, timeout=30.0
            )
            logger.info(f"Connected to voice channel: {user_channel.name}")
            await ctx.send(msg.get_random(msg.CONNECTED_VOICE))
            # Type narrow to VoiceClient
            if isinstance(voice_client, discord.VoiceClient):
                return voice_client
            return None
        except ConnectionClosed as e:
            if e.code == 4017:
                logger.warning(
                    "Voice connection rejected by Discord (code=%s, E2EE/DAVE required)",
                    e.code,
                )
                await ctx.send(msg.ERROR_VOICE_E2EE_REQUIRED)
            else:
                logger.error(
                    "Voice websocket closed while connecting (code=%s)",
                    e.code,
                    exc_info=True,
                )
                await ctx.send(msg.ERROR_UNEXPECTED)
            return None
        except TimeoutError:
            logger.error("Timed out while connecting to voice channel")
            await ctx.send(msg.ERROR_UNEXPECTED)
            return None
        except discord.ClientException as e:
            logger.error(f"Failed to connect to voice channel: {e}")
            await ctx.send(msg.ERROR_UNEXPECTED)
            return None
        except Exception as e:
            logger.error(f"Unexpected error connecting to voice: {e}", exc_info=True)
            await ctx.send(msg.ERROR_UNEXPECTED)
            return None

    def _play_next(self, ctx: commands.Context) -> None:
        """Play the next song in the queue.

        Args:
            ctx: Command context
        """
        if not ctx.voice_client or not isinstance(
            ctx.voice_client, discord.VoiceClient
        ):
            return

        if not ctx.guild:
            return

        queue = self.queue_manager.get_queue(ctx.guild.id)
        next_song = queue.next()

        if not next_song:
            logger.info(f"Queue finished for guild {ctx.guild.id}")
            if ctx.guild.id in self._autoplay_guilds and queue.last_played:
                self._starting_playback.add(ctx.guild.id)
                asyncio.run_coroutine_threadsafe(
                    self._autoplay_next(ctx, ctx.guild.id, queue.last_played),
                    self.bot.loop,
                )
            return

        self._starting_playback.add(ctx.guild.id)

        # Play the song asynchronously
        asyncio.run_coroutine_threadsafe(
            self._play_song_async(ctx, next_song), self.bot.loop
        )

    async def _autoplay_next(
        self, ctx: commands.Context, guild_id: int, seed: Song
    ) -> None:
        """Continue with a song related to the last one played.

        Args:
            ctx: Command context
            guild_id: Discord guild ID
            seed: Song to look for related ones
        """
        generation = self._generation(guild_id)
        queue = self.queue_manager.get_queue(guild_id)
        attempts = self._autoplay_attempts.get(guild_id, 0)

        related: list[dict[str, Any]] = []
        if attempts < MAX_AUTOPLAY_ATTEMPTS:
            try:
                related = await self.youtube_client.get_related(seed.url)
            except YouTubeError:
                pass  # Already logged; reported below as nothing found

        if self._generation(guild_id) != generation:
            return  # Stopped or disconnected meanwhile
        self._starting_playback.discard(guild_id)

        # Someone may have queued a song meanwhile, and it goes first
        if queue.is_empty:
            video = next(
                (v for v in related if not queue.was_played_recently(v["url"])), None
            )
            if video is None:
                self._autoplay_attempts.pop(guild_id, None)
                await self._notify(ctx, msg.ERROR_AUTOPLAY_EMPTY)
                return
            # Remembered now so that a song that fails is not chosen again
            queue.remember(video["url"])
            self._autoplay_attempts[guild_id] = attempts + 1
            queue.add(self._create_song(video, msg.AUTOPLAY_REQUESTER))

        self._play_next(ctx)

    async def _play_song_async(
        self, ctx: commands.Context, song: Song, start: float = 0.0
    ) -> None:
        """Play a song asynchronously (handles URL refresh).

        Args:
            ctx: Command context
            song: Song to play
            start: Position where playback begins, in seconds
        """
        guild_id = ctx.guild.id if ctx.guild else None
        lock = (
            self._play_locks.setdefault(guild_id, asyncio.Lock())
            if guild_id is not None
            else asyncio.Lock()
        )
        # Read before waiting for the lock, so that a stop meanwhile cancels this song
        generation = self._generation(guild_id)
        started = False
        should_play_next = False

        async with lock:
            if self._generation(guild_id) != generation:
                return
            audio_source: PlaybackSource | None = None
            loop = asyncio.get_running_loop()
            try:
                # Check if Opus is loaded
                if not discord.opus.is_loaded():
                    logger.error("OPUS NOT LOADED - Cannot play audio")
                    await self._notify(
                        ctx,
                        "No puedo reproducir audio porque falta la biblioteca Opus.",
                    )
                    return

                vc = self._get_voice_client(ctx)
                if not vc:
                    logger.error("Voice client not available")
                    return

                logger.info(f"Preparing to play: {song.title}")
                logger.info(f"Using URL: {song.url}")

                audio_source = await self._build_audio_source(song, guild_id, start)
                if audio_source is None:
                    should_play_next = True
                    await self._notify(
                        ctx, f"No pude preparar el audio de **{song.title}**."
                    )
                else:
                    # Re-check voice client and playback state after awaiting stream extraction
                    vc = self._get_voice_client(ctx)
                    cancelled = self._generation(guild_id) != generation
                    if not vc or cancelled or vc.is_playing() or vc.is_paused():
                        logger.warning(
                            "Aborting playback start for %s (connected=%s, cancelled=%s)",
                            song.title,
                            vc is not None,
                            cancelled,
                        )
                        audio_source.cleanup()
                        return

                    if guild_id is not None:
                        queue = self.queue_manager.get_queue(guild_id)

                        def on_audio_started() -> None:
                            queue.mark_played(song)
                            self._autoplay_attempts.pop(guild_id, None)

                        def on_first_frame() -> None:
                            loop.call_soon_threadsafe(on_audio_started)

                        audio_source.on_first_frame = on_first_frame

                    # Play the song
                    source = audio_source

                    def advance(error: Exception | None) -> None:
                        if self._generation(guild_id) != generation:
                            return  # Stopped or disconnected: nothing may follow
                        had_audio = source.on_first_frame is None
                        self._after_play(ctx, error, had_audio=had_audio)

                    def finish(error: Exception | None) -> None:
                        # Runs in the audio thread, but the queue belongs to the loop
                        loop.call_soon_threadsafe(advance, error)

                    vc.play(source, after=finish)
                    started = True

                    logger.info(f"Started playback: {song.title}")
                    logger.info(f"Voice client is playing: {vc.is_playing()}")
                    logger.info(f"Voice client is paused: {vc.is_paused()}")

            except Exception as e:
                if audio_source is not None:
                    audio_source.cleanup()
                logger.error(f"Error playing song: {e}", exc_info=True)
                should_play_next = True
                await self._notify(ctx, f"No pude reproducir **{song.title}**.")
            finally:
                # After a stop the mark belongs to whatever was requested next
                if guild_id is not None and self._generation(guild_id) == generation:
                    self._starting_playback.discard(guild_id)

        if started:
            # Outside the lock: a slow message must not hold back the next song
            await self._announce_now_playing(ctx, song, guild_id)
        elif should_play_next and self._generation(guild_id) == generation:
            if guild_id is not None:
                queue = self.queue_manager.get_queue(guild_id)
                if queue.current is song:
                    # Loop mode would retry the failed song forever
                    queue.drop_current()
            self._play_next(ctx)

    async def _announce_now_playing(
        self, ctx: commands.Context, song: Song, guild_id: int | None
    ) -> None:
        """Send the now playing message, or update it if the song was restarted.

        It goes to the channel and not to ``ctx``: messages that answer a slash
        command cannot be edited after 15 minutes.

        The song is already playing, so a failure here is only logged: it must
        not advance the queue.

        Args:
            ctx: Command context
            song: Song that has started
            guild_id: Discord guild ID, if any
        """
        try:
            if guild_id is None:
                return
            panel = self._panels.get(guild_id)
            if panel and panel.song is song:
                await panel.refresh()
                return
            self._close_panel(guild_id)
            panel = NowPlayingPanel(self, ctx, guild_id, song)
            self._panels[guild_id] = panel
            await panel.start(ctx.channel)
        except Exception as e:
            logger.error(f"Failed to announce {song.title}: {e}", exc_info=True)

    async def _build_audio_source(
        self, song: Song, guild_id: int | None, start: float = 0.0
    ) -> PlaybackSource | None:
        """Resolve the stream and apply the current guild settings."""
        try:
            stream = await resolve_stream(
                song, self.youtube_client.get_fresh_stream_url
            )
            if stream is None:
                return None

            speed = (
                self.playback_speeds.get(guild_id, 1.0) if guild_id is not None else 1.0
            )
            volume = self.volumes.get(guild_id, 100) if guild_id is not None else 100
            return create_audio_source(
                *stream, speed=speed, volume=volume / 100.0, start=start
            )
        except Exception as e:
            logger.error(f"Failed to build audio source: {e}", exc_info=True)
            return None

    def _after_play(
        self,
        ctx: commands.Context,
        error: Exception | None,
        *,
        had_audio: bool = True,
    ) -> None:
        """Callback after a song finishes playing.

        Args:
            ctx: Command context
            error: Error if playback failed
            had_audio: False if the song ended before producing any audio
        """
        if error:
            logger.error(f"Playback error in after callback: {error}", exc_info=True)
            logger.error(f"   Error type: {type(error).__name__}")
            logger.error(f"   Error args: {error.args}")
        else:
            logger.info("Song finished playing normally")

        if ctx.guild:
            restart = self._pending_restarts.pop(ctx.guild.id, None)
            if restart:
                logger.info("Restarting current song in guild %s", ctx.guild.id)
                self._starting_playback.add(ctx.guild.id)
                asyncio.run_coroutine_threadsafe(
                    self._play_song_async(ctx, *restart), self.bot.loop
                )
                return

            self._close_panel(ctx.guild.id)
            if not had_audio:
                # Loop mode would restart a dead stream forever
                self.queue_manager.get_queue(ctx.guild.id).drop_current()

        # Play next song
        self._play_next(ctx)

    @commands.hybrid_command(name="play", aliases=["p"])  # type: ignore[arg-type]
    @commands.cooldown(3, 10.0, commands.BucketType.user)
    @app_commands.rename(query="canción")
    @app_commands.describe(query="Nombre, enlace de YouTube o playlist")
    @app_commands.autocomplete(query=suggest_queries)
    async def play(self, ctx: commands.Context, *, query: str) -> None:
        """Reproduce una canción o una playlist de YouTube."""
        await self._request(ctx, query)

    @commands.hybrid_command(name="playnext", aliases=["pn"])  # type: ignore[arg-type]
    @commands.cooldown(3, 10.0, commands.BucketType.user)
    @app_commands.rename(query="canción")
    @app_commands.describe(query="Nombre, enlace de YouTube o playlist")
    @app_commands.autocomplete(query=suggest_queries)
    async def playnext(self, ctx: commands.Context, *, query: str) -> None:
        """Pone una canción la primera de la cola."""
        await self._request(ctx, query, at_front=True)

    @commands.hybrid_command(name="search", aliases=["buscar"])  # type: ignore[arg-type]
    @commands.cooldown(3, 10.0, commands.BucketType.user)
    @app_commands.rename(query="canción")
    @app_commands.describe(query="Qué buscar en YouTube")
    @app_commands.autocomplete(query=suggest_queries)
    async def search(self, ctx: commands.Context, *, query: str) -> None:
        """Busca en YouTube y te deja elegir entre cinco resultados."""
        async with ctx.typing():
            try:
                videos = await self.youtube_client.search(query)
            except YouTubeError:
                await ctx.send(msg.ERROR_UNEXPECTED)
                return
            if not videos:
                await ctx.send(msg.get_random(msg.ERROR_VIDEO_NOT_FOUND))
                return

            async def enqueue(video: dict[str, Any]) -> None:
                voice_client = await self._ensure_voice(ctx)
                if voice_client:
                    song = self._create_song(video, str(ctx.author))
                    await self._enqueue_song(ctx, voice_client, song)

            view = SearchView(ctx.author.id, videos, enqueue)
            view.message = await ctx.send(embed=view.embed, view=view)

    async def _request(
        self, ctx: commands.Context, query: str, *, at_front: bool = False
    ) -> None:
        """Join the author's voice channel and queue what they ask for.

        Args:
            ctx: Command context
            query: Song name, video URL or playlist URL
            at_front: Place it before the waiting songs
        """
        # Connecting may take longer than the 3 seconds a slash command can wait
        await ctx.defer()
        voice_client = await self._ensure_voice(ctx)
        if not voice_client:
            return

        async with ctx.typing():
            if is_playlist_url(query):
                await self._enqueue_playlist(ctx, voice_client, query, at_front)
                return

            try:
                video_info = await self.youtube_client.extract_info(query)
            except SongNotFoundError:
                await ctx.send(msg.get_random(msg.ERROR_VIDEO_NOT_FOUND))
                return
            except AudioUnavailableError:
                await ctx.send(msg.ERROR_AUDIO_UNAVAILABLE)
                return
            except YouTubeError:
                await ctx.send(msg.ERROR_UNEXPECTED)
                return

            song = self._create_song(video_info, str(ctx.author))
            await self._enqueue_song(ctx, voice_client, song, at_front=at_front)

    @staticmethod
    def _create_song(video: dict[str, Any], requester: str) -> Song:
        """Create a song from a video, whose audio URL may still be unknown."""
        audio_url = video.get("audio_url", "")
        return Song(
            title=video["title"],
            url=video["url"],
            audio_url=audio_url,
            duration=video["duration"],
            thumbnail=video["thumbnail"],
            uploader=video["uploader"],
            requester=requester,
            http_headers=video.get("http_headers"),
            extracted_at=time.monotonic() if audio_url else None,
        )

    def _start_if_idle(
        self, ctx: commands.Context, guild_id: int, voice_client: discord.VoiceClient
    ) -> bool:
        """Start the queue unless a song is playing, paused or being prepared.

        Returns:
            True if the next song is starting
        """
        if (
            voice_client.is_playing()
            or voice_client.is_paused()
            or guild_id in self._starting_playback
        ):
            return False
        self._play_next(ctx)
        return True

    async def _enqueue_playlist(
        self,
        ctx: commands.Context,
        voice_client: discord.VoiceClient,
        url: str,
        at_front: bool,
    ) -> None:
        if not ctx.guild:
            await ctx.send(msg.ERROR_UNEXPECTED)
            return

        queue = self.queue_manager.get_queue(ctx.guild.id)
        if queue.is_full:
            await ctx.send(msg.ERROR_QUEUE_FULL)
            return

        try:
            # More than fit, to make up for private videos and know if some are left
            videos = await self.youtube_client.get_playlist(url, MAX_QUEUE_SIZE * 2)
        except YouTubeError:
            videos = []
        if not videos:
            await ctx.send(msg.ERROR_PLAYLIST_UNAVAILABLE)
            return

        songs = [self._create_song(video, str(ctx.author)) for video in videos]
        added = queue.add_many(songs, at_front=at_front)
        self._start_if_idle(ctx, ctx.guild.id, voice_client)

        text = msg.format_message(msg.PLAYLIST_ADDED, count=added)
        if added < len(songs):
            text += msg.format_message(msg.PLAYLIST_TRUNCATED, limit=MAX_QUEUE_SIZE)
        await ctx.send(text)

    async def _enqueue_song(
        self,
        ctx: commands.Context,
        voice_client: discord.VoiceClient,
        song: Song,
        *,
        at_front: bool = False,
    ) -> None:
        if not ctx.guild:
            await ctx.send(msg.ERROR_UNEXPECTED)
            return

        queue = self.queue_manager.get_queue(ctx.guild.id)
        if queue.is_full:
            await ctx.send(msg.ERROR_QUEUE_FULL)
            return
        queue.add_many([song], at_front=at_front)

        if self._start_if_idle(ctx, ctx.guild.id, voice_client):
            if ctx.interaction:
                # A slash command must be answered; the panel is a separate message
                await ctx.send(msg.format_message(msg.PREPARING_SONG, title=song.title))
            return

        position = 1 if at_front else queue.size
        await ctx.send(
            embed=added_embed(song, msg.get_random(msg.ADDED_TO_QUEUE), position)
        )

    @commands.hybrid_command(name="repeat")  # type: ignore[arg-type]
    async def repeat(self, ctx: commands.Context) -> None:
        """Vuelve a poner en cola la última canción que ha sonado."""
        if not ctx.guild:
            return

        last_played = self.queue_manager.get_queue(ctx.guild.id).last_played
        if last_played is None:
            await ctx.send(msg.ERROR_NO_LAST_PLAYED)
            return

        await ctx.defer()
        voice_client = await self._ensure_voice(ctx)
        if voice_client is None:
            return

        song = copy(last_played)
        song.requester = str(ctx.author)
        await self._enqueue_song(ctx, voice_client, song)

    @commands.hybrid_command(name="pause")  # type: ignore[arg-type]
    async def pause(self, ctx: commands.Context) -> None:
        """Pausa la canción actual."""
        vc = await self._validate_voice_control(ctx)
        if not vc:
            return

        if vc.is_paused():
            await ctx.send(msg.ERROR_ALREADY_PAUSED)
            return

        if not vc.is_playing():
            await ctx.send(msg.get_random(msg.ERROR_NOTHING_PLAYING))
            return

        vc.pause()
        await ctx.send(msg.get_random(msg.PAUSED))
        if ctx.guild:
            await self._refresh_panel(ctx.guild.id)
            logger.info(f"Playback paused in guild {ctx.guild.id}")

    @commands.hybrid_command(name="resume")  # type: ignore[arg-type]
    async def resume(self, ctx: commands.Context) -> None:
        """Reanuda la canción actual."""
        vc = await self._validate_voice_control(ctx)
        if not vc:
            return

        if not vc.is_paused():
            await ctx.send(msg.ERROR_NOT_PAUSED)
            return

        if not ctx.guild:
            return

        self.resume_playback(ctx.guild.id, vc)
        await ctx.send(msg.get_random(msg.RESUMED))
        await self._refresh_panel(ctx.guild.id)
        logger.info(f"Playback resumed in guild {ctx.guild.id}")

    @commands.hybrid_command(name="skip", aliases=["s"])  # type: ignore[arg-type]
    async def skip(self, ctx: commands.Context) -> None:
        """Salta la canción actual."""
        vc = await self._validate_voice_control(ctx)
        if not vc:
            return

        if not vc.is_playing() and not vc.is_paused():
            await ctx.send(msg.get_random(msg.ERROR_NOTHING_PLAYING))
            return

        if not ctx.guild:
            return

        self.skip_current(ctx.guild.id, vc)
        await ctx.send(msg.get_random(msg.SKIPPED))
        logger.info(f"Song skipped in guild {ctx.guild.id}")

    @commands.hybrid_command(name="stop")  # type: ignore[arg-type]
    async def stop(self, ctx: commands.Context) -> None:
        """Detiene la reproducción y limpia la cola."""
        vc = await self._validate_voice_control(ctx)
        if not vc:
            return

        if not ctx.guild:
            return

        # Clear queue
        self.cleanup_guild(ctx.guild.id)

        # Stop playback
        if vc.is_playing() or vc.is_paused():
            vc.stop()

        await ctx.send(msg.get_random(msg.STOPPED))
        logger.info(f"Playback stopped and queue cleared in guild {ctx.guild.id}")

    @commands.hybrid_command(name="queue", aliases=["q"])  # type: ignore[arg-type]
    async def queue(self, ctx: commands.Context) -> None:
        """Muestra la cola de reproducción actual."""
        if not ctx.guild:
            return

        queue = self.queue_manager.get_queue(ctx.guild.id)
        if not queue.current and queue.is_empty:
            await ctx.send(msg.get_random(msg.QUEUE_EMPTY))
            return

        await ctx.send(embed=queue_embed(queue))

    @commands.hybrid_command(name="nowplaying", aliases=["np"])  # type: ignore[arg-type]
    async def nowplaying(self, ctx: commands.Context) -> None:
        """Muestra la canción que se está reproduciendo actualmente."""
        if not ctx.guild:
            return

        queue = self.queue_manager.get_queue(ctx.guild.id)
        current = queue.current

        if not current:
            await ctx.send(msg.get_random(msg.ERROR_NOTHING_PLAYING))
            return

        embed = self.build_now_playing_embed(
            ctx.guild.id,
            current,
            self._get_voice_client(ctx),
            msg.get_random(msg.NOW_PLAYING),
        )
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="lyrics", aliases=["letra"])  # type: ignore[arg-type]
    @commands.cooldown(3, 10.0, commands.BucketType.user)
    @app_commands.rename(query="canción")
    @app_commands.describe(query="Artista y título. Vacío para la canción que suena")
    async def lyrics(self, ctx: commands.Context, *, query: str | None = None) -> None:
        """Muestra la letra de la canción actual o de la que pidas."""
        if not ctx.guild:
            return

        current = self.queue_manager.get_queue(ctx.guild.id).current
        async with ctx.typing():
            try:
                if query:
                    lyrics = await find_lyrics(query)
                elif current:
                    lyrics = await find_song_lyrics(
                        current.title, current.uploader, current.duration
                    )
                else:
                    await ctx.send(msg.ERROR_LYRICS_NO_SONG)
                    return
            except LyricsError:
                await ctx.send(msg.ERROR_LYRICS_UNAVAILABLE)
                return

            if not lyrics:
                await ctx.send(msg.ERROR_LYRICS_NOT_FOUND)
                return

            title = truncate_string(
                f"{lyrics.artist} - {lyrics.title}", MAX_EMBED_TITLE
            )
            for chunk in split_text(lyrics.text, MAX_EMBED_DESCRIPTION):
                await ctx.send(
                    embed=discord.Embed(
                        title=title, description=chunk, color=discord.Color.gold()
                    )
                )

    @commands.hybrid_command(name="disconnect", aliases=["dc", "leave"])  # type: ignore[arg-type]
    async def disconnect(self, ctx: commands.Context) -> None:
        """Desconecta el bot del canal de voz."""
        vc = await self._validate_voice_control(ctx)
        if not vc:
            return

        if not ctx.guild:
            return

        # Clear queue and transient state
        self.cleanup_guild(ctx.guild.id)

        # Disconnect
        await ctx.defer()
        await vc.disconnect(force=False)
        await ctx.send(msg.get_random(msg.DISCONNECTED))
        logger.info(f"Disconnected from voice in guild {ctx.guild.id}")

    @commands.hybrid_command(name="loop")  # type: ignore[arg-type]
    @app_commands.rename(mode="modo")
    @app_commands.describe(mode="Qué repetir. Sin modo, activa o quita el bucle")
    @app_commands.choices(
        mode=[
            app_commands.Choice(name=mode.value, value=mode.value) for mode in LoopMode
        ]
    )
    async def loop(self, ctx: commands.Context, mode: str | None = None) -> None:
        """Repite la canción actual o la cola entera."""
        if not ctx.guild:
            return

        if not await self._check_same_voice_if_connected(ctx):
            return

        queue = self.queue_manager.get_queue(ctx.guild.id)
        if mode is None:
            queue.toggle_loop()
        elif mode.lower() in LOOP_MODES:
            queue.loop = LOOP_MODES[mode.lower()]
        else:
            await ctx.send(msg.ERROR_INVALID_LOOP)
            return

        await ctx.send(LOOP_MESSAGES[queue.loop])
        await self._refresh_panel(ctx.guild.id)

    @commands.hybrid_command(name="shuffle", aliases=["mix"])  # type: ignore[arg-type]
    async def shuffle(self, ctx: commands.Context) -> None:
        """Cambia al azar el orden de las canciones en espera."""
        if not ctx.guild:
            return

        if not await self._check_same_voice_if_connected(ctx):
            return

        queue = self.queue_manager.get_queue(ctx.guild.id)

        if queue.is_empty:
            await ctx.send(msg.ERROR_QUEUE_EMPTY)
            return

        queue.shuffle()
        await ctx.send(msg.get_random(msg.SHUFFLE_DONE))
        logger.info(f"Queue shuffled in guild {ctx.guild.id}")

    @commands.hybrid_command(name="clear", aliases=["clr"])  # type: ignore[arg-type]
    async def clear(self, ctx: commands.Context) -> None:
        """Vacía la cola de canciones en espera."""
        if not ctx.guild:
            return

        if not await self._check_same_voice_if_connected(ctx):
            return

        queue = self.queue_manager.get_queue(ctx.guild.id)

        if queue.is_empty:
            await ctx.send(msg.ERROR_QUEUE_EMPTY)
            return

        queue_size = queue.size
        queue.clear_upcoming()

        await ctx.send(f"{msg.QUEUE_CLEARED} ({queue_size} canciones eliminadas)")
        logger.info(f"Queue cleared in guild {ctx.guild.id}")

    @commands.hybrid_command(name="remove", aliases=["rm"])  # type: ignore[arg-type]
    @app_commands.rename(index="posición")
    @app_commands.describe(index="Posición en la cola")
    async def remove(self, ctx: commands.Context, index: int) -> None:
        """Quita de la cola la canción que ocupa esa posición."""
        if not ctx.guild:
            return

        if not await self._check_same_voice_if_connected(ctx):
            return

        queue = self.queue_manager.get_queue(ctx.guild.id)

        if queue.is_empty:
            await ctx.send(msg.ERROR_QUEUE_EMPTY)
            return

        # Convert to 0-based index
        removed_song = queue.remove(index - 1)

        if removed_song:
            await ctx.send(f"{msg.SONG_REMOVED} **{removed_song.title}**")
            logger.info(f"Removed song at index {index} in guild {ctx.guild.id}")
        else:
            await ctx.send(msg.ERROR_INVALID_INDEX)

    @commands.hybrid_command(name="move", aliases=["mv"])  # type: ignore[arg-type]
    @app_commands.rename(origin="desde", destination="hasta")
    @app_commands.describe(
        origin="Posición actual en la cola", destination="Posición nueva"
    )
    async def move(self, ctx: commands.Context, origin: int, destination: int) -> None:
        """Cambia de posición una canción de la cola."""
        if not ctx.guild:
            return

        if not await self._check_same_voice_if_connected(ctx):
            return

        queue = self.queue_manager.get_queue(ctx.guild.id)
        song = queue.move(origin - 1, destination - 1)
        if not song:
            await ctx.send(msg.ERROR_INVALID_INDEX)
            return

        await ctx.send(
            msg.format_message(msg.SONG_MOVED, title=song.title, position=destination)
        )

    @commands.hybrid_command(name="skipto", aliases=["jump"])  # type: ignore[arg-type]
    @app_commands.rename(index="posición")
    @app_commands.describe(index="Posición en la cola")
    async def skipto(self, ctx: commands.Context, index: int) -> None:
        """Salta directamente a una canción de la cola."""
        vc = await self._validate_voice_control(ctx)
        if not vc or not ctx.guild:
            return

        if not vc.is_playing() and not vc.is_paused():
            await ctx.send(msg.get_random(msg.ERROR_NOTHING_PLAYING))
            return

        song = self.queue_manager.get_queue(ctx.guild.id).skip_to(index - 1)
        if not song:
            await ctx.send(msg.ERROR_INVALID_INDEX)
            return

        self._pending_restarts.pop(ctx.guild.id, None)
        vc.stop()
        await ctx.send(msg.format_message(msg.SKIPPED_TO, title=song.title))

    @commands.hybrid_command(name="seek")  # type: ignore[arg-type]
    @app_commands.rename(position="momento")
    @app_commands.describe(position="Por ejemplo 90, 1:30 o 1:02:03")
    async def seek(self, ctx: commands.Context, position: str) -> None:
        """Va a un momento concreto de la canción actual."""
        vc = await self._validate_voice_control(ctx)
        if not vc or not ctx.guild:
            return

        song = self.queue_manager.get_queue(ctx.guild.id).current
        if not song or not (vc.is_playing() or vc.is_paused()):
            await ctx.send(msg.get_random(msg.ERROR_NOTHING_PLAYING))
            return

        seconds = parse_time(position)
        if seconds is None:
            await ctx.send(msg.ERROR_INVALID_TIME)
            return
        if not song.duration:
            await ctx.send(msg.ERROR_SEEK_LIVE)
            return
        if seconds >= song.duration:
            await ctx.send(
                msg.format_message(
                    msg.ERROR_SEEK_OUT_OF_RANGE,
                    duration=format_duration(song.duration),
                )
            )
            return

        self._pending_restarts[ctx.guild.id] = (song, float(seconds))
        # A paused song stays paused and moves on !resume
        paused = vc.is_paused()
        if not paused:
            vc.stop()
        await ctx.send(
            msg.format_message(
                msg.SEEK_ON_RESUME if paused else msg.SEEK_DONE,
                time=format_duration(seconds),
            )
        )

    @commands.hybrid_command(name="autoplay", aliases=["ap"])  # type: ignore[arg-type]
    async def autoplay(self, ctx: commands.Context) -> None:
        """Sigue con canciones parecidas cuando se acaba la cola."""
        if not ctx.guild:
            return

        if not await self._check_same_voice_if_connected(ctx):
            return

        if ctx.guild.id in self._autoplay_guilds:
            self._autoplay_guilds.remove(ctx.guild.id)
            await ctx.send(msg.AUTOPLAY_DISABLED)
        else:
            self._autoplay_guilds.add(ctx.guild.id)
            await ctx.send(msg.AUTOPLAY_ENABLED)

    @commands.hybrid_command(name="speed", aliases=["tempo"])  # type: ignore[arg-type]
    @app_commands.rename(speed_value="velocidad")
    @app_commands.describe(speed_value="Entre 0.25 y 2.0")
    async def speed(self, ctx: commands.Context, speed_value: float) -> None:
        """Cambia la velocidad de reproducción."""
        if not ctx.guild:
            return

        if not await self._check_same_voice_if_connected(ctx):
            return

        # Validate speed range
        if not 0.25 <= speed_value <= 2.0:
            await ctx.send(msg.ERROR_INVALID_SPEED)
            return

        # Store speed for this guild
        self.playback_speeds[ctx.guild.id] = speed_value

        queue = self.queue_manager.get_queue(ctx.guild.id)

        # If current song is still active, restart that same song
        voice = self._get_voice_client(ctx)
        current_song = queue.current
        if voice and current_song and (voice.is_playing() or voice.is_paused()):
            self._pending_restarts[ctx.guild.id] = (current_song, 0.0)
            # A paused song stays paused and restarts on !resume
            if not voice.is_paused():
                voice.stop()
            await ctx.send(msg.format_message(msg.SPEED_CHANGED, speed=speed_value))
        else:
            await ctx.send(f"Las próximas canciones sonarán a {speed_value}x.")

        logger.info(f"Playback speed set to {speed_value}x in guild {ctx.guild.id}")

    @commands.hybrid_command(name="volume", aliases=["vol"])  # type: ignore[arg-type]
    @app_commands.rename(volume_value="volumen")
    @app_commands.describe(volume_value="Entre 0 y 200")
    async def volume(self, ctx: commands.Context, volume_value: int) -> None:
        """Cambia el volumen de reproducción."""
        if not ctx.guild:
            return

        if not await self._check_same_voice_if_connected(ctx):
            return

        # Validate volume range
        if not 0 <= volume_value <= 200:
            await ctx.send(msg.ERROR_INVALID_VOLUME)
            return

        # Store volume for this guild
        self.volumes[ctx.guild.id] = volume_value

        # Apply volume to current playback if active
        vc = self._get_voice_client(ctx)
        if vc and isinstance(vc.source, discord.PCMVolumeTransformer):
            vc.source.volume = volume_value / 100.0

        await ctx.send(msg.format_message(msg.VOLUME_CHANGED, volume=volume_value))
        logger.info(f"Volume set to {volume_value}% in guild {ctx.guild.id}")


async def setup(bot: commands.Bot) -> None:
    """Setup function to add the cog to the bot.

    Args:
        bot: Discord bot instance
    """
    await bot.add_cog(MusicCog(bot))
