"""Tests for utility functions.

This module tests the utility functions in bot.utils including
duration formatting and string truncation.
"""

from __future__ import annotations

import pytest

from bot.utils import (
    format_duration,
    parse_time,
    progress_bar,
    split_text,
    truncate_string,
)


class TestFormatDuration:
    """Tests for format_duration function."""

    def test_format_duration_zero_seconds(self) -> None:
        """Test formatting zero seconds."""
        assert format_duration(0) == "00:00"

    def test_format_duration_negative_seconds(self) -> None:
        """Test formatting negative seconds returns 00:00."""
        assert format_duration(-10) == "00:00"
        assert format_duration(-100) == "00:00"

    def test_format_duration_seconds_only(self) -> None:
        """Test formatting durations less than a minute."""
        assert format_duration(30) == "00:30"
        assert format_duration(59) == "00:59"
        assert format_duration(5) == "00:05"

    def test_format_duration_minutes_and_seconds(self) -> None:
        """Test formatting durations with minutes and seconds."""
        assert format_duration(60) == "01:00"
        assert format_duration(90) == "01:30"
        assert format_duration(213) == "03:33"
        assert format_duration(3599) == "59:59"

    def test_format_duration_hours_minutes_seconds(self) -> None:
        """Test formatting durations with hours."""
        assert format_duration(3600) == "01:00:00"
        assert format_duration(3661) == "01:01:01"
        assert format_duration(7384) == "02:03:04"
        assert format_duration(36000) == "10:00:00"

    def test_format_duration_edge_cases(self) -> None:
        """Test edge cases for duration formatting."""
        # Exactly 1 hour
        assert format_duration(3600) == "01:00:00"
        # Just under 1 hour
        assert format_duration(3599) == "59:59"
        # Large duration
        assert format_duration(86400) == "24:00:00"  # 24 hours


class TestTruncateString:
    """Tests for truncate_string function."""

    def test_truncate_string_no_truncation_needed(self) -> None:
        """Test string shorter than max length is not truncated."""
        text = "Short text"
        assert truncate_string(text, 100) == "Short text"
        assert truncate_string(text, 20) == "Short text"

    def test_truncate_string_exact_length(self) -> None:
        """Test string exactly at max length is not truncated."""
        text = "A" * 50
        assert truncate_string(text, 50) == text

    def test_truncate_string_needs_truncation(self) -> None:
        """Test string longer than max length is truncated with ellipsis."""
        text = "This is a very long string that needs to be truncated"
        result = truncate_string(text, 20)
        assert len(result) == 20
        assert result.endswith("...")
        assert result == "This is a very lo..."

    def test_truncate_string_default_max_length(self) -> None:
        """Test default max length of 100."""
        text = "A" * 150
        result = truncate_string(text)
        assert len(result) == 100
        assert result.endswith("...")
        assert result == ("A" * 97) + "..."

    def test_truncate_string_very_short_max_length(self) -> None:
        """Test truncation with very short max length."""
        text = "Hello World"
        result = truncate_string(text, 5)
        assert result == "He..."
        assert len(result) == 5

    def test_truncate_string_empty_string(self) -> None:
        """Test truncating empty string."""
        assert truncate_string("", 100) == ""
        assert truncate_string("", 10) == ""

    def test_truncate_string_unicode_characters(self) -> None:
        """Test truncation with unicode characters."""
        text = "Música española con ñ y áéíóú " * 10
        result = truncate_string(text, 30)
        assert len(result) == 30
        assert result.endswith("...")

    def test_truncate_string_max_length_three(self) -> None:
        """Test edge case where max_length equals ellipsis length."""
        text = "Hello"
        result = truncate_string(text, 3)
        assert result == "..."
        assert len(result) == 3

    def test_truncate_string_max_length_below_three(self) -> None:
        """Test edge cases where max_length is smaller than ellipsis."""
        assert truncate_string("Hello", 2) == "He"
        assert truncate_string("Hello", 1) == "H"
        assert truncate_string("Hello", 0) == ""
        assert truncate_string("Hello", -5) == ""


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("90", 90),
        (" 1:30 ", 90),
        ("1:02:03", 3723),
        ("0", 0),
        ("90:00", 5400),
        ("1:75", None),
        ("1:75:00", None),
        ("1:2:3:4", None),
        ("1:", None),
        ("-5", None),
        ("abc", None),
        ("", None),
    ],
)
def test_parse_time(text: str, expected: int | None) -> None:
    assert parse_time(text) == expected


def test_split_text_breaks_at_lines() -> None:
    assert split_text("aaa\nbbb\nccc", 7) == ["aaa\nbbb", "ccc"]


def test_split_text_cuts_long_lines() -> None:
    assert split_text("a" * 5, 2) == ["aa", "aa", "a"]


def test_split_text_blank() -> None:
    assert split_text(" \n ", 10) == []


def test_progress_bar_limits() -> None:
    assert progress_bar(0, 100, 5) == "●────"
    assert progress_bar(50, 100, 5) == "━━●──"
    assert progress_bar(500, 100, 5) == "━━━━●"
