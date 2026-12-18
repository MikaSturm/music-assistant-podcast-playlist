"""Tests for the Podcast Playlist provider initialization."""

from __future__ import annotations

import json
import re
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from music_assistant_models.translations import TRANSLATION_RESOLVER

from podcast_playlist.const import (
    CONF_ADD_POSITION_PREFIX,
    CONF_DEFAULT_ADD_POSITION,
    CONF_INITIAL_EPISODE_LIMIT,
    CONF_MANAGED_PLAYLIST,
    CONF_PLAYLIST_PREFIX,
    CONF_PODCASTS,
    CONF_REFRESH_INTERVAL,
)

PROVIDER_PATH = Path(__file__).parents[1] / "podcast_playlist"
TRANSLATION_PREFIX = "provider.podcast_playlist."


def _flatten_strings(data: dict[str, Any], prefix: str = "") -> dict[str, str]:
    result: dict[str, str] = {}
    for key, value in data.items():
        full_key = f"{prefix}{key}"
        if isinstance(value, dict):
            result.update(_flatten_strings(value, f"{full_key}."))
        elif isinstance(value, str):
            result[full_key] = value
    return result


def _load_strings(filename: str) -> dict[str, str]:
    path = PROVIDER_PATH / filename
    data = json.loads(path.read_text(encoding="utf-8"))
    return _flatten_strings(data, TRANSLATION_PREFIX)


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
    mass.music.playlists = AsyncMock()
    mass.music.playlists.library_items = AsyncMock(return_value=[])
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
    from podcast_playlist import SUPPORTED_FEATURES, PodcastPlaylistProvider

    provider = PodcastPlaylistProvider(mock_mass, mock_manifest, mock_config, SUPPORTED_FEATURES)
    entries = await provider.get_config_entries()

    keys = {entry.key for entry in entries}
    assert CONF_PODCASTS in keys
    assert CONF_REFRESH_INTERVAL in keys
    assert CONF_INITIAL_EPISODE_LIMIT in keys
    assert CONF_MANAGED_PLAYLIST in keys
    assert CONF_DEFAULT_ADD_POSITION in keys
    for entry in entries:
        assert entry.label is None
        assert entry.description is None
        assert all(option.title is None for option in entry.options)


async def test_provider_per_podcast_config_entries(
    mock_mass: MagicMock, mock_manifest: MagicMock, mock_config: MagicMock
) -> None:
    """Test that per-podcast entries are generated for selected podcasts."""
    from podcast_playlist import SUPPORTED_FEATURES, PodcastPlaylistProvider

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
    mock_mass.music.podcasts.library_items = AsyncMock(return_value=[mock_podcast1, mock_podcast2])

    provider = PodcastPlaylistProvider(mock_mass, mock_manifest, mock_config, SUPPORTED_FEATURES)
    provider.get_config_value = MagicMock(
        side_effect=lambda key, default=None: selected if key == CONF_PODCASTS else default
    )

    entries = await provider.get_config_entries()
    keys = {entry.key for entry in entries}

    # Should have per-podcast entries
    assert f"{CONF_ADD_POSITION_PREFIX}library://podcast/1" in keys
    assert f"{CONF_ADD_POSITION_PREFIX}library://podcast/2" in keys
    assert f"{CONF_PLAYLIST_PREFIX}library://podcast/1" in keys
    assert f"{CONF_PLAYLIST_PREFIX}library://podcast/2" in keys

    entries_by_key = {entry.key: entry for entry in entries}
    add_position = entries_by_key[f"{CONF_ADD_POSITION_PREFIX}library://podcast/1"]
    assert add_position.translation_key == "podcast_add_position"
    assert add_position.translation_params == ["Podcast One"]
    assert add_position.label is None
    assert all(option.title is None for option in add_position.options)

    playlist = entries_by_key[f"{CONF_PLAYLIST_PREFIX}library://podcast/1"]
    assert playlist.translation_key == "podcast_playlist"
    assert playlist.translation_params == ["Podcast One"]
    assert playlist.label is None
    assert playlist.options[0].title is None


async def test_provider_supported_features() -> None:
    """Test that the provider declares the correct features."""
    from music_assistant_models.enums import ProviderFeature

    from podcast_playlist.const import SUPPORTED_FEATURES

    # SCROBBLE is required to receive playback progress reports.
    # BROWSE must not be present: the provider no longer exposes a
    # virtual playlist, it only maintains a library playlist.
    assert ProviderFeature.SCROBBLE in SUPPORTED_FEATURES
    assert ProviderFeature.BROWSE not in SUPPORTED_FEATURES


