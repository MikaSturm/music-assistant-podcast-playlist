"""Regression tests for finished-episode removal from managed playlists.

MA playlist positions are 1-based and guarded: remove_playlist_tracks
refuses the removal when the item at a position no longer matches the
given uri ("playlist changed since it was listed"). These tests pin the
position computation in _remove_from_library_playlists.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from podcast_playlist.playlist_manager import PlaylistManager

EPISODE_URI = "podcastfeed--abc://podcast_episode/ep1"


def _manager() -> PlaylistManager:
    provider = MagicMock()
    provider.instance_id = "podcast_playlist--test"
    provider.mass = MagicMock()
    provider.mass.cache = AsyncMock()
    provider.mass.cache.get = AsyncMock(return_value=None)
    provider.logger = MagicMock()
    provider.mass.music = AsyncMock()
    provider.get_config_value = MagicMock(return_value=None)
    mgr = PlaylistManager(provider)
    playlist = SimpleNamespace(item_id="1", name="Podcast Playlist")
    mgr._resolve_removal_target = AsyncMock(return_value=playlist)  # type: ignore[method-assign]
    return mgr


@pytest.mark.asyncio
async def test_removal_uses_one_based_track_positions() -> None:
    """Positions come from the tracks' own 1-based position values."""
    mgr = _manager()
    mgr.mass.music.playlists.tracks = AsyncMock(
        return_value=[
            SimpleNamespace(uri="uri://a", position=1),
            SimpleNamespace(uri=None, position=2),  # must not shift positions
            SimpleNamespace(uri=EPISODE_URI, position=3),
        ]
    )

    await mgr._remove_from_library_playlists(EPISODE_URI)

    mgr.mass.music.playlists.remove_playlist_tracks.assert_awaited_once_with(
        "1", (3,), [EPISODE_URI]
    )


@pytest.mark.asyncio
async def test_removal_falls_back_to_one_based_enumeration() -> None:
    """Tracks without a position attribute fall back to 1-based enumeration."""
    mgr = _manager()
    mgr.mass.music.playlists.tracks = AsyncMock(
        return_value=[
            SimpleNamespace(uri="uri://a"),
            SimpleNamespace(uri=EPISODE_URI),
        ]
    )

    await mgr._remove_from_library_playlists(EPISODE_URI)

    mgr.mass.music.playlists.remove_playlist_tracks.assert_awaited_once_with(
        "1", (2,), [EPISODE_URI]
    )


@pytest.mark.asyncio
async def test_removal_skips_when_episode_not_in_playlist() -> None:
    """No remove call when the episode is not in the playlist."""
    mgr = _manager()
    mgr.mass.music.playlists.tracks = AsyncMock(
        return_value=[SimpleNamespace(uri="uri://a", position=1)]
    )

    await mgr._remove_from_library_playlists(EPISODE_URI)

    mgr.mass.music.playlists.remove_playlist_tracks.assert_not_called()
