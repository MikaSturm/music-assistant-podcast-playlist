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

    result = await mgr._remove_from_library_playlists(EPISODE_URI)

    assert result is True
    mgr.mass.music.playlists.remove_playlist_tracks.assert_not_called()


@pytest.mark.asyncio
async def test_removal_reports_failure() -> None:
    """A failing remove_playlist_tracks call makes the removal report False."""
    mgr = _manager()
    mgr.mass.music.playlists.tracks = AsyncMock(
        return_value=[SimpleNamespace(uri=EPISODE_URI, position=1)]
    )
    mgr.mass.music.playlists.remove_playlist_tracks = AsyncMock(
        side_effect=Exception("playlist changed since it was listed")
    )

    result = await mgr._remove_from_library_playlists(EPISODE_URI)

    assert result is False


@pytest.mark.asyncio
async def test_mark_finished_records_failed_removal_for_retry() -> None:
    """A failed playlist removal is recorded in pending_playlist_removal."""
    mgr = _manager()
    mgr._remove_from_library_playlists = AsyncMock(return_value=False)  # type: ignore[method-assign]

    await mgr.mark_episode_finished(EPISODE_URI)

    assert mgr._state.pending_playlist_removal == [EPISODE_URI]


@pytest.mark.asyncio
async def test_mark_finished_successful_removal_not_recorded() -> None:
    """A successful playlist removal is not added to the retry list."""
    mgr = _manager()
    mgr._remove_from_library_playlists = AsyncMock(return_value=True)  # type: ignore[method-assign]

    await mgr.mark_episode_finished(EPISODE_URI)

    assert mgr._state.pending_playlist_removal == []


@pytest.mark.asyncio
async def test_finish_check_retries_failed_removal() -> None:
    """A pending retry is re-attempted and dropped once it succeeds."""
    mgr = _manager()
    mgr._state.pending_playlist_removal = [EPISODE_URI]
    mgr._managed_playlist_track_uris = AsyncMock(return_value={EPISODE_URI})  # type: ignore[method-assign]
    # finished_since (windowed query) empty, fully_played (unfiltered) contains the episode
    mgr._playlog_fully_played = AsyncMock(side_effect=[set(), {EPISODE_URI}])  # type: ignore[method-assign]
    mgr._remove_from_library_playlists = AsyncMock(return_value=True)  # type: ignore[method-assign]

    await mgr.check_finished_episodes()

    mgr._remove_from_library_playlists.assert_awaited_once_with(EPISODE_URI)
    assert mgr._state.pending_playlist_removal == []


@pytest.mark.asyncio
async def test_finish_check_retry_kept_on_failure() -> None:
    """A pending retry stays in the list while the removal keeps failing."""
    mgr = _manager()
    mgr._state.pending_playlist_removal = [EPISODE_URI]
    mgr._managed_playlist_track_uris = AsyncMock(return_value={EPISODE_URI})  # type: ignore[method-assign]
    mgr._playlog_fully_played = AsyncMock(side_effect=[set(), {EPISODE_URI}])  # type: ignore[method-assign]
    mgr._remove_from_library_playlists = AsyncMock(return_value=False)  # type: ignore[method-assign]

    await mgr.check_finished_episodes()

    assert mgr._state.pending_playlist_removal == [EPISODE_URI]


@pytest.mark.asyncio
async def test_finish_check_drops_relistened_retry() -> None:
    """A re-listen (played flag cleared) drops the retry without removing."""
    mgr = _manager()
    mgr._state.pending_playlist_removal = [EPISODE_URI]
    mgr._managed_playlist_track_uris = AsyncMock(return_value={EPISODE_URI})  # type: ignore[method-assign]
    mgr._playlog_fully_played = AsyncMock(side_effect=[set(), set()])  # type: ignore[method-assign]
    mgr._remove_from_library_playlists = AsyncMock(return_value=True)  # type: ignore[method-assign]

    await mgr.check_finished_episodes()

    mgr._remove_from_library_playlists.assert_not_called()
    assert mgr._state.pending_playlist_removal == []
