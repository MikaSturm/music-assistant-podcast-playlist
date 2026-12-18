"""Tests for the Podcast Playlist provider initialization."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from podcast_playlist.const import (
    CONF_ADD_POSITION_PREFIX,
    CONF_PODCASTS,
    CONF_REFRESH_INTERVAL,
    CONF_RSS_FEEDS,
    CONF_SYNC_LIBRARY_PLAYLIST,
    DEFAULT_ADD_POSITION,
    DEFAULT_REFRESH_INTERVAL,
)


@pytest.fixture
def mock_mass() -> MagicMock:
    """Create a mock MusicAssistant instance."""
    mass = MagicMock()
    mass.cache = AsyncMock()
    mass.cache.get = AsyncMock(return_value=None)
    mass.cache.set = AsyncMock()
    mass.tasks = MagicMock()
    mass.tasks.register_scheduled_task = MagicMock()
    mass.tasks.unregister_scheduled_task = MagicMock()
    mass.music = AsyncMock()
    mass.music.podcasts = AsyncMock()
    mass.music.podcasts.library_items = AsyncMock(return_value=[])
    return mass


@pytest.fixture
def mock_manifest() -> MagicMock:
    """Create a mock ProviderManifest."""
    manifest = MagicMock()
    manifest.domain = "podcast_playlist"
    manifest.name = "Podcast Playlist"
    return manifest


@pytest.fixture
def mock_config() -> MagicMock:
    """Create a mock ProviderConfig."""
    config = MagicMock()
    config.instance_id = "podcast_playlist--test"
    config.name = None
    config.values = {}
    config.get_value = MagicMock(return_value=None)
    return config


async def test_provider_config_entries(
    mock_mass: MagicMock, mock_manifest: MagicMock, mock_config: MagicMock
) -> None:
    """Test that the provider returns the expected base config entries."""
    from podcast_playlist import PodcastPlaylistProvider, SUPPORTED_FEATURES

    provider = PodcastPlaylistProvider(
        mock_mass, mock_manifest, mock_config, SUPPORTED_FEATURES
    )
    entries = await provider.get_config_entries()

    keys = {entry.key for entry in entries}
    assert CONF_PODCASTS in keys
    assert CONF_RSS_FEEDS in keys
    assert CONF_REFRESH_INTERVAL in keys
    assert CONF_SYNC_LIBRARY_PLAYLIST in keys


async def test_provider_per_podcast_config_entries(
    mock_mass: MagicMock, mock_manifest: MagicMock, mock_config: MagicMock
) -> None:
    """Test that per-podcast add position entries are generated for selected podcasts."""
    from podcast_playlist import PodcastPlaylistProvider, SUPPORTED_FEATURES

    # Simulate two selected podcasts
    selected = ["library://podcast/1", "library://podcast/2"]
    mock_config.get_value = MagicMock(
        side_effect=lambda key, default=None: selected if key == CONF_PODCASTS else default
    )

    # Mock podcast options
    mock_podcast1 = MagicMock()
    mock_podcast1.uri = "library://podcast/1"
    mock_podcast1.name = "Podcast One"
    mock_podcast2 = MagicMock()
    mock_podcast2.uri = "library://podcast/2"
    mock_podcast2.name = "Podcast Two"
    mock_mass.music.podcasts.library_items = AsyncMock(
        return_value=[mock_podcast1, mock_podcast2]
    )

    provider = PodcastPlaylistProvider(
        mock_mass, mock_manifest, mock_config, SUPPORTED_FEATURES
    )
    provider.get_config_value = MagicMock(
        side_effect=lambda key, default=None: selected if key == CONF_PODCASTS else default
    )

    entries = await provider.get_config_entries()
    keys = {entry.key for entry in entries}

    # Should have per-podcast entries
    assert f"{CONF_ADD_POSITION_PREFIX}library://podcast/1" in keys
    assert f"{CONF_ADD_POSITION_PREFIX}library://podcast/2" in keys


async def test_provider_supported_features() -> None:
    """Test that the provider declares the correct features."""
    from music_assistant_models.enums import ProviderFeature

    from podcast_playlist.const import SUPPORTED_FEATURES

    assert ProviderFeature.BROWSE in SUPPORTED_FEATURES
    assert ProviderFeature.SCROBBLE in SUPPORTED_FEATURES
