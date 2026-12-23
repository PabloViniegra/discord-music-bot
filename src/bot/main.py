"""Main entry point for the Discord music bot."""

from __future__ import annotations

import logging
import os
import sys
from collections.abc import Mapping
from typing import Any

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

# Logger instance (configured later)
logger = logging.getLogger("discord_bot")


def load_opus() -> None:
    """Load Opus library for voice support.

    Discord.py requires Opus for encoding voice data.
    This function attempts to load it automatically and downloads it if needed.
    """
    if discord.opus.is_loaded():
        logger.info("Opus library already loaded")
        return

    from pathlib import Path

    # Strategy 1: Try common library names in system/current directory
    opus_libs = [
        "opus",  # Linux/Mac
        "libopus-0",  # Generic
        "libopus.so.0",  # Linux
        "libopus.0.dylib",  # macOS
    ]

    # Add Windows-specific paths
    if sys.platform == "win32":
        import platform

        is_64bit = platform.machine().endswith("64")
        dll_name = "libopus-0.x64.dll" if is_64bit else "libopus-0.x86.dll"

        # Check current directory first
        local_dll = Path.cwd() / dll_name
        if local_dll.exists():
            opus_libs.insert(0, str(local_dll))

        opus_libs.extend([dll_name, "libopus-0.dll"])

    # Try to load opus
    for lib in opus_libs:
        try:
            discord.opus.load_opus(lib)
            logger.info(f"Opus library loaded: {lib}")
            return
        except Exception:
            continue

    # Strategy 2: Auto-download for Windows
    if sys.platform == "win32":
        try:
            import platform
            import urllib.request

            is_64bit = platform.machine().endswith("64")
            dll_name = "libopus-0.x64.dll" if is_64bit else "libopus-0.x86.dll"
            dll_path = Path.cwd() / dll_name

            if not dll_path.exists():
                # Direct link to working DLL from Discord.py resources
                # This is a reliable mirror that hosts the exact DLLs discord.py needs
                base_url = "https://github.com/Rapptz/discord.py/raw/master/discord/bin"
                dll_url = f"{base_url}/{dll_name}"

                logger.info(f"Downloading Opus library ({dll_name})...")
                logger.info(f"   Source: {dll_url}")

                try:
                    urllib.request.urlretrieve(dll_url, dll_path)
                    logger.info(f"Downloaded to: {dll_path}")
                except Exception as download_error:
                    logger.error(f"Download failed: {download_error}")
                    raise

            # Try to load the downloaded DLL
            discord.opus.load_opus(str(dll_path))
            logger.info("Opus library loaded successfully")
            return

        except Exception as e:
            logger.error(f"Auto-download failed: {e}")

    # Final error state - provide manual instructions
    logger.error("Could not load Opus library automatically")
    logger.error("   Voice playback will NOT work without Opus!")
    logger.error("")

    if sys.platform == "win32":
        import platform

        is_64bit = platform.machine().endswith("64")
        dll_name = "libopus-0.x64.dll" if is_64bit else "libopus-0.x86.dll"

        logger.error("MANUAL FIX:")
        logger.error(f"   1. Download: {dll_name}")
        logger.error(
            "   2. From: https://github.com/Rapptz/discord.py/tree/master/discord/bin"
        )
        logger.error(f"   3. Place in: {Path.cwd()}")
        logger.error("   4. Restart the bot")
    else:
        logger.error("INSTALL OPUS:")
        logger.error("   Ubuntu/Debian: sudo apt-get install libopus0")
        logger.error("   macOS: brew install opus")


def setup_logging(log_file: str | None = "bot.log") -> None:
    """Configure logging for the bot.

    Args:
        log_file: Path to log file, or None to disable file logging
    """
    import io

    # Use UTF-8 encoding for console output to support emojis
    if sys.stdout.encoding != "utf-8":
        sys.stdout = io.TextIOWrapper(
            sys.stdout.buffer, encoding="utf-8", errors="replace"
        )

    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]

    if log_file:
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=handlers,
        force=True,  # Override any existing config
    )


class MyHelp(commands.HelpCommand):
    """Custom help command that lists all commands without cogs."""

    async def send_bot_help(
        self,
        mapping: Mapping[commands.Cog | None, list[commands.Command[Any, Any, Any]]],
    ) -> None:
        """Send help for all commands."""
        del mapping
        embed = discord.Embed(
            title="Comandos disponibles",
            color=discord.Color.blue(),
        )
        for command in self.context.bot.commands:
            if command.hidden:
                continue
            embed.add_field(
                name=f"!{command.name}",
                value=command.help or "Sin descripción",
                inline=False,
            )
        await self.context.send(embed=embed)


class MusicBot(commands.Bot):
    """Custom Bot subclass using discord.py's setup_hook for extension loading."""

    async def setup_hook(self) -> None:
        """Load bot extensions and publish their slash commands."""
        await load_extensions(self)
        try:
            synced = await self.tree.sync()
        except discord.HTTPException as e:
            # Prefix commands work without them
            logger.error(f"Could not sync slash commands: {e}", exc_info=True)
        else:
            logger.info(f"Synced {len(synced)} slash commands")