def test_translation_files_have_matching_keys_and_placeholders() -> None:
    """Test that the German locale mirrors every English source string."""
    english = _load_strings("strings.json")
    german = _load_strings("translations/de.json")

    assert english.keys() == german.keys()
    for key, english_text in english.items():
        english_placeholders = set(re.findall(r"\{[^{}]+\}", english_text))
        german_placeholders = set(re.findall(r"\{[^{}]+\}", german[key]))
        assert german_placeholders == english_placeholders, key


async def test_german_config_entry_serialization(
    mock_mass: MagicMock, mock_manifest: MagicMock, mock_config: MagicMock
) -> None:
    """Test that config entries resolve their German labels and option titles."""
    from podcast_playlist import SUPPORTED_FEATURES, PodcastPlaylistProvider

    selected = ["library://podcast/1"]
    mock_podcast = MagicMock()
    mock_podcast.uri = selected[0]
    mock_podcast.name = "Podcast One"
    mock_mass.music.podcasts.library_items = AsyncMock(return_value=[mock_podcast])

    provider = PodcastPlaylistProvider(mock_mass, mock_manifest, mock_config, SUPPORTED_FEATURES)
    provider.get_config_value = MagicMock(
        side_effect=lambda key, default=None: selected if key == CONF_PODCASTS else default
    )
    entries = await provider.get_config_entries()
    german = _load_strings("translations/de.json")

    def resolve(key: str, owner: str | None = None, params: list[str] | None = None) -> str | None:
        full_key = key if key.startswith(TRANSLATION_PREFIX) else f"{owner}.{key}"
        text = german.get(full_key)
        return text.format(*params) if text is not None and params else text

    token = TRANSLATION_RESOLVER.set(resolve)
    try:
        serialized = {
            entry.key: replace(entry, translation_owner=provider.translation_owner).to_dict()
            for entry in entries
        }
    finally:
        TRANSLATION_RESOLVER.reset(token)

    base = f"{TRANSLATION_PREFIX}config_entries"
    default_position = serialized[CONF_DEFAULT_ADD_POSITION]
    assert default_position["label"] == german[f"{base}.default_add_position.label"]
    assert [option["title"] for option in default_position["options"]] == [
        german[f"{base}.default_add_position.options.bottom"],
        german[f"{base}.default_add_position.options.top"],
    ]
    assert (
        serialized[CONF_MANAGED_PLAYLIST]["options"][0]["title"]
        == german[f"{base}.managed_playlist.options.create_new"]
    )
    assert serialized[CONF_PODCASTS]["options"][0]["title"] == "Podcast One"

    add_position_key = f"{CONF_ADD_POSITION_PREFIX}{selected[0]}"
    add_position = serialized[add_position_key]
    assert add_position["label"] == german[f"{base}.podcast_add_position.label"].format(
        "Podcast One"
    )
    assert [option["title"] for option in add_position["options"]] == [
        german[f"{base}.podcast_add_position.options.default"],
        german[f"{base}.podcast_add_position.options.top"],
        german[f"{base}.podcast_add_position.options.bottom"],
    ]
    assert (
        add_position["category_label"]
        == german[f"{TRANSLATION_PREFIX}config_categories.podcast_options"]
    )

    playlist_key = f"{CONF_PLAYLIST_PREFIX}{selected[0]}"
    playlist = serialized[playlist_key]
    assert playlist["label"] == german[f"{base}.podcast_playlist.label"].format("Podcast One")
    assert playlist["options"][0]["title"] == german[f"{base}.podcast_playlist.options.default"]


async def test_refresh_task_uses_translation(
    mock_mass: MagicMock, mock_manifest: MagicMock, mock_config: MagicMock
) -> None:
    """Test that the scheduled refresh task has a translation key and English fallback."""
    from podcast_playlist import SUPPORTED_FEATURES, PodcastPlaylistProvider

    provider = PodcastPlaylistProvider(mock_mass, mock_manifest, mock_config, SUPPORTED_FEATURES)
    provider.get_config_value = MagicMock(return_value=1)
    provider.playlist_manager = MagicMock()
    provider.playlist_manager.refresh = AsyncMock()

    await provider.loaded_in_mass()

    task_kwargs = mock_mass.tasks.register_scheduled_task.call_args.kwargs
    english = _load_strings("strings.json")
    task_text = english[f"{TRANSLATION_PREFIX}background_task.refresh_podcast_episodes"]
    assert task_kwargs["name"] == task_text
    assert task_kwargs["translation_key"] == "refresh_podcast_episodes"
    assert task_kwargs["translation_owner"] == provider.translation_owner
