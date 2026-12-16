"""Utility functions for the Discord music bot."""

from __future__ import annotations


def format_duration(seconds: int) -> str:
    """Format duration in seconds to MM:SS or HH:MM:SS format.

    Args:
        seconds: Duration in seconds

    Returns:
        Formatted duration string
    """
    if seconds < 0:
        return "00:00"

    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60

    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def truncate_string(text: str, max_length: int = 100) -> str:
    """Truncate a string to a maximum length with ellipsis.

    Args:
        text: String to truncate
        max_length: Maximum length (default: 100)

    Returns:
        Truncated string with '...' if needed
    """
    if max_length <= 0:
        return ""
    if len(text) <= max_length:
        return text
    if max_length < 3:
        return text[:max_length]
    return text[: max_length - 3] + "..."
