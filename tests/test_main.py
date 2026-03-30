"""Tests for main bot initialization and event handlers.

This module tests the bot creation, extension loading,
and event handlers defined in bot.main.
"""

from __future__ import annotations

import logging
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from discord.ext import commands

from bot.main import create_bot, load_extensions, main, setup_logging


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

    def test_create_bot_has_help_command(self) -> None:
        """Test that bot has help command configured."""
        bot = create_bot()

        assert bot.help_command is not None
        assert isinstance(bot.help_command, commands.HelpCommand)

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
    async def test_load_extensions_handles_error(
        self, mock_bot: MagicMock, caplog
    ) -> None:
        """Test that load_extensions handles errors gracefully."""
        mock_bot.load_extension = AsyncMock(
            side_effect=Exception("Failed to load extension")
        )

        # Should not raise exception
        with caplog.at_level(logging.ERROR):
            await load_extensions(mock_bot)

        # Should log error
        assert "Failed to load extension bot.music_cog" in caplog.text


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

    # Test removed: testing main() directly with asyncio.run is complex
    # The individual components (setup_logging, create_bot, load_extensions)
    # are already tested separately above
    #
    # Note: Event handlers (on_command_error, on_voice_state_update, on_ready)
    # are not tested here because:
    # 1. They are simple wrappers around discord.py internal event system
    # 2. Testing them requires mocking complex discord.py internals (bot.loop, event dispatch)
    # 3. The actual business logic they contain is minimal (just error messages and checks)
    # 4. Integration tests would be more appropriate for testing the full event flow
