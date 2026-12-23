"""Utility functions for the Discord music bot."""

from __future__ import annotations

MAX_TIME_PARTS = 3


def parse_time(text: str) -> int | None:
    """Parse a position such as ``90``, ``1:30`` or ``1:02:03``.

    Args:
        text: Seconds, MM:SS or HH:MM:SS

    Returns:
        Position in seconds, or None if the text is not a valid time
    """
    parts = text.strip().split(":")
    if len(parts) > MAX_TIME_PARTS or not all(
        part.isascii() and part.isdigit() for part in parts
    ):
        return None
    # Only the first part may exceed 59, as in 90:00
    if any(len(part) > 2 or int(part) > 59 for part in parts[1:]):
        return None
    total = 0
    for part in parts:
        total = total * 60 + int(part)
    return total


def split_text(text: str, max_length: int) -> list[str]:
    """Split a text into chunks, breaking at line ends when possible.

    Args:
        text: Text to split
        max_length: Maximum length of each chunk

    Returns:
        Chunks in order, none of them blank
    """
    chunks: list[str] = []
    remaining = text.strip()
    while len(remaining) > max_length:
        cut = remaining.rfind("\n", 0, max_length + 1)
        if cut <= 0:
            cut = max_length
        chunks.append(remaining[:cut].rstrip())
        remaining = remaining[cut:].lstrip("\n")
    if remaining:
        chunks.append(remaining)
    return chunks


def progress_bar(position: float, duration: int, width: int = 16) -> str:
    """Draw a text progress bar.

    Args:
        position: Elapsed seconds
        duration: Total seconds, greater than zero
        width: Number of characters

    Returns:
        Bar with a marker at the current position
    """
    marker = int(min(max(position / duration, 0.0), 1.0) * (width - 1))
    return "━" * marker + "●" + "─" * (width - 1 - marker)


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
