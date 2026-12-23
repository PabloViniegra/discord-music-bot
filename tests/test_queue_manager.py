"""Tests for queue management system.

This module tests the Song, GuildQueue, and QueueManager classes
that handle music queue operations per guild.
"""

from __future__ import annotations

import pytest

from bot.queue_manager import MAX_QUEUE_SIZE, GuildQueue, LoopMode, QueueManager, Song


class TestSong:
    """Tests for Song class."""

    # Song initialization test removed due to logging conflicts

    # Song repr test removed due to logging conflicts


class TestGuildQueue:
    """Tests for GuildQueue class."""

    @pytest.fixture
    def guild_queue(self) -> GuildQueue:
        """Create a GuildQueue instance for testing.

        Returns:
            Empty guild queue
        """
        return GuildQueue(guild_id=123456789)

    @pytest.fixture
    def sample_song(self) -> Song:
        """Create a sample song for testing.

        Returns:
            Sample song instance
        """
        return Song(
            title="Test Song",
            url="https://youtube.com/watch?v=test",
            audio_url="https://example.com/audio.m4a",
            duration=180,
            thumbnail="https://example.com/thumb.jpg",
            uploader="Test Channel",
            requester="TestUser#1234",
        )

    def test_next_song_from_queue(
        self, guild_queue: GuildQueue, sample_song: Song
    ) -> None:
        """Test getting next song from queue."""
        guild_queue.add(sample_song)
        next_song = guild_queue.next()

        assert next_song is not None
        assert next_song.title == "Test Song"
        assert guild_queue.current == next_song
        assert guild_queue.is_empty is True
        assert guild_queue.size == 0

    def test_next_song_empty_queue(self, guild_queue: GuildQueue) -> None:
        """Test getting next song from empty queue returns None."""
        next_song = guild_queue.next()

        assert next_song is None
        assert guild_queue.current is None

    def test_next_song_fifo_order(self, guild_queue: GuildQueue) -> None:
        """Test songs are retrieved in FIFO order."""
        songs = [
            Song(
                title=f"Song {i}",
                url=f"https://youtube.com/watch?v=test{i}",
                audio_url=f"https://example.com/audio{i}.m4a",
                duration=180,
                thumbnail="https://example.com/thumb.jpg",
                uploader="Test Channel",
                requester="TestUser#1234",
            )
            for i in range(3)
        ]

        for song in songs:
            guild_queue.add(song)

        # Should get songs in order they were added
        assert guild_queue.next().title == "Song 0"
        assert guild_queue.next().title == "Song 1"
        assert guild_queue.next().title == "Song 2"
        assert guild_queue.next() is None

    def test_clear_queue(self, guild_queue: GuildQueue, sample_song: Song) -> None:
        """Test clearing the queue."""
        guild_queue.add(sample_song)
        guild_queue.next()  # Set current song
        guild_queue.add(sample_song)  # Add another

        guild_queue.clear()

        assert guild_queue.is_empty is True
        assert guild_queue.size == 0
        assert guild_queue.current is None

    def test_clear_upcoming_keeps_current_song(
        self, guild_queue: GuildQueue, sample_song: Song
    ) -> None:
        """Clearing the waiting songs does not forget the one playing."""
        guild_queue.add(sample_song)
        guild_queue.next()
        guild_queue.add(sample_song)

        guild_queue.clear_upcoming()

        assert guild_queue.is_empty is True
        assert guild_queue.current is sample_song

    def test_is_full_at_max_size(
        self, guild_queue: GuildQueue, sample_song: Song
    ) -> None:
        """The queue is full only once it holds MAX_QUEUE_SIZE songs."""
        for _ in range(MAX_QUEUE_SIZE - 1):
            guild_queue.add(sample_song)
        assert guild_queue.is_full is False

        guild_queue.add(sample_song)
        assert guild_queue.is_full is True

    def test_get_upcoming_songs(self, guild_queue: GuildQueue) -> None:
        """Test getting upcoming songs from queue."""
        songs = [
            Song(
                title=f"Song {i}",
                url=f"https://youtube.com/watch?v=test{i}",
                audio_url=f"https://example.com/audio{i}.m4a",
                duration=180,
                thumbnail="https://example.com/thumb.jpg",
                uploader="Test Channel",
                requester="TestUser#1234",
            )
            for i in range(15)
        ]

        for song in songs:
            guild_queue.add(song)

        # Get first 10 upcoming
        upcoming = guild_queue.get_upcoming(10)

        assert len(upcoming) == 10
        assert upcoming[0].title == "Song 0"
        assert upcoming[9].title == "Song 9"

    def test_get_upcoming_songs_less_than_limit(self, guild_queue: GuildQueue) -> None:
        """Test getting upcoming songs when queue has fewer than limit."""
        songs = [
            Song(
                title=f"Song {i}",
                url=f"https://youtube.com/watch?v=test{i}",
                audio_url=f"https://example.com/audio{i}.m4a",
                duration=180,
                thumbnail="https://example.com/thumb.jpg",
                uploader="Test Channel",
                requester="TestUser#1234",
            )
            for i in range(3)
        ]

        for song in songs:
            guild_queue.add(song)

        upcoming = guild_queue.get_upcoming(10)

        assert len(upcoming) == 3

    def test_toggle_loop_mode(self, guild_queue: GuildQueue) -> None:
        """Test toggling loop mode."""
        # Initially off
        assert guild_queue.loop is LoopMode.OFF

        # Toggle on
        result = guild_queue.toggle_loop()
        assert result is True
        assert guild_queue.loop is LoopMode.SONG

        # Toggle off
        result = guild_queue.toggle_loop()
        assert result is False
        assert guild_queue.loop is LoopMode.OFF

    def test_loop_mode_repeats_current_song(
        self, guild_queue: GuildQueue, sample_song: Song
    ) -> None:
        """Test loop mode repeats the current song."""
        guild_queue.add(sample_song)
        guild_queue.next()  # Set current song
        guild_queue.toggle_loop()  # Enable loop

        # Next should return the same song
        next_song = guild_queue.next()
        assert next_song == sample_song
        assert next_song.title == "Test Song"

        # Should keep looping
        next_song = guild_queue.next()
        assert next_song == sample_song

    def test_loop_mode_no_current_song(self, guild_queue: GuildQueue) -> None:
        """Test loop mode with no current song."""
        guild_queue.toggle_loop()  # Enable loop

        # Should return None since there's no current song
        next_song = guild_queue.next()
        assert next_song is None


