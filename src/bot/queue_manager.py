"""Queue management for music playback per guild."""

from __future__ import annotations

import logging
import random
from collections import deque

logger = logging.getLogger("discord_bot.queue")

MAX_QUEUE_SIZE = 100


class Song:
    """Represents a song in the queue."""

    def __init__(
        self,
        title: str,
        url: str,
        audio_url: str,
        duration: int,
        thumbnail: str,
        uploader: str,
        requester: str,
        http_headers: dict[str, str] | None = None,
        extracted_at: float | None = None,
    ) -> None:
        """Initialize a song.

        Args:
            title: Song title
            url: YouTube webpage URL
            audio_url: Direct audio stream URL (may expire, use url to refresh)
            duration: Duration in seconds
            thumbnail: Thumbnail URL
            uploader: Channel/uploader name
            requester: Discord username who requested the song
            http_headers: HTTP headers for streaming (optional)
            extracted_at: Monotonic timestamp when audio_url was extracted (optional)
        """
        self.title = title
        self.url = url
        self.audio_url = audio_url
        self.duration = duration
        self.thumbnail = thumbnail
        self.uploader = uploader
        self.requester = requester
        self.http_headers = http_headers or {}
        self.extracted_at = extracted_at

    def __repr__(self) -> str:
        """String representation of the song."""
        return f"Song(title={self.title!r}, requester={self.requester!r})"


class GuildQueue:
    """Queue manager for a single guild."""

    def __init__(self, guild_id: int) -> None:
        """Initialize a guild queue.

        Args:
            guild_id: Discord guild ID
        """
        self.guild_id = guild_id
        self._queue: deque[Song] = deque()
        self._current: Song | None = None
        self.last_played: Song | None = None
        self._loop_mode = False

    def add(self, song: Song) -> None:
        """Add a song to the queue.

        Args:
            song: Song to add
        """
        self._queue.append(song)
        logger.info(f"Added song to queue (guild {self.guild_id}): {song.title}")

    def mark_played(self, song: Song) -> None:
        """Record the song after its first audio frame is read."""
        self.last_played = song

    def next(self) -> Song | None:
        """Get the next song from the queue.

        Returns:
            Next song or None if queue is empty
        """
        if self._loop_mode and self._current:
            logger.info(
                f"Looping current song (guild {self.guild_id}): {self._current.title}"
            )
            return self._current

        if not self._queue:
            self._current = None
            logger.info(f"Queue is empty (guild {self.guild_id})")
            return None

        self._current = self._queue.popleft()
        logger.info(f"Next song (guild {self.guild_id}): {self._current.title}")
        return self._current

    @property
    def current(self) -> Song | None:
        """Get the currently playing song.

        Returns:
            Current song or None
        """
        return self._current

    @property
    def is_empty(self) -> bool:
        """Check if the queue is empty.

        Returns:
            True if queue is empty
        """
        return len(self._queue) == 0

    @property
    def size(self) -> int:
        """Get the number of songs in the queue.

        Returns:
            Number of songs
        """
        return len(self._queue)

    @property
    def is_full(self) -> bool:
        """Check if the queue has reached MAX_QUEUE_SIZE.

        Returns:
            True if no more songs can be added
        """
        return len(self._queue) >= MAX_QUEUE_SIZE

    def drop_current(self) -> None:
        """Forget the current song so that next() advances even in loop mode."""
        self._current = None

    def clear_upcoming(self) -> None:
        """Clear the waiting songs and keep the current one."""
        self._queue.clear()
        logger.info(f"Cleared upcoming songs (guild {self.guild_id})")

    def clear(self) -> None:
        """Clear the queue and current song."""
        self._queue.clear()
        self._current = None
        logger.info(f"Cleared queue (guild {self.guild_id})")

    def get_upcoming(self, limit: int = 10) -> list[Song]:
        """Get upcoming songs in the queue.

        Args:
            limit: Maximum number of songs to return

        Returns:
            List of upcoming songs
        """
        return list(self._queue)[:limit]

    def toggle_loop(self) -> bool:
        """Toggle loop mode.

        Returns:
            New loop mode state
        """
        self._loop_mode = not self._loop_mode
        logger.info(
            f"Loop mode {'enabled' if self._loop_mode else 'disabled'} (guild {self.guild_id})"
        )
        return self._loop_mode

    @property
    def loop_mode(self) -> bool:
        """Check if loop mode is enabled.

        Returns:
            True if loop mode is active
        """
        return self._loop_mode

    def shuffle(self) -> None:
        """Shuffle the queue randomly."""
        if self._queue:
            # Convert deque to list, shuffle, then back to deque
            queue_list = list(self._queue)
            random.shuffle(queue_list)
            self._queue = deque(queue_list)
            logger.info(f"Shuffled queue (guild {self.guild_id})")

    def remove(self, index: int) -> Song | None:
        """Remove a song from the queue by index.

        Args:
            index: Position in queue (0-based)

        Returns:
            Removed song or None if index is invalid
        """
        if 0 <= index < len(self._queue):
            # Convert to list to access by index
            queue_list = list(self._queue)
            removed_song = queue_list.pop(index)
            self._queue = deque(queue_list)
            logger.info(
                f"Removed song at index {index} (guild {self.guild_id}): {removed_song.title}"
            )
            return removed_song
        return None


class QueueManager:
    """Manager for all guild queues."""

    def __init__(self) -> None:
        """Initialize the queue manager."""
        self._queues: dict[int, GuildQueue] = {}

    def get_queue(self, guild_id: int) -> GuildQueue:
        """Get or create a queue for a guild.

        Args:
            guild_id: Discord guild ID

        Returns:
            Guild queue
        """
        if guild_id not in self._queues:
            self._queues[guild_id] = GuildQueue(guild_id)
            logger.info(f"Created new queue for guild {guild_id}")
        return self._queues[guild_id]

    def remove_queue(self, guild_id: int) -> None:
        """Remove a guild's queue.

        Args:
            guild_id: Discord guild ID
        """
        if guild_id in self._queues:
            del self._queues[guild_id]
            logger.info(f"Removed queue for guild {guild_id}")