def create_bot() -> commands.Bot:
    """Create and configure the Discord bot.

    Returns:
        Configured bot instance
    """
    # Configure intents
    intents = discord.Intents.default()
    intents.message_content = True  # Required for prefix commands
    intents.voice_states = True  # Required for voice

    # Create bot with custom help
    bot = MusicBot(
        command_prefix="!",
        intents=intents,
        # Song titles are untrusted text and must never ping anyone
        allowed_mentions=discord.AllowedMentions.none(),
        # Every command needs a server with voice channels
        allowed_contexts=app_commands.AppCommandContext(
            guild=True, dm_channel=False, private_channel=False
        ),
        allowed_installs=app_commands.AppInstallationType(guild=True, user=False),
        help_command=MyHelp(command_attrs={"help": "Muestra los comandos del bot."}),
    )

    @bot.event
    async def on_ready() -> None:
        """Event handler for when the bot is ready."""
        if bot.user:
            logger.info(f"Bot conectado como {bot.user} (ID: {bot.user.id})")
        logger.info(f"discord.py version: {discord.__version__}")
        logger.info(f"Conectado a {len(bot.guilds)} servidor(es)")

        # Set bot status
        await bot.change_presence(
            activity=discord.Activity(
                type=discord.ActivityType.listening, name="!play | !help"
            )
        )

    @bot.event
    async def on_command_error(
        ctx: commands.Context, error: commands.CommandError
    ) -> None:
        """Global error handler for commands.

        Args:
            ctx: Command context
            error: The error that occurred
        """
        if isinstance(error, commands.CommandNotFound):
            # Ignore command not found errors
            return

        if isinstance(error, commands.MissingRequiredArgument):
            await ctx.send(f"Falta indicar `{error.param.name}`.")
            await ctx.send_help(ctx.command)
            return

        if isinstance(error, commands.BadArgument):
            await ctx.send(f"Revisa lo que has escrito. {error}")
            await ctx.send_help(ctx.command)
            return

        if isinstance(error, commands.CheckFailure):
            await ctx.send("No tienes permiso para usar este comando.")
            return

        if isinstance(error, commands.CommandOnCooldown):
            await ctx.send(
                f"Espera {error.retry_after:.1f} segundos antes de volver a usar el comando."
            )
            return

        # Log unexpected errors
        logger.error(
            f"Unexpected error in command {ctx.command}: {error}", exc_info=error
        )
        await ctx.send("Algo ha fallado. Vuelve a intentarlo en un momento.")

    def cleanup_guild(guild_id: int) -> None:
        cleanup = getattr(bot.get_cog("MusicCog"), "cleanup_guild", None)
        if callable(cleanup):
            cleanup(guild_id)

    @bot.event
    async def on_voice_state_update(
        member: discord.Member, before: discord.VoiceState, after: discord.VoiceState
    ) -> None:
        """Event handler for voice state updates.

        Args:
            member: Member whose voice state changed
            before: Previous voice state
            after: New voice state
        """
        if not bot.user:
            return

        if member.id == bot.user.id:
            # Also covers being kicked, where no command clears the queue
            if after.channel is None:
                cleanup_guild(member.guild.id)
            return

        # Auto-disconnect if bot is alone in voice channel
        voice_client = member.guild.voice_client
        if not voice_client or not isinstance(voice_client, discord.VoiceClient):
            return

        # Check if bot is alone in the channel
        if isinstance(voice_client.channel, discord.VoiceChannel):
            if len(voice_client.channel.members) == 1:
                logger.info(
                    f"Bot is alone in voice channel, disconnecting from {member.guild.name}"
                )
                cleanup_guild(member.guild.id)
                await voice_client.disconnect(force=False)

    return bot


async def load_extensions(bot: commands.Bot) -> None:
    """Load all bot extensions/cogs.

    A failure propagates and stops the startup: the bot has no commands without
    its extensions.

    Args:
        bot: Bot instance
    """
    extensions = [
        "bot.music_cog",
    ]

    for extension in extensions:
        await bot.load_extension(extension)
        logger.info(f"Loaded extension: {extension}")


def main() -> None:
    """Main function to run the bot."""
    # Load environment variables before logging, which reads LOG_FILE
    load_dotenv()

    # Setup logging first; an empty LOG_FILE disables the file handler
    setup_logging(os.getenv("LOG_FILE", "bot.log") or None)

    # Load Opus library for voice support
    load_opus()

    # Get Discord token
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        logger.error("DISCORD_TOKEN not found in environment variables")
        logger.error("Please create a .env file with DISCORD_TOKEN=your_token_here")
        sys.exit(1)

    # Type assertion for mypy - we've already checked token is not None
    assert token is not None

    # Create bot (extensions are loaded automatically in setup_hook)
    bot = create_bot()

    # Run bot
    try:
        logger.info("Starting bot...")
        bot.run(token, log_handler=None)  # We handle logging ourselves
    except discord.LoginFailure:
        logger.error("Invalid Discord token")
        sys.exit(1)
    except KeyboardInterrupt:
        logger.info("Bot stopped by user")
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
