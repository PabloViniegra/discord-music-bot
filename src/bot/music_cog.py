"""Music commands cog for the Discord bot."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from copy import copy

import discord
from discord.errors import ConnectionClosed
from discord.ext import commands

from bot import messages as msg
from bot.queue_manager import QueueManager, Song
from bot.utils import format_duration, truncate_string
from bot.youtube_client import (
    AudioUnavailableError,
    SongNotFoundError,
    YouTubeClient,
    YouTubeError,
    get_ffmpeg_options_with_headers,
)

logger = logging.getLogger("discord_bot.music")

# Reuse a stream URL extracted by !play when it is newer than this threshold
# instead of running yt-dlp a second time immediately on an empty queue.
FRESH_STREAM_MAX_AGE_SECONDS = 300.0


class _PlaybackSource(discord.PCMVolumeTransformer[discord.AudioSource]):
    on_first_frame: Callable[[], None] | None = None

    def read(self) -> bytes:
        audio = super().read()
        if audio and self.on_first_frame is not None:
            on_first_frame = self.on_first_frame
            self.on_first_frame = None
            on_first_frame()
        return audio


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
        # Pending current-song restart after speed change per guild
        self._pending_speed_restarts: dict[int, Song] = {}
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
        self._pending_speed_restarts.pop(guild_id, None)
        self._starting_playback.discard(guild_id)
        self._playback_generations[guild_id] = (
            self._playback_generations.get(guild_id, 0) + 1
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

    def _build_atempo_filter(self, speed: float) -> str:
        """Build a safe FFmpeg atempo filter chain for requested speed.

        FFmpeg's `atempo` accepts values in range [0.5, 2.0], so speeds outside
        that range must be chained (e.g. 0.25 -> atempo=0.5,atempo=0.5).

        Args:
            speed: Playback speed multiplier

        Returns:
            atempo filter expression
        """
        if speed <= 0:
            return "atempo=1.0"

        factors: list[float] = []
        remaining = speed

        while remaining < 0.5:
            factors.append(0.5)
            remaining *= 2.0

        while remaining > 2.0:
            factors.append(2.0)
            remaining /= 2.0

        factors.append(remaining)
        return ",".join(
            f"atempo={factor:.3f}".rstrip("0").rstrip(".") for factor in factors
        )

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
            return

        self._starting_playback.add(ctx.guild.id)

        # Play the song asynchronously
        asyncio.run_coroutine_threadsafe(
            self._play_song_async(ctx, next_song), self.bot.loop
        )

    async def _play_song_async(self, ctx: commands.Context, song: Song) -> None:
        """Play a song asynchronously (handles URL refresh).

        Args:
            ctx: Command context
            song: Song to play
        """
        guild_id = ctx.guild.id if ctx.guild else None
        lock = (
            self._play_locks.setdefault(guild_id, asyncio.Lock())
            if guild_id is not None
            else asyncio.Lock()
        )
        should_play_next = False

        async with lock:
            audio_source: _PlaybackSource | None = None
            started = False
            generation = (
                self._playback_generations.get(guild_id, 0)
                if guild_id is not None
                else 0
            )
            try:
                # Check if Opus is loaded
                if not discord.opus.is_loaded():
                    logger.error("OPUS NOT LOADED - Cannot play audio")
                    await ctx.send(
                        "No puedo reproducir audio porque falta la biblioteca Opus."
                    )
                    return

                vc = self._get_voice_client(ctx)
                if not vc:
                    logger.error("Voice client not available")
                    return

                logger.info(f"Preparing to play: {song.title}")
                logger.info(f"Using URL: {song.url}")

                audio_source = await self._build_audio_source(song, guild_id)
                if audio_source is None:
                    await ctx.send(f"No pude preparar el audio de **{song.title}**.")
                    should_play_next = True
                else:
                    # Re-check voice client and playback state after awaiting stream extraction
                    vc = self._get_voice_client(ctx)
                    cancelled = (
                        guild_id is not None
                        and self._playback_generations.get(guild_id, 0) != generation
                    )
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
                        loop = asyncio.get_running_loop()

                        def remember_song() -> None:
                            loop.call_soon_threadsafe(queue.mark_played, song)

                        audio_source.on_first_frame = remember_song

                    # Play the song
                    vc.play(audio_source, after=lambda e: self._after_play(ctx, e))
                    started = True

                    logger.info(f"Started playback: {song.title}")
                    logger.info(f"Voice client is playing: {vc.is_playing()}")
                    logger.info(f"Voice client is paused: {vc.is_paused()}")

                    # Send now playing message
                    embed = discord.Embed(
                        title=msg.get_random(msg.NOW_PLAYING),
                        description=f"**[{song.title}]({song.url})**",
                        color=discord.Color.green(),
                    )
                    embed.add_field(
                        name="Duración", value=format_duration(song.duration)
                    )
                    embed.add_field(name="Solicitado por", value=song.requester)

                    # Add speed/volume info if non-default
                    if guild_id is not None:
                        speed = self.playback_speeds.get(guild_id, 1.0)
                        volume = self.volumes.get(guild_id, 100)
                        if speed != 1.0:
                            embed.add_field(name="Velocidad", value=f"{speed}x")
                        if volume != 100:
                            embed.add_field(name="Volumen", value=f"{volume}%")

                    if song.thumbnail:
                        embed.set_thumbnail(url=song.thumbnail)

                    await ctx.send(embed=embed)

            except Exception as e:
                if audio_source is not None and not started:
                    audio_source.cleanup()
                logger.error(f"Error playing song: {e}", exc_info=True)
                await ctx.send(f"No pude reproducir **{song.title}**.")
                should_play_next = True
            finally:
                if guild_id is not None:
                    self._starting_playback.discard(guild_id)

        if should_play_next:
            self._play_next(ctx)

    async def _build_audio_source(
        self, song: Song, guild_id: int | None
    ) -> _PlaybackSource | None:
        """Build an FFmpeg audio source using fresh yt-dlp data.

        Args:
            song: Song to play
            guild_id: Guild ID for volume preferences

        Returns:
            Volume transformer source or None when source cannot be created
        """
        try:
            stream_url = ""
            http_headers: dict[str, str] = {}

            is_recently_extracted = (
                bool(song.audio_url)
                and song.extracted_at is not None
                and (time.monotonic() - song.extracted_at)
                < FRESH_STREAM_MAX_AGE_SECONDS
            )

            if is_recently_extracted:
                stream_url = song.audio_url
                http_headers = song.http_headers
                logger.info("Using recently extracted stream URL without re-fetching")
            else:
                fresh_stream = await self.youtube_client.get_fresh_stream_url(song.url)
                if fresh_stream and fresh_stream.get("audio_url"):
                    stream_url = str(fresh_stream["audio_url"])
                    headers = fresh_stream.get("http_headers", {})
                    if isinstance(headers, dict):
                        http_headers = {str(k): str(v) for k, v in headers.items()}
                    logger.info("Using fresh stream URL from yt-dlp")
                elif song.audio_url:
                    stream_url = song.audio_url
                    http_headers = song.http_headers
                    logger.warning("Fresh stream URL unavailable, using cached URL")

            if not stream_url:
                logger.error("No stream URL available for song: %s", song.title)
                return None

            ffmpeg_options = get_ffmpeg_options_with_headers(http_headers)
            if guild_id is not None:
                speed = self.playback_speeds.get(guild_id, 1.0)
                if speed != 1.0:
                    atempo_filter = self._build_atempo_filter(speed)
                    ffmpeg_options["options"] = (
                        f"{ffmpeg_options['options']} -filter:a {atempo_filter}"
                    )
            ffmpeg_source = discord.FFmpegPCMAudio(
                stream_url,
                before_options=ffmpeg_options["before_options"],
                options=ffmpeg_options["options"],
            )

            volume = 1.0
            if guild_id is not None:
                volume = self.volumes.get(guild_id, 100) / 100.0

            return _PlaybackSource(ffmpeg_source, volume=volume)
        except Exception as e:
            logger.error(f"Failed to build audio source: {e}", exc_info=True)
            return None

    def _after_play(self, ctx: commands.Context, error: Exception | None) -> None:
        """Callback after a song finishes playing.

        Args:
            ctx: Command context
            error: Error if playback failed
        """
        if error:
            logger.error(f"Playback error in after callback: {error}", exc_info=True)
            logger.error(f"   Error type: {type(error).__name__}")
            logger.error(f"   Error args: {error.args}")
        else:
            logger.info("Song finished playing normally")

        if ctx.guild:
            restart_song = self._pending_speed_restarts.pop(ctx.guild.id, None)
            if restart_song:
                logger.info(
                    "Restarting current song after speed change in guild %s",
                    ctx.guild.id,
                )
                self._starting_playback.add(ctx.guild.id)
                asyncio.run_coroutine_threadsafe(
                    self._play_song_async(ctx, restart_song), self.bot.loop
                )
                return

        # Play next song
        self._play_next(ctx)

    @commands.command(name="play", aliases=["p"])
    async def play(self, ctx: commands.Context, *, query: str) -> None:
        """Reproduce una canción desde YouTube."""
        # Ensure bot is in voice channel
        voice_client = await self._ensure_voice(ctx)
        if not voice_client:
            return

        # Send processing message
        async with ctx.typing():
            # Extract video info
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

            # Create song object
            song = Song(
                title=video_info["title"],
                url=video_info["url"],
                audio_url=video_info["audio_url"],
                duration=video_info["duration"],
                thumbnail=video_info["thumbnail"],
                uploader=video_info["uploader"],
                requester=str(ctx.author),
                http_headers=video_info.get("http_headers"),
                extracted_at=time.monotonic(),
            )

            await self._enqueue_song(ctx, voice_client, song)

    async def _enqueue_song(
        self, ctx: commands.Context, voice_client: discord.VoiceClient, song: Song
    ) -> None:
        if not ctx.guild:
            await ctx.send(msg.ERROR_UNEXPECTED)
            return

        queue = self.queue_manager.get_queue(ctx.guild.id)
        queue.add(song)

        if (
            not voice_client.is_playing()
            and not voice_client.is_paused()
            and ctx.guild.id not in self._starting_playback
        ):
            self._play_next(ctx)
            return

        embed = discord.Embed(
            title=msg.get_random(msg.ADDED_TO_QUEUE),
            description=f"**[{song.title}]({song.url})**",
            color=discord.Color.blue(),
        )
        embed.add_field(name="Puesto en la cola", value=str(queue.size))
        embed.add_field(name="Duración", value=format_duration(song.duration))
        if song.thumbnail:
            embed.set_thumbnail(url=song.thumbnail)
        await ctx.send(embed=embed)

    @commands.command(name="repeat")
    async def repeat(self, ctx: commands.Context) -> None:
        """Vuelve a poner en cola la última canción que ha sonado."""
        if not ctx.guild:
            return

        last_played = self.queue_manager.get_queue(ctx.guild.id).last_played
        if last_played is None:
            await ctx.send(msg.ERROR_NO_LAST_PLAYED)
            return

        voice_client = await self._ensure_voice(ctx)
        if voice_client is None:
            return

        song = copy(last_played)
        song.requester = str(ctx.author)
        await self._enqueue_song(ctx, voice_client, song)

    @commands.command(name="pause")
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
            logger.info(f"Playback paused in guild {ctx.guild.id}")

    @commands.command(name="resume")
    async def resume(self, ctx: commands.Context) -> None:
        """Reanuda la canción actual."""
        vc = await self._validate_voice_control(ctx)
        if not vc:
            return

        if not vc.is_paused():
            await ctx.send(msg.ERROR_NOT_PAUSED)
            return

        vc.resume()
        await ctx.send(msg.get_random(msg.RESUMED))
        if ctx.guild:
            logger.info(f"Playback resumed in guild {ctx.guild.id}")

    @commands.command(name="skip", aliases=["s"])
    async def skip(self, ctx: commands.Context) -> None:
        """Salta la canción actual."""
        vc = await self._validate_voice_control(ctx)
        if not vc:
            return

        if not vc.is_playing() and not vc.is_paused():
            await ctx.send(msg.get_random(msg.ERROR_NOTHING_PLAYING))
            return

        if ctx.guild:
            self._pending_speed_restarts.pop(ctx.guild.id, None)

        vc.stop()
        await ctx.send(msg.get_random(msg.SKIPPED))
        if ctx.guild:
            logger.info(f"Song skipped in guild {ctx.guild.id}")

    @commands.command(name="stop")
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

    @commands.command(name="queue", aliases=["q"])
    async def queue(self, ctx: commands.Context) -> None:
        """Muestra la cola de reproducción actual."""
        if not ctx.guild:
            return

        queue = self.queue_manager.get_queue(ctx.guild.id)
        current = queue.current
        upcoming = queue.get_upcoming(10)

        if not current and not upcoming:
            await ctx.send(msg.get_random(msg.QUEUE_EMPTY))
            return

        embed = discord.Embed(
            title="Cola de reproducción", color=discord.Color.purple()
        )

        # Current song
        if current:
            current_text = f"**[{current.title}]({current.url})**\n"
            current_text += f"Duración: {format_duration(current.duration)} | "
            current_text += f"Solicitado por: {current.requester}"
            embed.add_field(
                name="Reproduciendo ahora", value=current_text, inline=False
            )

        # Upcoming songs
        if upcoming:
            upcoming_text = ""
            for i, song in enumerate(upcoming, 1):
                song_line = f"{i}. **{truncate_string(song.title, 50)}** "
                song_line += f"({format_duration(song.duration)})\n"
                upcoming_text += song_line

            embed.add_field(
                name=f"Próximas canciones ({len(upcoming)})",
                value=upcoming_text,
                inline=False,
            )

        await ctx.send(embed=embed)

    @commands.command(name="nowplaying", aliases=["np"])
    async def nowplaying(self, ctx: commands.Context) -> None:
        """Muestra la canción que se está reproduciendo actualmente."""
        if not ctx.guild:
            return

        queue = self.queue_manager.get_queue(ctx.guild.id)
        current = queue.current

        if not current:
            await ctx.send(msg.get_random(msg.ERROR_NOTHING_PLAYING))
            return

        embed = discord.Embed(
            title=msg.get_random(msg.NOW_PLAYING),
            description=f"**[{current.title}]({current.url})**",
            color=discord.Color.green(),
        )
        embed.add_field(name="Canal", value=current.uploader)
        embed.add_field(name="Duración", value=format_duration(current.duration))
        embed.add_field(name="Solicitado por", value=current.requester)

        if current.thumbnail:
            embed.set_thumbnail(url=current.thumbnail)

        await ctx.send(embed=embed)

    @commands.command(name="disconnect", aliases=["dc", "leave"])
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
        await vc.disconnect(force=False)
        await ctx.send(msg.get_random(msg.DISCONNECTED))
        logger.info(f"Disconnected from voice in guild {ctx.guild.id}")

    @commands.command(name="loop")
    async def loop(self, ctx: commands.Context) -> None:
        """Activa o desactiva el bucle de la canción actual."""
        if not ctx.guild:
            return

        if not await self._check_same_voice_if_connected(ctx):
            return

        queue = self.queue_manager.get_queue(ctx.guild.id)
        loop_enabled = queue.toggle_loop()

        if loop_enabled:
            await ctx.send(msg.LOOP_ENABLED)
        else:
            await ctx.send(msg.LOOP_DISABLED)

    @commands.command(name="shuffle", aliases=["mix"])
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

    @commands.command(name="clear", aliases=["clr"])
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
        queue.clear()

        await ctx.send(f"{msg.QUEUE_CLEARED} ({queue_size} canciones eliminadas)")
        logger.info(f"Queue cleared in guild {ctx.guild.id}")

    @commands.command(name="remove", aliases=["rm"])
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

    @commands.command(name="speed", aliases=["tempo"])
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
            self._pending_speed_restarts[ctx.guild.id] = current_song
            voice.stop()
            await ctx.send(msg.format_message(msg.SPEED_CHANGED, speed=speed_value))
        else:
            await ctx.send(f"Las próximas canciones sonarán a {speed_value}x.")

        logger.info(f"Playback speed set to {speed_value}x in guild {ctx.guild.id}")

    @commands.command(name="volume", aliases=["vol"])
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
