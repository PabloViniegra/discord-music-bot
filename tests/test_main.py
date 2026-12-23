"""Tests for main bot initialization and event handlers.

This module tests the bot creation, extension loading,
and event handlers defined in bot.main.
"""

from __future__ import annotations

import logging
from unittest.mock import AsyncMock, MagicMock, patch

import discord
import pytest
from discord.ext import commands

from bot.main import (
    MusicBot,
    MyHelp,
    create_bot,
    load_extensions,
    load_opus,
    main,
    setup_logging,
)
from bot.music_cog import MusicCog


class TestSetupLogging:
    """Tests for setup_logging function."""

    def test_setup_logging_with_file(self, tmp_path) -> None:
        """Test logging setup with file handler."""
        log_file = tmp_path / "test_bot.log"

        # Setup logging with file
        setup_logging(str(log_file))

        # Verify logging is configured
        logger = logging.getLogger("discord_bot")
        logger.info("Test message")

        # File should be created
        assert log_file.exists()

    def test_setup_logging_without_file(self) -> None:
        """Test logging setup without file handler."""
        # Setup logging without file
        setup_logging(log_file=None)

        # Should not raise error
        logger = logging.getLogger("discord_bot")
        logger.info("Test message without file")

    def test_setup_logging_force_override(self) -> None:
        """Test that setup_logging overrides existing configuration."""
        # Configure logging first time
        setup_logging(log_file=None)

        # Configure again - should not raise error
        setup_logging(log_file=None)

        # Logger should still work
        logger = logging.getLogger("discord_bot")
        logger.info("Test after override")


class TestCreateBot:
    """Tests for create_bot function."""

    def test_create_bot_returns_bot_instance(self) -> None:
        """Test that create_bot returns a Bot instance."""
        bot = create_bot()

        assert isinstance(bot, commands.Bot)
        assert bot.command_prefix == "!"

    def test_create_bot_intents_configured(self) -> None:
        """Test that bot has required intents enabled."""
        bot = create_bot()

        assert bot.intents.message_content is True
        assert bot.intents.voice_states is True

    def test_create_bot_never_pings(self) -> None:
        """Song titles such as @everyone must not notify anyone."""
        bot = create_bot()

        assert bot.allowed_mentions is not None
        assert bot.allowed_mentions.to_dict() == {"parse": []}

    def test_create_bot_has_help_command(self) -> None:
        """Test that bot has help command configured."""
        bot = create_bot()

        assert bot.help_command is not None
        assert isinstance(bot.help_command, commands.HelpCommand)
        assert bot.get_command("help").help == "Muestra los comandos del bot."

    def test_create_bot_event_handlers_defined(self) -> None:
        """Test that bot is created without errors (event handlers are internal)."""
        bot = create_bot()

        # Bot should be created successfully with all handlers
        # Event handlers are registered internally by discord.py
        assert bot is not None
        assert isinstance(bot, commands.Bot)


class TestLoadExtensions:
    """Tests for load_extensions function."""

    @pytest.mark.asyncio
    async def test_load_extensions_success(self, mock_bot: MagicMock) -> None:
        """Test loading extensions successfully."""
        mock_bot.load_extension = AsyncMock()

        await load_extensions(mock_bot)

        # Should attempt to load music_cog extension
        mock_bot.load_extension.assert_called_once_with("bot.music_cog")

    @pytest.mark.asyncio
    async def test_load_extensions_propagates_error(self, mock_bot: MagicMock) -> None:
        """The bot must not start without its commands."""
        mock_bot.load_extension = AsyncMock(
            side_effect=commands.ExtensionFailed("bot.music_cog", RuntimeError("boom"))
        )

        with pytest.raises(commands.ExtensionFailed):
            await load_extensions(mock_bot)


