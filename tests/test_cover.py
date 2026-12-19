"""Tests for the playlist collage cover update logic."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from music_assistant_models.enums import ImageType
from music_assistant_models.media_items import MediaItemImage, Playlist, Podcast
from music_assistant_models.media_items.metadata import MediaItemMetadata
from music_assistant_models.unique_list import UniqueList

from podcast_playlist.models import PodcastState
from podcast_playlist.playlist_manager import PlaylistManager

PODCAST_URI = "library://podcast/1"
COVER_PATH = "https://example.com/cover.jpg"


def _thumb(path: str, provider: str = "builtin") -> MediaItemImage:
    return MediaItemImage(type=ImageType.THUMB, path=path, provider=provider)


def _playlist(images: list[MediaItemImage] | None = None) -> Playlist:
    return Playlist(
        item_id="1",
        provider="builtin",
        name="Podcast Playlist",
        provider_mappings=set(),
        metadata=MediaItemMetadata(images=UniqueList(images or [])),
    )


def _podcast(with_cover: bool = True) -> MagicMock:
    podcast = MagicMock(spec=Podcast)
    podcast.metadata = MediaItemMetadata(
        images=UniqueList([_thumb(COVER_PATH, provider="rss")]) if with_cover else []
    )
    return podcast


def _manager() -> PlaylistManager:
    provider = MagicMock()
    provider.instance_id = "podcast_playlist--test"
    provider.mass = MagicMock()
    provider.mass.cache = AsyncMock()
    provider.mass.cache.get = AsyncMock(return_value=None)
    provider.logger = MagicMock()
    provider.mass.music = AsyncMock()
    provider.mass.metadata = AsyncMock()
    provider.get_config_value = MagicMock(return_value=None)
    mgr = PlaylistManager(provider)
    mgr._state.podcasts[PODCAST_URI] = PodcastState(
        uri=PODCAST_URI, name="Podcast", cover_path=COVER_PATH
    )
    return mgr


@pytest.mark.asyncio
async def test_fingerprint_unchanged_skips_regeneration() -> None:
    """Same lineup/artwork fingerprint -> no cover regeneration."""
    mgr = _manager()
    playlist = _playlist()
    mgr._state.cover_fingerprints["1"] = mgr._cover_fingerprint([PODCAST_URI])

    await mgr._update_playlist_cover(playlist, [PODCAST_URI])

    mgr.mass.metadata.store_custom_image.assert_not_called()
    mgr.mass.music.playlists.update_playlist.assert_not_called()


@pytest.mark.asyncio
async def test_lineup_changed_regenerates_cover() -> None:
    """Changed fingerprint -> collage is stored and the playlist updated."""
    mgr = _manager()
    playlist = _playlist()
    mgr.mass.music.get_item_by_uri = AsyncMock(return_value=_podcast())
    stored_image = _thumb("custom_images/podcast_playlist.1.ab12cd34.png")
    mgr.mass.metadata.store_custom_image = AsyncMock(return_value=stored_image)

    with (
        patch(
            "music_assistant.helpers.images.get_image_data",
            AsyncMock(return_value=b"fake-image-bytes"),
        ),
        patch(
            "podcast_playlist.playlist_manager.create_collage",
            MagicMock(return_value=b"collage-png"),
        ) as mock_collage,
    ):
        await mgr._update_playlist_cover(playlist, [PODCAST_URI])

    mock_collage.assert_called_once_with([b"fake-image-bytes"])
    mgr.mass.metadata.store_custom_image.assert_awaited_once()
    prefix = mgr.mass.metadata.store_custom_image.call_args.kwargs["name_prefix"]
    assert prefix == "podcast_playlist.1"
    mgr.mass.music.playlists.update_playlist.assert_awaited_once()
    call = mgr.mass.music.playlists.update_playlist.call_args
    assert call.args[0] == "1"
    assert call.kwargs.get("overwrite") is True
    updated = call.args[1]
    assert updated.metadata.images is not None
    assert list(updated.metadata.images) == [stored_image]
    # fingerprint recorded from the refreshed cover paths
    assert mgr._state.cover_fingerprints["1"] == mgr._cover_fingerprint([PODCAST_URI])


@pytest.mark.asyncio
async def test_user_artwork_never_overridden() -> None:
    """A thumb that is not ours -> cover left untouched, no fingerprint recorded."""
    mgr = _manager()
    playlist = _playlist([_thumb("https://example.com/user-set.jpg", provider="spotify")])

    await mgr._update_playlist_cover(playlist, [PODCAST_URI])

    mgr.mass.metadata.store_custom_image.assert_not_called()
    mgr.mass.music.playlists.update_playlist.assert_not_called()
    assert mgr._state.cover_fingerprints == {}


@pytest.mark.asyncio
async def test_old_own_thumb_replaced_and_deleted() -> None:
    """An existing plugin collage is replaced; the old file is deleted."""
    mgr = _manager()
    old_thumb = _thumb("custom_images/podcast_playlist.1.old12345.png")
    playlist = _playlist([old_thumb])
    mgr.mass.music.get_item_by_uri = AsyncMock(return_value=_podcast())
    new_thumb = _thumb("custom_images/podcast_playlist.1.new67890.png")
    mgr.mass.metadata.store_custom_image = AsyncMock(return_value=new_thumb)

    with (
        patch(
            "music_assistant.helpers.images.get_image_data",
            AsyncMock(return_value=b"fake-image-bytes"),
        ),
        patch(
            "podcast_playlist.playlist_manager.create_collage",
            MagicMock(return_value=b"collage-png"),
        ),
    ):
        await mgr._update_playlist_cover(playlist, [PODCAST_URI])

    mgr.mass.metadata.delete_custom_image.assert_awaited_once_with(old_thumb)
    call = mgr.mass.music.playlists.update_playlist.call_args
    updated = call.args[1]
    assert list(updated.metadata.images or []) == [new_thumb]


@pytest.mark.asyncio
async def test_no_artwork_available_keeps_fingerprint_unrecorded() -> None:
    """Podcasts without cover art -> no upload, no fingerprint (retry later)."""
    mgr = _manager()
    playlist = _playlist()
    mgr.mass.music.get_item_by_uri = AsyncMock(return_value=_podcast(with_cover=False))

    with patch(
        "music_assistant.helpers.images.get_image_data",
        AsyncMock(return_value=b"fake-image-bytes"),
    ):
        await mgr._update_playlist_cover(playlist, [PODCAST_URI])

    mgr.mass.metadata.store_custom_image.assert_not_called()
    mgr.mass.music.playlists.update_playlist.assert_not_called()
    assert mgr._state.cover_fingerprints == {}


@pytest.mark.asyncio
async def test_cover_generation_failure_does_not_propagate() -> None:
    """Errors inside cover generation are swallowed with a warning."""
    mgr = _manager()
    playlist = _playlist()
    mgr.mass.music.get_item_by_uri = AsyncMock(side_effect=Exception("network down"))

    # must not raise
    await mgr._update_playlist_cover(playlist, [PODCAST_URI])

    mgr.mass.metadata.store_custom_image.assert_not_called()
    assert mgr._state.cover_fingerprints == {}


def test_cover_fingerprint_changes_with_lineup_and_artwork() -> None:
    """Fingerprint reflects both the lineup and the recorded cover paths."""
    mgr = _manager()
    base = mgr._cover_fingerprint([PODCAST_URI])
    assert base == mgr._cover_fingerprint([PODCAST_URI])  # stable

    # artwork change alters the fingerprint
    mgr._state.podcasts[PODCAST_URI].cover_path = "https://example.com/new.jpg"
    assert mgr._cover_fingerprint([PODCAST_URI]) != base

    # lineup change alters the fingerprint
    mgr._state.podcasts[PODCAST_URI].cover_path = COVER_PATH
    mgr._state.podcasts["library://podcast/2"] = PodcastState(
        uri="library://podcast/2", name="Other", cover_path=COVER_PATH
    )
    assert mgr._cover_fingerprint([PODCAST_URI, "library://podcast/2"]) != base