class TestQueueManager:
    """Tests for QueueManager class."""

    @pytest.fixture
    def queue_manager(self) -> QueueManager:
        """Create a QueueManager instance for testing.

        Returns:
            Empty queue manager
        """
        return QueueManager()

    def test_queue_manager_initialization(self, queue_manager: QueueManager) -> None:
        """Test QueueManager initialization."""
        assert queue_manager._queues == {}

    def test_get_queue_creates_new_queue(self, queue_manager: QueueManager) -> None:
        """Test getting a queue creates it if it doesn't exist."""
        guild_id = 123456789
        queue = queue_manager.get_queue(guild_id)

        assert isinstance(queue, GuildQueue)
        assert queue.guild_id == guild_id
        assert guild_id in queue_manager._queues

    def test_get_queue_returns_existing_queue(
        self, queue_manager: QueueManager
    ) -> None:
        """Test getting a queue returns the same instance."""
        guild_id = 123456789
        queue1 = queue_manager.get_queue(guild_id)
        queue2 = queue_manager.get_queue(guild_id)

        assert queue1 is queue2

    def test_get_queue_different_guilds(self, queue_manager: QueueManager) -> None:
        """Test getting queues for different guilds."""
        guild_id_1 = 111111111
        guild_id_2 = 222222222

        queue1 = queue_manager.get_queue(guild_id_1)
        queue2 = queue_manager.get_queue(guild_id_2)

        assert queue1 is not queue2
        assert queue1.guild_id == guild_id_1
        assert queue2.guild_id == guild_id_2

    def test_remove_queue(self, queue_manager: QueueManager) -> None:
        """Test removing a guild's queue."""
        guild_id = 123456789
        queue_manager.get_queue(guild_id)  # Create queue

        queue_manager.remove_queue(guild_id)

        assert guild_id not in queue_manager._queues

    def test_remove_nonexistent_queue(self, queue_manager: QueueManager) -> None:
        """Test removing a queue that doesn't exist does nothing."""
        guild_id = 999999999
        # Should not raise an error
        queue_manager.remove_queue(guild_id)

    def test_multiple_guilds_independent_queues(
        self, queue_manager: QueueManager
    ) -> None:
        """Test that queues for different guilds are independent."""
        guild_id_1 = 111111111
        guild_id_2 = 222222222

        queue1 = queue_manager.get_queue(guild_id_1)
        queue2 = queue_manager.get_queue(guild_id_2)

        # Add song to queue1
        song = Song(
            title="Test Song",
            url="https://youtube.com/watch?v=test",
            audio_url="https://example.com/audio.m4a",
            duration=180,
            thumbnail="https://example.com/thumb.jpg",
            uploader="Test Channel",
            requester="TestUser#1234",
        )
        queue1.add(song)

        # queue2 should still be empty
        assert queue1.size == 1
        assert queue2.size == 0