class TestMain:
    """Tests for main function."""

    @patch("bot.main.create_bot")
    @patch("bot.main.load_dotenv")
    @patch("bot.main.os.getenv")
    @patch("bot.main.setup_logging")
    def test_main_missing_token_exits(
        self,
        mock_setup_logging: MagicMock,
        mock_getenv: MagicMock,
        mock_load_dotenv: MagicMock,
        mock_create_bot: MagicMock,
    ) -> None:
        """Test that main exits when DISCORD_TOKEN is missing."""
        mock_getenv.return_value = None

        with pytest.raises(SystemExit) as exc_info:
            main()

        assert exc_info.value.code == 1
        mock_setup_logging.assert_called_once()

    @pytest.mark.parametrize(
        ("env", "expected"),
        [
            ({}, "bot.log"),
            ({"LOG_FILE": ""}, None),
            ({"LOG_FILE": "custom.log"}, "custom.log"),
        ],
    )
    @patch("bot.main.load_dotenv")
    @patch("bot.main.setup_logging")
    def test_main_log_file_from_env(
        self,
        mock_setup_logging: MagicMock,
        mock_load_dotenv: MagicMock,
        monkeypatch: pytest.MonkeyPatch,
        env: dict[str, str],
        expected: str | None,
    ) -> None:
        """LOG_FILE selects the log file and an empty value disables it."""
        monkeypatch.delenv("DISCORD_TOKEN", raising=False)
        monkeypatch.delenv("LOG_FILE", raising=False)
        for key, value in env.items():
            monkeypatch.setenv(key, value)

        with pytest.raises(SystemExit):
            main()

        mock_setup_logging.assert_called_once_with(expected)

    @patch("bot.main.load_dotenv")
    @patch("bot.main.setup_logging")
    def test_main_reads_log_file_from_dotenv(
        self,
        mock_setup_logging: MagicMock,
        mock_load_dotenv: MagicMock,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """A LOG_FILE defined only in .env is honoured."""
        monkeypatch.delenv("DISCORD_TOKEN", raising=False)
        monkeypatch.delenv("LOG_FILE", raising=False)
        mock_load_dotenv.side_effect = lambda: monkeypatch.setenv(
            "LOG_FILE", "dotenv.log"
        )

        with pytest.raises(SystemExit):
            main()

        mock_setup_logging.assert_called_once_with("dotenv.log")

    @patch("bot.main.load_opus")
    @patch("bot.main.create_bot")
    @patch("bot.main.load_dotenv")
    @patch("bot.main.os.getenv", return_value="fake-token")
    @patch("bot.main.setup_logging")
    def test_main_runs_bot_successfully(
        self,
        mock_setup_logging: MagicMock,
        mock_getenv: MagicMock,
        mock_load_dotenv: MagicMock,
        mock_create_bot: MagicMock,
        mock_load_opus: MagicMock,
    ) -> None:
        """Test main configures logging, loads opus and runs bot."""
        bot_instance = MagicMock()
        mock_create_bot.return_value = bot_instance

        main()

        mock_setup_logging.assert_called_once()
        mock_load_opus.assert_called_once()
        mock_load_dotenv.assert_called_once()
        bot_instance.run.assert_called_once_with("fake-token", log_handler=None)

    @patch("bot.main.load_opus")
    @patch("bot.main.create_bot")
    @patch("bot.main.load_dotenv")
    @patch("bot.main.os.getenv", return_value="invalid-token")
    @patch("bot.main.setup_logging")
    def test_main_login_failure_exits(
        self,
        mock_setup_logging: MagicMock,
        mock_getenv: MagicMock,
        mock_load_dotenv: MagicMock,
        mock_create_bot: MagicMock,
        mock_load_opus: MagicMock,
    ) -> None:
        """Test main exits with code 1 on LoginFailure."""
        bot_instance = MagicMock()
        bot_instance.run.side_effect = discord.LoginFailure("bad token")
        mock_create_bot.return_value = bot_instance

        with pytest.raises(SystemExit) as exc_info:
            main()

        assert exc_info.value.code == 1

    @patch("bot.main.load_opus")
    @patch("bot.main.create_bot")
    @patch("bot.main.load_dotenv")
    @patch("bot.main.os.getenv", return_value="fake-token")
    @patch("bot.main.setup_logging")
    def test_main_keyboard_interrupt_exits_cleanly(
        self,
        mock_setup_logging: MagicMock,
        mock_getenv: MagicMock,
        mock_load_dotenv: MagicMock,
        mock_create_bot: MagicMock,
        mock_load_opus: MagicMock,
    ) -> None:
        """Test main handles KeyboardInterrupt without sys.exit(1)."""
        bot_instance = MagicMock()
        bot_instance.run.side_effect = KeyboardInterrupt()
        mock_create_bot.return_value = bot_instance

        main()

    @patch("bot.main.load_opus")
    @patch("bot.main.create_bot")
    @patch("bot.main.load_dotenv")
    @patch("bot.main.os.getenv", return_value="fake-token")
    @patch("bot.main.setup_logging")
    def test_main_unexpected_error_exits(
        self,
        mock_setup_logging: MagicMock,
        mock_getenv: MagicMock,
        mock_load_dotenv: MagicMock,
        mock_create_bot: MagicMock,
        mock_load_opus: MagicMock,
    ) -> None:
        """Test main exits with code 1 on unexpected exception."""
        bot_instance = MagicMock()
        bot_instance.run.side_effect = RuntimeError("boom")
        mock_create_bot.return_value = bot_instance

        with pytest.raises(SystemExit) as exc_info:
            main()

        assert exc_info.value.code == 1


class TestLoadOpus:
    """Tests for load_opus function."""

    def test_load_opus_already_loaded(self) -> None:
        """Skip loading when Opus is already loaded."""
        with (
            patch("bot.main.discord.opus.is_loaded", return_value=True),
            patch("bot.main.discord.opus.load_opus") as mock_load,
        ):
            load_opus()
            mock_load.assert_not_called()

    def test_load_opus_loads_first_available_library(self) -> None:
        """Load first working library from candidate list."""
        with (
            patch("bot.main.discord.opus.is_loaded", return_value=False),
            patch(
                "bot.main.discord.opus.load_opus",
                side_effect=[OSError("missing"), None],
            ) as mock_load,
            patch("bot.main.sys.platform", "linux"),
        ):
            load_opus()
            assert mock_load.call_count == 2

    def test_load_opus_logs_error_when_unavailable_on_linux(self, caplog) -> None:
        """Log install instructions when no Opus library can be loaded."""
        with (
            patch("bot.main.discord.opus.is_loaded", return_value=False),
            patch(
                "bot.main.discord.opus.load_opus",
                side_effect=OSError("not found"),
            ),
            patch("bot.main.sys.platform", "linux"),
            caplog.at_level(logging.ERROR),
        ):
            load_opus()
            assert "Could not load Opus library automatically" in caplog.text

    def test_load_opus_windows_auto_downloads_dll(self, tmp_path) -> None:
        """On Windows, download and load Opus DLL when system libraries fail."""
        with (
            patch("bot.main.discord.opus.is_loaded", return_value=False),
            patch(
                "bot.main.discord.opus.load_opus",
                side_effect=[OSError("missing")] * 6 + [None],
            ) as mock_load,
            patch("bot.main.sys.platform", "win32"),
            patch("platform.machine", return_value="AMD64"),
            patch("pathlib.Path.cwd", return_value=tmp_path),
            patch("urllib.request.urlretrieve") as mock_download,
        ):
            load_opus()
            mock_download.assert_called_once()
            assert mock_load.call_count == 7

    def test_load_opus_windows_logs_manual_instructions_on_failure(
        self, tmp_path, caplog
    ) -> None:
        """On Windows, log manual fix steps if auto-download also fails."""
        with (
            patch("bot.main.discord.opus.is_loaded", return_value=False),
            patch(
                "bot.main.discord.opus.load_opus",
                side_effect=OSError("missing"),
            ),
            patch("bot.main.sys.platform", "win32"),
            patch("platform.machine", return_value="AMD64"),
            patch("pathlib.Path.cwd", return_value=tmp_path),
            patch(
                "urllib.request.urlretrieve",
                side_effect=OSError("network error"),
            ),
            caplog.at_level(logging.ERROR),
        ):
            load_opus()
            assert "MANUAL FIX" in caplog.text


class TestMyHelp:
    """Tests for custom MyHelp command."""

    @pytest.mark.asyncio
    async def test_send_bot_help_builds_embed_skipping_hidden(self) -> None:
        """Send embed containing only non-hidden commands."""
        help_cmd = MyHelp()
        ctx = MagicMock()
        ctx.send = AsyncMock()

        visible_cmd = MagicMock()
        visible_cmd.hidden = False
        visible_cmd.name = "play"
        visible_cmd.help = "Reproduce una canción"

        hidden_cmd = MagicMock()
        hidden_cmd.hidden = True
        hidden_cmd.name = "secret"
        hidden_cmd.help = "Hidden"

        ctx.bot = MagicMock()
        ctx.bot.commands = [visible_cmd, hidden_cmd]
        help_cmd.context = ctx

        await help_cmd.send_bot_help({})

        ctx.send.assert_awaited_once()
        embed = ctx.send.call_args.kwargs["embed"]
        assert isinstance(embed, discord.Embed)
        assert len(embed.fields) == 1
        assert embed.fields[0].name == "!play"


class TestBotEventsAndSetupHook:
    """Tests for MusicBot.setup_hook and registered bot events."""

    @pytest.mark.asyncio
    async def test_setup_hook_loads_extensions(self) -> None:
        """setup_hook delegates to load_extensions."""
        bot = create_bot()
        assert isinstance(bot, MusicBot)
        with (
            patch("bot.main.load_extensions", new_callable=AsyncMock) as mock_load,
            patch.object(bot.tree, "sync", AsyncMock(return_value=[])) as sync,
        ):
            await bot.setup_hook()
            mock_load.assert_awaited_once_with(bot)
            sync.assert_awaited_once_with()

    @pytest.mark.asyncio
    async def test_setup_hook_survives_failed_sync(self) -> None:
        """Prefix commands keep working if Discord rejects the slash commands."""
        bot = create_bot()
        error = discord.HTTPException(MagicMock(status=500, reason="Error"), "boom")
        with (
            patch("bot.main.load_extensions", new_callable=AsyncMock),
            patch.object(bot.tree, "sync", AsyncMock(side_effect=error)),
        ):
            await bot.setup_hook()

    @pytest.mark.asyncio
    async def test_every_command_fits_discord_limits(self) -> None:
        """All commands but help are also slash commands, within Discord's limits."""
        bot = create_bot()
        await bot.add_cog(MusicCog(bot))

        slash = bot.tree.get_commands()

        assert {c.name for c in slash} == {c.name for c in bot.commands} - {"help"}
        assert all(1 <= len(c.description) <= 100 for c in slash)
        # The help embed uses one field per command
        assert len(bot.commands) <= 25

    @pytest.mark.asyncio
    async def test_on_ready_sets_presence(self) -> None:
        """on_ready updates bot presence."""
        bot = create_bot()
        bot.change_presence = AsyncMock()
        on_ready = bot.on_ready

        await on_ready()

        bot.change_presence.assert_awaited_once()

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("error", "expected_substring", "expects_help"),
        [
            (commands.CommandNotFound(), None, False),
            (
                commands.MissingRequiredArgument(MagicMock(name="query")),
                "Falta indicar",
                True,
            ),
            (commands.BadArgument("bad value"), "Revisa lo que has escrito", True),
            (commands.CheckFailure("denied"), "No tienes permiso", False),
            (
                commands.CommandOnCooldown(
                    commands.Cooldown(1, 5.0), 3.5, commands.BucketType.default
                ),
                "Espera 3.5 segundos",
                False,
            ),
            (commands.CommandError("unexpected"), "Algo ha fallado", False),
        ],
    )
    async def test_on_command_error_handlers(
        self,
        mock_ctx: MagicMock,
        error: commands.CommandError,
        expected_substring: str | None,
        expects_help: bool,
    ) -> None:
        """on_command_error responds appropriately for each error type."""
        bot = create_bot()
        on_command_error = bot.on_command_error

        await on_command_error(mock_ctx, error)

        if expected_substring is None:
            mock_ctx.send.assert_not_called()
        else:
            mock_ctx.send.assert_awaited_once()
            assert expected_substring in mock_ctx.send.call_args.args[0]

        if expects_help:
            mock_ctx.send_help.assert_awaited_once_with(mock_ctx.command)
        else:
            mock_ctx.send_help.assert_not_called()

    @pytest.mark.asyncio
    async def test_on_voice_state_update_disconnects_and_cleans_up_when_alone(
        self,
    ) -> None:
        """Bot disconnects and cleans up guild queue when left alone in voice."""
        bot = create_bot()
        bot_user = MagicMock()
        bot_user.id = 999

        voice_channel = MagicMock(spec=discord.VoiceChannel)
        voice_channel.members = [bot_user]

        voice_client = MagicMock(spec=discord.VoiceClient)
        voice_client.channel = voice_channel
        voice_client.disconnect = AsyncMock()

        member = MagicMock(spec=discord.Member)
        member.id = 123
        member.guild = MagicMock(spec=discord.Guild)
        member.guild.id = 42
        member.guild.name = "Test Guild"
        member.guild.voice_client = voice_client

        music_cog = MagicMock()
        music_cog.cleanup_guild = MagicMock()

        on_voice_state_update = bot.on_voice_state_update
        with (
            patch.object(
                type(bot), "user", new_callable=lambda: property(lambda self: bot_user)
            ),
            patch.object(bot, "get_cog", return_value=music_cog),
        ):
            await on_voice_state_update(member, MagicMock(), MagicMock())

        music_cog.cleanup_guild.assert_called_once_with(42)
        voice_client.disconnect.assert_awaited_once_with(force=False)

    @pytest.mark.asyncio
    async def test_on_voice_state_update_ignores_bot_or_non_empty_channel(
        self,
    ) -> None:
        """Bot does not disconnect if event is for itself or others remain."""
        bot = create_bot()
        bot_user = MagicMock()
        bot_user.id = 999

        member_self = MagicMock(spec=discord.Member)
        member_self.id = 999

        voice_channel = MagicMock(spec=discord.VoiceChannel)
        voice_channel.members = [bot_user, MagicMock()]
        voice_client = MagicMock(spec=discord.VoiceClient)
        voice_client.channel = voice_channel
        voice_client.disconnect = AsyncMock()

        member_other = MagicMock(spec=discord.Member)
        member_other.id = 123
        member_other.guild = MagicMock(spec=discord.Guild)
        member_other.guild.voice_client = voice_client

        on_voice_state_update = bot.on_voice_state_update
        with patch.object(
            type(bot), "user", new_callable=lambda: property(lambda self: bot_user)
        ):
            await on_voice_state_update(member_self, MagicMock(), MagicMock())
            await on_voice_state_update(member_other, MagicMock(), MagicMock())

        voice_client.disconnect.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("still_connected", [False, True])
    async def test_on_voice_state_update_cleans_up_when_bot_leaves(
        self, still_connected: bool
    ) -> None:
        """Kicking the bot clears its queue, moving it does not."""
        bot = create_bot()
        member = MagicMock(spec=discord.Member)
        member.id = 999
        member.guild = MagicMock(spec=discord.Guild)
        member.guild.id = 42
        after = MagicMock(spec=discord.VoiceState)
        after.channel = MagicMock() if still_connected else None
        music_cog = MagicMock()

        with (
            patch.object(
                type(bot), "user", new_callable=lambda: property(lambda self: member)
            ),
            patch.object(bot, "get_cog", return_value=music_cog),
        ):
            await bot.on_voice_state_update(member, MagicMock(), after)

        assert music_cog.cleanup_guild.called is not still_connected
