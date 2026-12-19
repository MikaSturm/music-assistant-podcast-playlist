"""Playlist manager for the Podcast Playlist provider.

Handles fetching episodes from selected podcasts, maintaining the library
playlist of unfinished episodes, and detecting finished episodes.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import time
from dataclasses import replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from music_assistant_models.enums import ImageType, MediaType
from music_assistant_models.media_items import (
    MediaItemImage,
    Playlist,
    Podcast,
    PodcastEpisode,
)

from .collage import create_collage
from .const import (
    ADD_POSITION_BOTTOM,
    ADD_POSITION_DEFAULT,
    ADD_POSITION_TOP,
    CACHE_CATEGORY_STATE,
    CACHE_KEY_TRACKED_EPISODES,
    CONF_ADD_POSITION_PREFIX,
    CONF_DEFAULT_ADD_POSITION,
    CONF_INITIAL_EPISODE_LIMIT,
    CONF_MANAGED_PLAYLIST,
    CONF_PLAYLIST_PREFIX,
    CONF_PODCASTS,
    DEFAULT_ADD_POSITION,
    DEFAULT_INITIAL_EPISODE_LIMIT,
    DEFAULT_MANAGED_PLAYLIST,
    LIBRARY_PLAYLIST_NAME,
    LIBRARY_PLAYLIST_PROVIDER,
    MANAGED_PLAYLIST_CREATE_NEW,
    MAX_EPISODES_PER_PODCAST,
    PLAYLIST_DEFAULT,
)
from .models import PlaylistState, PodcastState, TrackedEpisode

if TYPE_CHECKING:
    from . import PodcastPlaylistProvider

# Local copies of MA constants, deliberately NOT imported from
# music_assistant.constants so the plugin keeps loading on older MA versions.
# Must match MA's CUSTOM_IMAGES_DIRNAME and the name_prefix used when
# uploading covers (see _update_playlist_cover).
CUSTOM_IMAGES_DIR = "custom_images"
COVER_IMAGE_PREFIX = "podcast_playlist."


def _first_thumb_path(item: Podcast) -> str | None:
    """Return the path of the podcast's first thumb image, if any."""
    for img in item.metadata.images or []:
        if img.type == ImageType.THUMB:
            return img.path
    return None


def is_compatible_playlist(playlist: Playlist) -> bool:
    """Return whether a playlist can be managed by this plugin.

    A playlist is compatible when it lives on the builtin provider, is
    editable, and supports podcast episodes. Anything else (e.g. a
    playlist of a music service, a read-only playlist, or a track-only
    playlist) must not be managed.
    """
    if not playlist.is_editable:
        return False
    if MediaType.PODCAST_EPISODE not in playlist.supported_mediatypes:
        return False
    return any(
        mapping.provider_domain == LIBRARY_PLAYLIST_PROVIDER
        for mapping in playlist.provider_mappings
    )