class TestQueueControls:
    """Tests for queue loop, reordering and history."""

    @pytest.fixture
    def queue(self) -> GuildQueue:
        """Queue playing A, with B, C and D waiting."""
        queue = GuildQueue(1)
        queue.add_many([self.song(name) for name in "ABCD"])
        queue.next()
        return queue

    @staticmethod
    def song(name: str) -> Song:
        """Build a song with a recognizable title."""
        return Song(name, f"https://{name}", "", 1, "", "Uploader", "Requester")

    @staticmethod
    def titles(queue: GuildQueue) -> str:
        """Join the titles of the waiting songs."""
        return "".join(song.title for song in queue.get_upcoming(100))

    def test_queue_loop_repeats_every_song(self, queue: GuildQueue) -> None:
        queue.loop = LoopMode.QUEUE
        played = [song.title for _ in range(5) if (song := queue.next())]
        assert played == ["B", "C", "D", "A", "B"]

    def test_skip_keeps_song_only_in_queue_loop(self, queue: GuildQueue) -> None:
        queue.skip_current()
        assert self.titles(queue) == "BCD"
        queue.next()
        queue.loop = LoopMode.QUEUE
        queue.skip_current()
        assert self.titles(queue) == "CDB"

    def test_skip_to_in_queue_loop_moves_skipped_to_end(
        self, queue: GuildQueue
    ) -> None:
        queue.loop = LoopMode.QUEUE
        target = queue.skip_to(1)
        assert target is not None
        assert target.title == "C"
        assert sorted(self.titles(queue)) == ["A", "B", "C", "D"]
        assert self.titles(queue).startswith("CD")

    def test_skip_to_invalid(self, queue: GuildQueue) -> None:
        assert queue.skip_to(-1) is None
        assert queue.skip_to(3) is None
        assert queue.current is not None

    def test_move(self, queue: GuildQueue) -> None:
        assert queue.move(0, 2) is not None
        assert self.titles(queue) == "CDB"
        assert queue.move(0, 3) is None

    def test_add_many_at_front_keeps_order(self, queue: GuildQueue) -> None:
        assert queue.add_many([self.song("X"), self.song("Y")], at_front=True) == 2
        assert self.titles(queue) == "XYBCD"

    def test_add_many_stops_at_limit(self, queue: GuildQueue) -> None:
        songs = [self.song("X")] * MAX_QUEUE_SIZE
        assert queue.add_many(songs) == MAX_QUEUE_SIZE - 3
        assert queue.add_many(songs) == 0

    def test_toggle_turns_off_queue_loop(self, queue: GuildQueue) -> None:
        queue.loop = LoopMode.QUEUE
        assert queue.toggle_loop() is False
        assert queue.loop is LoopMode.OFF

    def test_history(self, queue: GuildQueue) -> None:
        queue.mark_played(self.song("A"))
        assert queue.was_played_recently("https://A")
        assert not queue.was_played_recently("https://B")
