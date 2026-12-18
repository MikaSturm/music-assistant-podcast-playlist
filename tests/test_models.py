"""Tests for the Podcast Playlist provider."""

from __future__ import annotations

from podcast_playlist.const import (
    ADD_POSITION_BOTTOM,
    ADD_POSITION_DEFAULT,
    ADD_POSITION_TOP,
    CONF_ADD_POSITION_PREFIX,
    CONF_DEFAULT_ADD_POSITION,
    CONF_INITIAL_EPISODE_LIMIT,
    CONF_MANAGED_PLAYLIST,
    CONF_PODCASTS,
    CONF_REFRESH_INTERVAL,
    DEFAULT_ADD_POSITION,
    DEFAULT_INITIAL_EPISODE_LIMIT,
    DEFAULT_MANAGED_PLAYLIST,
    DEFAULT_REFRESH_INTERVAL,
    LIBRARY_PLAYLIST_NAME,
    MANAGED_PLAYLIST_CREATE_NEW,
)
from podcast_playlist.models import PlaylistState, PodcastState, TrackedEpisode


def test_playlist_state_serialization() -> None:
    """Test that PlaylistState can be serialized and deserialized."""
    from datetime import UTC, datetime

    state = PlaylistState(
        episodes=[
            TrackedEpisode(
                uri="podcast1://episode/1",
                podcast_uri="podcast1://podcast/1",
                podcast_name="Test Podcast",
                episode_name="Episode 1",
                date_added=datetime.now(UTC),
                duration=3600.0,
                fully_played=False,
            )
        ],
        podcasts={
            "podcast1://podcast/1": PodcastState(
                uri="podcast1://podcast/1",
                name="Test Podcast",
                known_episode_uris=["podcast1://episode/1"],
            )
        },
        library_playlist_id="42",
        playlist_choice="42",
    )

    data = state.to_dict()
    restored = PlaylistState.from_dict(data)

    assert len(restored.episodes) == 1
    assert restored.episodes[0].uri == "podcast1://episode/1"
    assert restored.episodes[0].podcast_name == "Test Podcast"
    assert len(restored.podcasts) == 1
    assert restored.library_playlist_id == "42"
    assert restored.playlist_choice == "42"


def test_tracked_episode_defaults() -> None:
    """Test TrackedEpisode default values."""
    from datetime import UTC, datetime

    episode = TrackedEpisode(
        uri="test://episode/1",
        podcast_uri="test://podcast/1",
        podcast_name="Test",
        episode_name="Ep 1",
        date_added=datetime.now(UTC),
    )

    assert episode.duration == 0
    assert episode.fully_played is False


def test_podcast_state_defaults() -> None:
    """Test PodcastState default values."""
    state = PodcastState(uri="test://podcast/1", name="Test")

    assert state.known_episode_uris == []
    assert state.last_refresh is None


def test_const_values() -> None:
    """Test that constant values are correct."""
    assert ADD_POSITION_TOP == "top"
    assert ADD_POSITION_BOTTOM == "bottom"
    assert ADD_POSITION_DEFAULT == "default"
    assert DEFAULT_ADD_POSITION == ADD_POSITION_BOTTOM
    assert DEFAULT_REFRESH_INTERVAL == 1
    assert DEFAULT_INITIAL_EPISODE_LIMIT == 5
    assert LIBRARY_PLAYLIST_NAME == "Podcast Playlist"
    assert CONF_PODCASTS == "podcasts"
    assert CONF_ADD_POSITION_PREFIX == "add_position_"
    assert CONF_DEFAULT_ADD_POSITION == "default_add_position"
    assert CONF_REFRESH_INTERVAL == "refresh_interval"
    assert CONF_INITIAL_EPISODE_LIMIT == "initial_episode_limit"
    assert CONF_MANAGED_PLAYLIST == "managed_playlist"
    assert MANAGED_PLAYLIST_CREATE_NEW == "create_new"
    assert DEFAULT_MANAGED_PLAYLIST == MANAGED_PLAYLIST_CREATE_NEW