class PlaylistManager:
    """Manages the podcast playlist state and episode tracking."""

    def __init__(self, provider: PodcastPlaylistProvider) -> None:
        """Initialize the playlist manager."""
        self.provider = provider
        self.mass = provider.mass
        self.logger = provider.logger
        # Cache entries are scoped per provider instance so a reinstall
        # (new instance id) starts fresh and instances do not share state.
        self._cache_provider = provider.instance_id
        self._state: PlaylistState = PlaylistState()
        self._lock = asyncio.Lock()

    async def initialize(self) -> None:
        """Load persisted state from cache."""
        async with self._lock:
            cached = await self.mass.cache.get(
                CACHE_KEY_TRACKED_EPISODES,
                provider=self._cache_provider,
                category=CACHE_CATEGORY_STATE,
            )
            if cached:
                try:
                    self._state = PlaylistState.from_dict(cached)
                    self.logger.debug(
                        "Restored playlist state with %d episodes", len(self._state.episodes)
                    )
                except Exception as err:
                    self.logger.warning("Failed to restore playlist state: %s", err)
                    self._state = PlaylistState()

    async def clear_state(self) -> None:
        """Delete the persisted state from cache (used when the plugin is removed)."""
        await self.mass.cache.delete(
            CACHE_KEY_TRACKED_EPISODES,
            provider=self._cache_provider,
            category=CACHE_CATEGORY_STATE,
        )

    async def _save_state(self) -> None:
        """Persist state to cache."""
        await self.mass.cache.set(
            CACHE_KEY_TRACKED_EPISODES,
            self._state.to_dict(),
            provider=self._cache_provider,
            category=CACHE_CATEGORY_STATE,
        )

    async def refresh(self) -> None:
        """Run one unified refresh: new episodes, playlist sync, finish check.

        Runs on a fixed 15-minute loop (aligned with MA's listing cache).
        The playlog finish check runs at the end of every run, outside the
        state lock, so finished episodes are removed even when no podcasts
        are configured or the episode fetch fails.
        """
        async with self._lock:
            self.logger.debug("Starting podcast episode refresh")

            podcast_uris = self._get_configured_podcast_uris()
            if not podcast_uris:
                self.logger.debug("No podcasts configured, skipping episode refresh")
            else:
                for podcast_uri in podcast_uris:
                    try:
                        await self._refresh_podcast(podcast_uri)
                    except Exception as err:
                        self.logger.warning("Failed to refresh podcast %s: %s", podcast_uri, err)

                # Remove episodes that are marked as fully played
                await self._remove_finished_episodes()

                await self._save_state()

                # Sync tracked episodes to their target playlists
                await self._sync_library_playlists()

                self.logger.debug(
                    "Refresh complete, %d episodes tracked", len(self._state.episodes)
                )

        await self.check_finished_episodes()

    def _get_configured_podcast_uris(self) -> list[str]:
        """Return the list of configured podcast URIs (library podcasts only).

        RSS feeds are added to the library via MA's built-in podcast
        providers, so this plugin only monitors library podcasts.
        """
        uris: list[str] = []

        # Library podcasts (multi-value config)
        library_podcasts: list[str] | str = self.provider.get_config_value(CONF_PODCASTS, [])
        if isinstance(library_podcasts, list):
            uris.extend(str(uri) for uri in library_podcasts if uri)
        elif isinstance(library_podcasts, str) and library_podcasts:
            uris.append(library_podcasts)

        return uris

    async def _refresh_podcast(self, podcast_uri: str) -> None:
        """Refresh episodes for a single podcast."""
        self.logger.debug("Refreshing podcast: %s", podcast_uri)

        # Read the effective add position (per-podcast override or main setting)
        add_position = self._get_add_position_for_podcast(podcast_uri)

        # Get or create podcast state.
        # A podcast counts as newly added until we have successfully seen
        # any of its episodes (a failed first fetch keeps it "new").
        if podcast_uri not in self._state.podcasts:
            self._state.podcasts[podcast_uri] = PodcastState(uri=podcast_uri, name="")
        podcast_state = self._state.podcasts[podcast_uri]
        is_new_podcast = not podcast_state.known_episode_uris

        # Fetch the podcast and its episodes
        try:
            podcast = await self.mass.music.get_item_by_uri(podcast_uri)
            if not isinstance(podcast, Podcast):
                self.logger.warning("URI %s is not a podcast", podcast_uri)
                return
            podcast_state.name = podcast.name
            # Record the current cover art path for cover change detection
            podcast_state.cover_path = _first_thumb_path(podcast)
        except Exception as err:
            self.logger.warning("Failed to fetch podcast %s: %s", podcast_uri, err)
            return

        # Fetch episodes from the podcast
        try:
            episodes = await self.mass.music.podcasts.episodes(
                podcast.item_id,
                podcast.provider,
                limit=MAX_EPISODES_PER_PODCAST,
            )
        except Exception as err:
            self.logger.warning("Failed to fetch episodes for podcast %s: %s", podcast.name, err)
            return

        podcast_state.last_refresh = datetime.now(UTC)

        # Find new episodes (not in known_episode_uris and not fully played).
        # Episodes are returned newest-first by the music controller.
        known_uris = set(podcast_state.known_episode_uris)
        new_episodes: list[PodcastEpisode] = []

        for episode in episodes:
            episode_uri = episode.uri
            if not episode_uri:
                # Episodes without a URI cannot be added to a playlist
                continue
            if episode_uri in known_uris:
                continue
            if episode.fully_played:
                # Mark as known but don't add to playlist
                known_uris.add(episode_uri)
                continue
            new_episodes.append(episode)
            known_uris.add(episode_uri)

        podcast_state.known_episode_uris = list(known_uris)

        if not new_episodes:
            return

        # For a newly added podcast, only add its most recent unfinished
        # episodes so the whole history doesn't flood the playlist.
        # The newest episodes are always selected, regardless of the
        # add position setting. All fetched episodes stay marked as
        # known, so older ones are never added later.
        if is_new_podcast:
            initial_limit = int(
                self.provider.get_config_value(
                    CONF_INITIAL_EPISODE_LIMIT, DEFAULT_INITIAL_EPISODE_LIMIT
                )
            )
            if len(new_episodes) > initial_limit:
                self.logger.info(
                    "New podcast %s: adding %d most recent of %d unfinished episodes",
                    podcast.name,
                    initial_limit,
                    len(new_episodes),
                )
                new_episodes = new_episodes[:initial_limit]

        self.logger.info("Found %d new episodes for podcast %s", len(new_episodes), podcast.name)

        # Add new episodes to the playlist as one batch. Episodes are
        # newest-first; the add position only determines where the batch
        # lands in the playlist:
        # - top:    at the top of the playlist, newest first
        # - bottom: at the bottom of the playlist, oldest first
        tracked_episodes: list[TrackedEpisode] = []
        for episode in new_episodes:
            # Episodes without a URI were skipped when collecting new_episodes
            assert episode.uri is not None
            tracked_episodes.append(
                TrackedEpisode(
                    uri=episode.uri,
                    podcast_uri=podcast_uri,
                    podcast_name=podcast.name,
                    episode_name=episode.name,
                    date_added=datetime.now(UTC),
                    duration=episode.duration,
                    fully_played=False,
                )
            )
        if add_position == ADD_POSITION_BOTTOM:
            self._state.episodes.extend(tracked_episodes[::-1])
        else:
            self._state.episodes[0:0] = tracked_episodes

    async def _remove_finished_episodes(self) -> None:
        """Remove episodes that are marked as fully played."""
        before_count = len(self._state.episodes)
        self._state.episodes = [ep for ep in self._state.episodes if not ep.fully_played]
        removed = before_count - len(self._state.episodes)
        if removed > 0:
            self.logger.info("Removed %d finished episodes from playlist", removed)

    async def mark_episode_finished(self, episode_uri: str) -> None:
        """Mark an episode as finished and remove it from managed playlists.

        This applies to any episode, whether it was added by the plugin or
        manually by the user.
        """
        tracked_podcast_uri: str | None = None
        async with self._lock:
            # Mark as finished in our state if tracked
            for episode in self._state.episodes:
                if episode.uri == episode_uri:
                    episode.fully_played = True
                    tracked_podcast_uri = episode.podcast_uri
                    self.logger.debug("Marked episode as finished: %s", episode_uri)
                    break

            await self._remove_finished_episodes()
            await self._save_state()

        # Remove from the managed playlists.
        # Done outside the state lock since it involves network I/O.
        if not await self._remove_from_library_playlists(episode_uri, tracked_podcast_uri):
            # Record the failure so the finish check retries the removal
            # until it succeeds — otherwise the episode would stay in the
            # playlist forever while our state no longer tracks it.
            async with self._lock:
                if episode_uri not in self._state.pending_playlist_removal:
                    self._state.pending_playlist_removal.append(episode_uri)
                await self._save_state()

    async def check_finished_episodes(self) -> None:
        """Remove finished episodes based on MA's playlog.

        MA records every fully played item in its playlog — via playback,
        the "mark as played" action, or provider progress syncs. Reading
        that playlog removes finished episodes even when the real-time
        playback hook does not fire and even for episodes finished while
        the plugin was not running (the gap since the persisted
        ``last_check_at`` is the offline window).

        Removal rules:
        - Tracked episodes (added by the plugin) are removed when the
          playlog lists them as fully played, regardless of when the finish
          happened — the plugin only ever adds unfinished episodes.
        - Manually added episodes seen at a previous check are removed when
          they were finished since that check (the finish happened while
          they were sitting in the playlist).
        - Manually added episodes seen for the first time with a finish
          since the previous check are pended for one interval: add and
          finish fell in the same interval and their order is unknowable.
          If still fully played at the next check they are removed; if a
          re-listen cleared the played flag they are kept.
        - Episodes whose finish predates their add are kept: manual re-adds
          of already finished episodes (to re-listen) are respected.
        - Episodes whose playlist removal previously failed are retried on
          every check until the removal succeeds; a re-listen (played flag
          cleared) drops them from the retry list and keeps them.
        """
        now = time.time()
        async with self._lock:
            prev_check = self._state.last_check_at
            tracked_uris = {episode.uri for episode in self._state.episodes}
            seen = dict(self._state.manual_seen)
            pending = set(self._state.pending_removal)
            retry_uris = list(self._state.pending_playlist_removal)
        # First run ever: no window to compare against, only establish
        # baselines (tracked episodes are still cleaned up via the
        # unfiltered fully-played query below).
        window_start = prev_check if prev_check is not None else now

        present = await self._managed_playlist_track_uris()
        if not tracked_uris and not present and not seen and not pending and not retry_uris:
            async with self._lock:
                self._state.last_check_at = now
                await self._save_state()
            return

        try:
            finished_since = await self._playlog_fully_played(played_after=window_start)
            fully_played = await self._playlog_fully_played()
        except Exception as err:
            # Do not advance last_check_at: the window must be retried.
            self.logger.warning("Failed to query playlog for finished episodes: %s", err)
            return

        # Retry playlist removals that previously failed. Episodes that are
        # no longer fully played were re-listened in the meantime: drop them
        # from the retry list and keep them in the playlist.
        if retry_uris:
            dropped: list[str] = []
            for uri in retry_uris:
                if uri not in fully_played:
                    dropped.append(uri)
                    continue
                self.logger.info("Retrying failed playlist removal: %s", uri)
                if await self._remove_from_library_playlists(uri):
                    dropped.append(uri)
            if dropped:
                async with self._lock:
                    self._state.pending_playlist_removal = [
                        uri for uri in self._state.pending_playlist_removal if uri not in dropped
                    ]
                    await self._save_state()

        remove_tracked: list[str] = []
        remove_manual: list[str] = []
        new_seen = dict(seen)
        new_pending = set(pending)

        for uri in tracked_uris:
            if uri in fully_played:
                remove_tracked.append(uri)

        for uri in present - tracked_uris:
            if uri in pending:
                if uri in fully_played:
                    # Still finished and not re-listened since pending.
                    remove_manual.append(uri)
                    new_pending.discard(uri)
                    new_seen.pop(uri, None)
                else:
                    # A re-listen cleared the played flag: keep the episode.
                    new_pending.discard(uri)
            elif uri in seen:
                # Seen at a previous check; a finish since then happened
                # while the episode was sitting in the playlist.
                if uri in finished_since:
                    remove_manual.append(uri)
                    new_seen.pop(uri, None)
            else:
                # First sighting. A finish since the previous check may have
                # happened before or after the add — pend one interval.
                new_seen[uri] = now
                if uri in finished_since:
                    new_pending.add(uri)

        # Drop bookkeeping for episodes that left the managed playlists.
        for uri in list(new_seen):
            if uri not in present and uri not in tracked_uris:
                new_seen.pop(uri)
        new_pending = {uri for uri in new_pending if uri in present}

        # Apply removals outside the state lock (network I/O). Each method
        # takes the lock itself where state is mutated.
        for uri in remove_tracked:
            self.logger.info("Playlog lists tracked episode as finished, removing: %s", uri)
            await self.mark_episode_finished(uri)
        for uri in remove_manual:
            self.logger.info("Playlog lists manually added episode as finished, removing: %s", uri)
            if not await self._remove_from_library_playlists(uri):
                async with self._lock:
                    if uri not in self._state.pending_playlist_removal:
                        self._state.pending_playlist_removal.append(uri)
                    await self._save_state()

        async with self._lock:
            self._state.manual_seen = new_seen
            self._state.pending_removal = sorted(new_pending)
            self._state.last_check_at = now
            await self._save_state()

    async def _playlog_fully_played(self, played_after: float | None = None) -> set[str]:
        """Return URIs of podcast episodes MA's playlog lists as fully played.

        With ``played_after`` only episodes finished after that epoch are
        returned. The playlog API does not expose finish timestamps, so
        window comparisons are expressed as membership in these queries.
        """
        entries = await self.mass.music.recently_played(
            limit=500,
            media_types=[MediaType.PODCAST_EPISODE],
            fully_played_only=True,
            played_after_timestamp=int(played_after) if played_after is not None else None,
        )
        return {entry.uri for entry in entries if entry.uri}

    async def _managed_playlist_track_uris(self) -> set[str]:
        """Return the track URIs currently present in all managed playlists.

        Never creates playlists: the main playlist is taken from the stored
        id or the settings selection, per-podcast overrides from their
        selections. Unresolvable playlists are skipped.
        """
        playlist_ids: set[str] = set()
        main_id = self._state.library_playlist_id
        if not main_id:
            choice = str(
                self.provider.get_config_value(CONF_MANAGED_PLAYLIST, DEFAULT_MANAGED_PLAYLIST)
            )
            if choice != MANAGED_PLAYLIST_CREATE_NEW:
                playlist = await self._resolve_selected_playlist(choice)
                if playlist is not None:
                    main_id = str(playlist.item_id)
        if main_id:
            playlist_ids.add(main_id)
        for podcast_uri in self._get_configured_podcast_uris():
            key = self._get_playlist_choice_for_podcast(podcast_uri)
            if key == PLAYLIST_DEFAULT:
                continue
            playlist = await self._resolve_selected_playlist(key)
            if playlist is not None:
                playlist_ids.add(str(playlist.item_id))

        uris: set[str] = set()
        for playlist_id in playlist_ids:
            try:
                tracks = await self.mass.music.playlists.tracks(playlist_id, "library", limit=0)
                uris.update(track.uri for track in tracks if track.uri)
            except Exception as err:
                self.logger.warning(
                    "Failed to read playlist %s for finish check: %s", playlist_id, err
                )
        return uris

    async def _resolve_cover_target(self, key: str) -> Playlist | None:
        """Resolve a cover target playlist without resolver side effects.

        Unlike the sync resolvers this never creates playlists, never runs the
        selection-change detection, and never clears the stored playlist id on
        a lookup failure — a transient error must not mutate sync state from
        the cover pass.
        """
        if key != PLAYLIST_DEFAULT:
            return await self._resolve_selected_playlist(key)
        playlist_id = self._state.library_playlist_id
        if playlist_id:
            try:
                playlist = await self.mass.music.playlists.get(playlist_id, "library")
            except Exception:
                return None
            return playlist if isinstance(playlist, Playlist) else None
        choice = str(
            self.provider.get_config_value(CONF_MANAGED_PLAYLIST, DEFAULT_MANAGED_PLAYLIST)
        )
        if choice == MANAGED_PLAYLIST_CREATE_NEW:
            return None
        return await self._resolve_selected_playlist(choice)

    def _cover_fingerprint(self, podcast_uris: list[str]) -> str:
        """Fingerprint of the lineup/artwork a playlist cover was generated from.

        Combines the podcast uris with their currently recorded cover paths,
        so both lineup changes and cover art changes change the fingerprint.
        """
        parts = []
        for uri in podcast_uris:
            state = self._state.podcasts.get(uri)
            cover_path = state.cover_path if state is not None else None
            parts.append(f"{uri}:{cover_path or ''}")
        return hashlib.sha256("\n".join(sorted(parts)).encode()).hexdigest()

    async def _update_playlist_cover(self, playlist: Playlist, podcast_uris: list[str]) -> None:
        """Regenerate the playlist's collage cover when lineup/artwork changed.

        The cover is a collage of the configured podcasts' artwork, uploaded
        as a custom image. It is regenerated whenever the fingerprint of the
        lineup/artwork changes; user- or provider-set artwork is never
        overridden. Everything is best-effort: cover generation must never
        break the sync, and older MA versions without the custom image API
        simply skip it. The caller holds the state lock.
        """
        try:
            # Imported lazily so older MA versions without these helpers
            # still load the plugin; the try/except below skips gracefully.
            from music_assistant.helpers.images import get_image_data
            from music_assistant_models.unique_list import UniqueList

            playlist_id = str(playlist.item_id)
            fingerprint = self._cover_fingerprint(podcast_uris)
            if self._state.cover_fingerprints.get(playlist_id) == fingerprint:
                return  # nothing changed — the common path

            # Partition current thumbs into ours vs other artwork. If any
            # thumb is not ours, user/provider artwork wins and we leave the
            # cover untouched (without recording the fingerprint, so we
            # regenerate if the user later removes their artwork).
            images: list[MediaItemImage] = list(playlist.metadata.images or [])
            thumbs = [img for img in images if img.type == ImageType.THUMB]
            ours = [
                img
                for img in thumbs
                if img.provider == "builtin"
                and img.path.startswith(f"{CUSTOM_IMAGES_DIR}/{COVER_IMAGE_PREFIX}")
            ]
            if len(ours) != len(thumbs):
                return

            # Fetch fresh artwork for every podcast in the lineup.
            image_bytes: list[bytes] = []
            for uri in podcast_uris:
                try:
                    podcast = await self.mass.music.get_item_by_uri(uri)
                    if not isinstance(podcast, Podcast):
                        continue
                    thumb = next(
                        (
                            img
                            for img in podcast.metadata.images or []
                            if img.type == ImageType.THUMB
                        ),
                        None,
                    )
                    if thumb is None:
                        continue
                    state = self._state.podcasts.get(uri)
                    if state is not None:
                        state.cover_path = thumb.path
                    image_bytes.append(await get_image_data(self.mass, thumb.path, thumb.provider))
                except Exception as err:
                    self.logger.warning("Failed to fetch cover art for %s: %s", uri, err)
            if not image_bytes:
                return  # retry on the next sync

            # Recompute the fingerprint from the refreshed cover paths.
            fingerprint = self._cover_fingerprint(podcast_uris)
            png = await asyncio.to_thread(create_collage, image_bytes)
            media_image = await self.mass.metadata.store_custom_image(
                base64.b64encode(png).decode(),
                name_prefix=f"{COVER_IMAGE_PREFIX}{playlist_id}",
            )

            # Best-effort delete of the replaced collages so custom_images/
            # does not orphan files.
            for old in ours:
                try:
                    await self.mass.metadata.delete_custom_image(old)
                except Exception as err:
                    self.logger.debug("Failed to delete old cover image: %s", err)

            # Replace the thumb images with the new collage, keeping all
            # non-thumb images. overwrite=True is required: the default merge
            # semantics would accumulate the old (deleted) collage thumbs.
            # The update object is built from the fresh playlist, so name and
            # all other metadata are preserved.
            kept = [img for img in images if img.type != ImageType.THUMB]
            new_metadata = replace(playlist.metadata, images=UniqueList([*kept, media_image]))
            updated = replace(playlist, metadata=new_metadata)
            await self.mass.music.playlists.update_playlist(playlist_id, updated, overwrite=True)

            self._state.cover_fingerprints[playlist_id] = fingerprint
            self.logger.info("Updated collage cover for playlist '%s'", playlist.name)
        except Exception as err:
            self.logger.warning("Failed to update cover for playlist '%s': %s", playlist.name, err)

    def _get_playlist_choice_for_podcast(self, podcast_uri: str) -> str:
        """Return the target playlist key for a podcast.

        Returns PLAYLIST_DEFAULT when the podcast routes to the main managed
        playlist, or a library playlist ID when a per-podcast override is set.
        """
        choice = self.provider.get_config_value(
            f"{CONF_PLAYLIST_PREFIX}{podcast_uri}", PLAYLIST_DEFAULT
        )
        return str(choice) if choice else PLAYLIST_DEFAULT

    def _get_add_position_for_podcast(self, podcast_uri: str) -> str:
        """Return the effective add position for a podcast.

        A per-podcast override of ADD_POSITION_DEFAULT (or an unset value)
        falls back to the main default_add_position setting; any other value
        is an explicit per-podcast position.
        """
        choice = self.provider.get_config_value(
            f"{CONF_ADD_POSITION_PREFIX}{podcast_uri}", ADD_POSITION_DEFAULT
        )
        choice = str(choice) if choice else ADD_POSITION_DEFAULT
        if choice == ADD_POSITION_DEFAULT:
            return str(
                self.provider.get_config_value(CONF_DEFAULT_ADD_POSITION, DEFAULT_ADD_POSITION)
            )
        return choice

    async def _resolve_selected_playlist(self, playlist_id: str) -> Playlist | None:
        """Resolve a library playlist ID, verifying it is still compatible."""
        try:
            playlist = await self.mass.music.playlists.get(playlist_id, "library")
        except Exception:
            playlist = None
        if playlist is not None and is_compatible_playlist(playlist):
            return playlist
        return None

    async def _resolve_sync_target(self, key: str) -> Playlist | None:
        """Resolve a sync target key to a playlist.

        The main playlist is created when needed. A failed per-podcast
        selection falls back to the main playlist so episodes are not lost.
        """
        if key == PLAYLIST_DEFAULT:
            return await self._resolve_main_playlist(create=True)
        playlist = await self._resolve_selected_playlist(key)
        if playlist is not None:
            return playlist
        self.logger.warning(
            "Playlist (id: %s) is unavailable or incompatible; falling back to the main playlist",
            key,
        )
        return await self._resolve_main_playlist(create=True)

    async def _resolve_removal_target(self, key: str) -> Playlist | None:
        """Resolve a removal target key to an existing playlist (never creates)."""
        if key == PLAYLIST_DEFAULT:
            return await self._resolve_main_playlist(create=False)
        return await self._resolve_selected_playlist(key)

    async def _remove_from_library_playlists(
        self, episode_uri: str, podcast_uri: str | None = None
    ) -> bool:
        """Remove an episode from every managed playlist that contains it.

        Returns True when every removal succeeded (or the episode was not
        present in any managed playlist), False when at least one removal
        failed — callers record the uri for retry in that case.
        """
        keys = {PLAYLIST_DEFAULT}
        for uri in self._get_configured_podcast_uris():
            keys.add(self._get_playlist_choice_for_podcast(uri))
        if podcast_uri:
            keys.add(self._get_playlist_choice_for_podcast(podcast_uri))

        all_removed = True
        for key in keys:
            try:
                playlist = await self._resolve_removal_target(key)
                if playlist is None:
                    continue

                # MA playlist positions are 1-based and guarded: remove_playlist_tracks
                # refuses the removal when the item at a position no longer matches the
                # given uri ("playlist changed since it was listed"). Use each track's own
                # position from the listing (falling back to 1-based enumeration) over the
                # unfiltered track list, so positions can never shift. force_refresh aligns
                # our listing with the fresh listing the guard checks against.
                current_tracks = await self.mass.music.playlists.tracks(
                    str(playlist.item_id), "library", force_refresh=True, limit=0
                )
                positions = tuple(
                    getattr(track, "position", None) or idx
                    for idx, track in enumerate(current_tracks, start=1)
                    if getattr(track, "uri", None) == episode_uri
                )
                if positions:
                    self.logger.info(
                        "Removing finished episode from playlist '%s': %s",
                        playlist.name,
                        episode_uri,
                    )
                    await self.mass.music.playlists.remove_playlist_tracks(
                        str(playlist.item_id),
                        positions,
                        [episode_uri] * len(positions),
                    )
            except Exception as err:
                self.logger.warning("Failed to remove episode from playlist: %s", err)
                all_removed = False
        return all_removed

    async def _sync_library_playlists(self) -> None:
        """Sync tracked episodes to their target playlists.

        Episodes are grouped by target playlist and podcast, preserving
        their order in the tracked state. This sync is add-only: episodes
        are never removed during sync — removal happens through the playlog
        finish check (check_finished_episodes) and the real-time playback
        callback (mark_episode_finished).

        The per-podcast add position is honored: "bottom" appends episodes
        in bulk, "top" adds them and then moves them as a block to the top
        of the playlist, so newest additions end up above older content.
        """
        try:
            # Group tracked episode URIs by target playlist key and podcast
            groups: dict[str, dict[str, list[str]]] = {}
            for episode in self._state.episodes:
                key = self._get_playlist_choice_for_podcast(episode.podcast_uri)
                groups.setdefault(key, {}).setdefault(episode.podcast_uri, []).append(episode.uri)

            for key, podcast_groups in groups.items():
                playlist = await self._resolve_sync_target(key)
                if playlist is None:
                    continue
                if key == PLAYLIST_DEFAULT:
                    self._state.library_playlist_id = str(playlist.item_id)
                await self._sync_playlist_groups(
                    str(playlist.item_id), playlist.name, podcast_groups
                )

            # Update collage covers for all managed playlists, based on the
            # full configured lineup (not just podcasts with tracked episodes).
            # Never creates a playlist just for a cover, and uses a
            # side-effect-free resolver so a transient lookup failure cannot
            # drop the stored playlist id or choice state.
            routing: dict[str, list[str]] = {}
            for uri in self._get_configured_podcast_uris():
                key = self._get_playlist_choice_for_podcast(uri)
                routing.setdefault(key, []).append(uri)
            for key, uris in routing.items():
                playlist = await self._resolve_cover_target(key)
                if playlist is not None:
                    await self._update_playlist_cover(playlist, uris)

            await self._save_state()

        except Exception as err:
            self.logger.warning("Failed to sync library playlists: %s", err)

    async def _sync_playlist_groups(
        self, playlist_id: str, playlist_name: str, podcast_groups: dict[str, list[str]]
    ) -> None:
        """Add the missing episodes of each podcast group to one playlist.

        Top-positioned podcasts are moved as a block to the top, stacking in
        group order below previously placed top blocks; bottom-positioned
        podcasts are appended in bulk.
        """
        top_cursor = 1
        for podcast_uri, uris in podcast_groups.items():
            current_tracks = await self.mass.music.playlists.tracks(playlist_id, "library", limit=0)
            current_uris = {track.uri for track in current_tracks if track.uri}

            # Add episodes that aren't already present. Never remove
            # anything — removal is handled by the playback callback.
            uris_to_add = [uri for uri in uris if uri not in current_uris]
            if not uris_to_add:
                continue

            add_position = self._get_add_position_for_podcast(podcast_uri)
            if add_position != ADD_POSITION_TOP:
                self.logger.info(
                    "Adding %d new episodes to playlist '%s'",
                    len(uris_to_add),
                    playlist_name,
                )
                await self.mass.music.playlists.add_playlist_tracks(playlist_id, uris_to_add)
                continue

            # Top: add synchronously one by one (each appends at the end),
            # then move the whole block to the top in one operation.
            self.logger.info(
                "Adding %d new episodes to top of playlist '%s'",
                len(uris_to_add),
                playlist_name,
            )
            for uri in uris_to_add:
                await self.mass.music.playlists.add_playlist_track(playlist_id, uri)
            await self._move_block_to(playlist_id, uris_to_add, top_cursor)
            top_cursor += len(uris_to_add)

    async def _move_block_to(self, playlist_id: str, uris: list[str], to_position: int) -> None:
        """Move the given episodes as one block to a playlist position.

        The block keeps its internal order. When the move is not possible
        (e.g. an MA version without block moves, or a concurrent edit
        invalidated the positions), the episodes simply remain appended.
        """
        try:
            current_tracks = await self.mass.music.playlists.tracks(playlist_id, "library", limit=0)
            # Map each uri to its last 1-based position (newly added episodes
            # are appended at the end), then sort the pairs by position so the
            # position/uri guard lists stay aligned.
            pairs = sorted(
                (pos, uri)
                for uri in uris
                for pos in [
                    next(
                        (
                            i + 1
                            for i in range(len(current_tracks) - 1, -1, -1)
                            if getattr(current_tracks[i], "uri", None) == uri
                        ),
                        None,
                    )
                ]
                if pos is not None
            )
            if not pairs:
                return
            positions = [pos for pos, _ in pairs]
            guard_uris = [uri for _, uri in pairs]
            await self.mass.music.playlists.move_playlist_tracks(
                playlist_id, positions, to_position=to_position, uris=guard_uris
            )
        except Exception as err:
            self.logger.warning(
                "Could not move episodes to position %d of playlist (they remain appended): %s",
                to_position,
                err,
            )

    async def _resolve_main_playlist(self, create: bool) -> Playlist | None:
        """Resolve the main managed playlist.

        Resolution order:
        1. If the user changed the managed-playlist selection in settings,
           drop the stored playlist ID so the new choice takes effect.
        2. The stored playlist ID (the playlist's identity — a rename does
           not affect this).
        3. The playlist selected in settings, when it still exists and is
           compatible.
        4. When create is True, a newly created playlist under a name that
           does not collide with any existing playlist. When create is
           False (removal path), None is returned instead.

        While the setting is on "Create New", resolving a main playlist
        (stored or newly created) also persists that playlist's ID as the
        config value, so the settings dropdown shows the playlist actually
        being managed instead of staying on "Create New".
        """
        choice = str(
            self.provider.get_config_value(CONF_MANAGED_PLAYLIST, DEFAULT_MANAGED_PLAYLIST)
        )
        # Detect a changed selection so a new choice takes effect. A missing
        # stored choice means the state predates this setting: keep the
        # stored playlist and just record the current choice.
        if self._state.playlist_choice is not None and self._state.playlist_choice != choice:
            self.logger.info(
                "Managed playlist selection changed (%s -> %s), dropping stored playlist",
                self._state.playlist_choice,
                choice,
            )
            self._state.library_playlist_id = None
        self._state.playlist_choice = choice

        # The stored playlist ID is the playlist's identity: a rename must
        # not cause the playlist to be abandoned.
        if self._state.library_playlist_id:
            try:
                playlist = await self.mass.music.playlists.get(
                    self._state.library_playlist_id, "library"
                )
                if playlist:
                    self._reflect_main_playlist_choice(playlist, choice)
                    return playlist
            except Exception:
                # Playlist was deleted, clear the stored ID
                self._state.library_playlist_id = None

        # The playlist the user explicitly selected in settings, when it
        # still exists and is compatible.
        if choice != MANAGED_PLAYLIST_CREATE_NEW:
            selected_playlist = await self._resolve_selected_playlist(choice)
            if selected_playlist is not None:
                self.logger.info(
                    "Managing selected playlist '%s' (id: %s)",
                    selected_playlist.name,
                    selected_playlist.item_id,
                )
                return selected_playlist
            self.logger.warning(
                "Selected playlist (id: %s) is no longer available or compatible",
                choice,
            )

        if not create:
            return None

        # Create a new library playlist, under a name that does not collide
        # with any existing playlist. When the default name is taken, a
        # numeric suffix is added instead of creating a same-named duplicate.
        name = await self._available_playlist_name()
        try:
            self.logger.info("Creating library playlist: %s", name)
            playlist = await self.mass.music.playlists.create_playlist(
                name,
                media_types=[MediaType.PODCAST_EPISODE],
                provider_instance_or_domain=LIBRARY_PLAYLIST_PROVIDER,
            )
            self._reflect_main_playlist_choice(playlist, choice)
            return playlist
        except Exception as err:
            self.logger.warning("Failed to create library playlist: %s", err)
            return None

    def _reflect_main_playlist_choice(self, playlist: Playlist, choice: str) -> None:
        """Point the managed-playlist setting at the playlist actually managed.

        When the setting is still on "Create New" while a main playlist
        exists (created earlier or just now), persist the playlist's ID as
        the config value so the settings dropdown shows the playlist being
        managed. An explicit user selection is never overridden, and
        selecting "Create New" again still creates a fresh playlist (the
        changed selection drops the stored playlist ID above).
        """
        if choice != MANAGED_PLAYLIST_CREATE_NEW:
            return
        playlist_id = str(playlist.item_id)
        if self._state.playlist_choice == playlist_id:
            return
        self.logger.info(
            "Updating managed playlist setting to '%s' (id: %s)", playlist.name, playlist_id
        )
        self._state.playlist_choice = playlist_id
        try:
            self.mass.config.set_raw_provider_config_value(
                self.provider.instance_id, CONF_MANAGED_PLAYLIST, playlist_id
            )
        except Exception as err:
            self.logger.warning("Failed to update managed playlist setting: %s", err)

    async def _available_playlist_name(self) -> str:
        """Return a name for a new playlist that no existing playlist uses.

        When LIBRARY_PLAYLIST_NAME is already taken, a numeric suffix is
        added: "Podcast Playlist (1)", "Podcast Playlist (2)", ...
        """
        try:
            playlists = await self.mass.music.playlists.library_items(limit=500)
        except Exception as err:
            self.logger.debug("Error listing playlists for name check: %s", err)
            return LIBRARY_PLAYLIST_NAME
        taken = {playlist.name for playlist in playlists if isinstance(playlist, Playlist)}
        if LIBRARY_PLAYLIST_NAME not in taken:
            return LIBRARY_PLAYLIST_NAME
        counter = 1
        while f"{LIBRARY_PLAYLIST_NAME} ({counter})" in taken:
            counter += 1
        name = f"{LIBRARY_PLAYLIST_NAME} ({counter})"
        self.logger.info(
            "Playlist name '%s' is already taken, using '%s' instead",
            LIBRARY_PLAYLIST_NAME,
            name,
        )
        return name
