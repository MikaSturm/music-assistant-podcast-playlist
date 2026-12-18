"""Playlist manager for the Podcast Playlist provider.

Handles fetching episodes from selected podcasts, maintaining the playlist
of unfinished episodes, and detecting finished episodes.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from music_assistant_models.enums import MediaType
from music_assistant_models.errors import MediaNotFoundError
from music_assistant_models.media_items import (
    BrowseFolder,
    ItemMapping,
    MediaItemMetadata,
    Playlist,
    Podcast,
    PodcastEpisode,
    ProviderMapping,
)

from .const import (
    ADD_POSITION_BOTTOM,
    CACHE_KEY_TRACKED_EPISODES,
    CONF_ADD_POSITION,
    CONF_PODCASTS,
    CONF_RSS_FEEDS,
    CONF_SYNC_LIBRARY_PLAYLIST,
    DEFAULT_ADD_POSITION,
    DEFAULT_SYNC_LIBRARY_PLAYLIST,
    DOMAIN,
    LIBRARY_PLAYLIST_NAME,
    LIBRARY_PLAYLIST_PROVIDER,
    MAX_EPISODES_PER_PODCAST,
    PLAYLIST_ID,
    PLAYLIST_NAME,
)
from .models import PlaylistState, PodcastState, TrackedEpisode

if TYPE_CHECKING:
    from collections.abc import Sequence

    from music_assistant_models.media_items import MediaItemType

    from . import PodcastPlaylistProvider


class PlaylistManager:
    """Manages the podcast playlist state and episode tracking."""

    def __init__(self, provider: PodcastPlaylistProvider) -> None:
        """Initialize the playlist manager."""
        self.provider = provider
        self.mass = provider.mass
        self.logger = provider.logger
        self._state: PlaylistState = PlaylistState()
        self._lock = asyncio.Lock()

    async def initialize(self) -> None:
        """Load persisted state from cache."""
        async with self._lock:
            cached = await self.mass.cache.get(CACHE_KEY_TRACKED_EPISODES, category=DOMAIN)
            if cached:
                try:
                    self._state = PlaylistState.from_dict(cached)
                    self.logger.debug(
                        "Restored playlist state with %d episodes", len(self._state.episodes)
                    )
                except Exception as err:
                    self.logger.warning("Failed to restore playlist state: %s", err)
                    self._state = PlaylistState()

    async def _save_state(self) -> None:
        """Persist state to cache."""
        await self.mass.cache.set(
            CACHE_KEY_TRACKED_EPISODES,
            self._state.to_dict(),
            category=DOMAIN,
        )

    async def refresh(self) -> None:
        """Refresh episodes from all selected podcasts."""
        async with self._lock:
            self.logger.debug("Starting podcast episode refresh")

            podcast_uris = self._get_configured_podcast_uris()
            if not podcast_uris:
                self.logger.debug("No podcasts configured, skipping refresh")
                return

            add_position = self.provider.get_config_value(
                CONF_ADD_POSITION, DEFAULT_ADD_POSITION
            )

            for podcast_uri in podcast_uris:
                try:
                    await self._refresh_podcast(podcast_uri, add_position)
                except Exception as err:
                    self.logger.warning(
                        "Failed to refresh podcast %s: %s", podcast_uri, err
                    )

            # Remove episodes that are marked as fully played
            await self._remove_finished_episodes()

            await self._save_state()

            # Sync to library playlist if enabled
            if self.provider.get_config_value(
                CONF_SYNC_LIBRARY_PLAYLIST, DEFAULT_SYNC_LIBRARY_PLAYLIST
            ):
                await self._sync_library_playlist()

            self.logger.debug(
                "Refresh complete, playlist has %d episodes", len(self._state.episodes)
            )

    def _get_configured_podcast_uris(self) -> list[str]:
        """Return the list of configured podcast URIs."""
        uris: list[str] = []

        # Library podcasts (multi-value config)
        library_podcasts = self.provider.get_config_value(CONF_PODCASTS, [])
        if isinstance(library_podcasts, list):
            uris.extend(str(uri) for uri in library_podcasts if uri)
        elif isinstance(library_podcasts, str) and library_podcasts:
            uris.append(library_podcasts)

        # RSS feed URLs (multi-value config)
        rss_feeds = self.provider.get_config_value(CONF_RSS_FEEDS, [])
        if isinstance(rss_feeds, list):
            uris.extend(str(url) for url in rss_feeds if url)
        elif isinstance(rss_feeds, str) and rss_feeds:
            # Support one-per-line format
            uris.extend(line.strip() for line in rss_feeds.splitlines() if line.strip())

        return uris

    async def _refresh_podcast(self, podcast_uri: str, add_position: str) -> None:
        """Refresh episodes for a single podcast."""
        self.logger.debug("Refreshing podcast: %s", podcast_uri)

        # Get or create podcast state
        if podcast_uri not in self._state.podcasts:
            self._state.podcasts[podcast_uri] = PodcastState(uri=podcast_uri, name="")
        podcast_state = self._state.podcasts[podcast_uri]

        # Fetch the podcast and its episodes
        try:
            podcast = await self.mass.music.get_item_by_uri(podcast_uri)
            if not isinstance(podcast, Podcast):
                self.logger.warning("URI %s is not a podcast", podcast_uri)
                return
            podcast_state.name = podcast.name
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
            self.logger.warning(
                "Failed to fetch episodes for podcast %s: %s", podcast.name, err
            )
            return

        podcast_state.last_refresh = datetime.now(UTC)

        # Find new episodes (not in known_episode_uris and not fully played)
        known_uris = set(podcast_state.known_episode_uris)
        new_episodes: list[PodcastEpisode] = []

        for episode in episodes:
            if episode.uri in known_uris:
                continue
            if episode.fully_played:
                # Mark as known but don't add to playlist
                known_uris.add(episode.uri)
                continue
            new_episodes.append(episode)
            known_uris.add(episode.uri)

        podcast_state.known_episode_uris = list(known_uris)

        if not new_episodes:
            return

        self.logger.info(
            "Found %d new episodes for podcast %s", len(new_episodes), podcast.name
        )

        # Add new episodes to the playlist
        for episode in new_episodes:
            tracked = TrackedEpisode(
                uri=episode.uri,
                podcast_uri=podcast_uri,
                podcast_name=podcast.name,
                episode_name=episode.name,
                date_added=datetime.now(UTC),
                duration=episode.duration,
                fully_played=False,
            )
            if add_position == ADD_POSITION_BOTTOM:
                self._state.episodes.append(tracked)
            else:
                self._state.episodes.insert(0, tracked)

    async def _remove_finished_episodes(self) -> None:
        """Remove episodes that are marked as fully played."""
        before_count = len(self._state.episodes)
        self._state.episodes = [
            ep for ep in self._state.episodes if not ep.fully_played
        ]
        removed = before_count - len(self._state.episodes)
        if removed > 0:
            self.logger.info("Removed %d finished episodes from playlist", removed)

    async def mark_episode_finished(self, episode_uri: str) -> None:
        """Mark an episode as finished and remove it from playlists.

        Removes the episode from the virtual playlist (if tracked) and from
        the library playlist (if sync is enabled). This applies to any episode,
        whether it was added by the plugin or manually by the user.
        """
        async with self._lock:
            # Mark as finished in our state if tracked
            for episode in self._state.episodes:
                if episode.uri == episode_uri:
                    episode.fully_played = True
                    self.logger.debug("Marked episode as finished: %s", episode_uri)
                    break

            await self._remove_finished_episodes()
            await self._save_state()

        # Remove from library playlist if sync is enabled.
        # Done outside the state lock since it involves network I/O.
        # This applies to ALL episodes, including manually added ones.
        if self.provider.get_config_value(
            CONF_SYNC_LIBRARY_PLAYLIST, DEFAULT_SYNC_LIBRARY_PLAYLIST
        ):
            await self._remove_from_library_playlist(episode_uri)

    async def _remove_from_library_playlist(self, episode_uri: str) -> None:
        """Remove a specific episode from the library playlist."""
        try:
            playlist = await self._get_or_create_library_playlist()
            if playlist is None:
                return

            current_tracks = await self.mass.music.playlists.tracks(
                str(playlist.item_id), "library", limit=0
            )
            current_uri_list = [track.uri for track in current_tracks if track.uri]

            positions = tuple(
                idx for idx, uri in enumerate(current_uri_list) if uri == episode_uri
            )
            if positions:
                self.logger.info(
                    "Removing finished episode from library playlist: %s", episode_uri
                )
                await self.mass.music.playlists.remove_playlist_tracks(
                    str(playlist.item_id),
                    positions,
                    [episode_uri] * len(positions),
                )
        except Exception as err:
            self.logger.warning(
                "Failed to remove episode from library playlist: %s", err
            )

    async def _sync_library_playlist(self) -> None:
        """Sync the virtual playlist to a real library playlist.

        Adds new unfinished episodes from monitored podcasts and removes
        episodes that are finished (played to completion), whether they were
        added by the plugin or manually by the user. Unfinished episodes are
        always preserved.
        """
        try:
            playlist = await self._get_or_create_library_playlist()
            if playlist is None:
                return

            self._state.library_playlist_id = str(playlist.item_id)

            # Get current tracks in the library playlist
            current_tracks = await self.mass.music.playlists.tracks(
                str(playlist.item_id), "library", limit=0
            )
            current_uri_list = [track.uri for track in current_tracks if track.uri]
            current_uris = set(current_uri_list)

            # Check each episode in the library playlist for finished status.
            # This catches episodes finished while the plugin was offline,
            # including manually added ones.
            finished_uris: set[str] = set()
            for uri in current_uri_list:
                try:
                    item = await self.mass.music.get_item_by_uri(uri)
                    if isinstance(item, PodcastEpisode) and item.fully_played:
                        finished_uris.add(uri)
                except Exception:
                    # If we can't fetch the episode, leave it alone
                    continue

            # Remove finished episodes
            positions_to_remove = tuple(
                idx for idx, uri in enumerate(current_uri_list) if uri in finished_uris
            )
            if positions_to_remove:
                self.logger.info(
                    "Removing %d finished episodes from library playlist",
                    len(positions_to_remove),
                )
                await self.mass.music.playlists.remove_playlist_tracks(
                    str(playlist.item_id),
                    positions_to_remove,
                    [current_uri_list[idx] for idx in positions_to_remove],
                )

            # Add new episodes from virtual playlist that aren't already present
            uris_to_add = [
                ep.uri for ep in self._state.episodes if ep.uri not in current_uris
            ]
            if uris_to_add:
                self.logger.info(
                    "Adding %d new episodes to library playlist", len(uris_to_add)
                )
                await self.mass.music.playlists.add_playlist_tracks(
                    str(playlist.item_id), uris_to_add
                )

            await self._save_state()

        except Exception as err:
            self.logger.warning("Failed to sync library playlist: %s", err)

    async def _get_or_create_library_playlist(self) -> Playlist | None:
        """Find or create the library playlist for syncing."""
        # Try to find by stored ID first
        if self._state.library_playlist_id:
            try:
                playlist = await self.mass.music.playlists.get(
                    self._state.library_playlist_id, "library"
                )
                if playlist and playlist.name == LIBRARY_PLAYLIST_NAME:
                    return playlist
            except Exception:
                # Playlist was deleted, clear the stored ID
                self._state.library_playlist_id = None

        # Search for existing playlist by name
        try:
            playlists = await self.mass.music.playlists.library_items(
                search=LIBRARY_PLAYLIST_NAME, limit=10
            )
            for playlist in playlists:
                if isinstance(playlist, Playlist) and playlist.name == LIBRARY_PLAYLIST_NAME:
                    self.logger.info(
                        "Found existing library playlist: %s", playlist.item_id
                    )
                    return playlist
        except Exception as err:
            self.logger.debug("Error searching for library playlist: %s", err)

        # Create a new library playlist
        try:
            self.logger.info("Creating library playlist: %s", LIBRARY_PLAYLIST_NAME)
            playlist = await self.mass.music.playlists.create_playlist(
                LIBRARY_PLAYLIST_NAME,
                media_types=[MediaType.PODCAST_EPISODE],
                provider_instance_or_domain=LIBRARY_PLAYLIST_PROVIDER,
            )
            return playlist
        except Exception as err:
            self.logger.warning("Failed to create library playlist: %s", err)
            return None

    async def browse(
        self, path: str
    ) -> Sequence[MediaItemType | ItemMapping | BrowseFolder]:
        """Browse the provider's contents."""
        # Root path: return the playlist
        if not path or path == f"{self.provider.instance_id}://" or path == "root":
            return [await self.get_playlist(PLAYLIST_ID)]
        return []

    async def get_playlist(self, prov_playlist_id: str) -> Playlist:
        """Return the playlist details."""
        if prov_playlist_id != PLAYLIST_ID:
            raise MediaNotFoundError(f"Unknown playlist: {prov_playlist_id}")

        async with self._lock:
            episode_count = len(self._state.episodes)

        return Playlist(
            item_id=PLAYLIST_ID,
            provider=self.provider.instance_id,
            name=PLAYLIST_NAME,
            owner=self.provider.name,
            is_editable=False,
            supported_mediatypes={MediaType.PODCAST_EPISODE},
            provider_mappings={
                ProviderMapping(
                    item_id=PLAYLIST_ID,
                    provider_domain=DOMAIN,
                    provider_instance=self.provider.instance_id,
                )
            },
            metadata=MediaItemMetadata(
                description=f"New unfinished episodes from your selected podcasts ({episode_count} episodes)"
            ),
        )

    async def get_playlist_tracks(
        self, prov_playlist_id: str, page: int = 0
    ) -> list[PodcastEpisode]:
        """Return the episodes in the playlist."""
        if prov_playlist_id != PLAYLIST_ID:
            raise MediaNotFoundError(f"Unknown playlist: {prov_playlist_id}")

        async with self._lock:
            tracked_episodes = list(self._state.episodes)

        result: list[PodcastEpisode] = []
        for tracked in tracked_episodes:
            try:
                item = await self.mass.music.get_item_by_uri(tracked.uri)
                if isinstance(item, PodcastEpisode):
                    result.append(item)
            except Exception as err:
                self.logger.warning(
                    "Failed to resolve episode %s: %s", tracked.uri, err
                )

        return result
