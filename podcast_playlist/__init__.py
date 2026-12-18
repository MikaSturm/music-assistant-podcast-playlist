"""Podcast Playlist provider for Music Assistant.

Maintains a playlist of new, unfinished episodes from selected podcasts.
New episodes are automatically added and finished episodes are removed.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, override

from music_assistant_models.background_task import TaskSchedule
from music_assistant_models.config_entries import ConfigEntry, ConfigValueOption
from music_assistant_models.enums import ConfigEntryType, MediaType
from music_assistant_models.media_items import (
    BrowseFolder,
    ItemMapping,
    Playlist,
    PodcastEpisode,
)

from music_assistant.models.plugin import PluginProvider

from .const import (
    ADD_POSITION_BOTTOM,
    ADD_POSITION_TOP,
    CONF_ADD_POSITION_PREFIX,
    CONF_PODCASTS,
    CONF_REFRESH_INTERVAL,
    CONF_RSS_FEEDS,
    CONF_SYNC_LIBRARY_PLAYLIST,
    DEFAULT_ADD_POSITION,
    DEFAULT_REFRESH_INTERVAL,
    DEFAULT_SYNC_LIBRARY_PLAYLIST,
    REFRESH_INTERVAL_MAX,
    REFRESH_INTERVAL_MIN,
    SUPPORTED_FEATURES,
)
from .playlist_manager import PlaylistManager

if TYPE_CHECKING:
    from music_assistant_models.config_entries import ProviderConfig
    from music_assistant_models.media_items import MediaItemType
    from music_assistant_models.playback_progress_report import (
        MediaItemPlaybackProgressReport,
    )
    from music_assistant_models.provider import ProviderManifest

    from music_assistant.mass import MusicAssistant
    from music_assistant.models import ProviderInstanceType


async def setup(
    mass: MusicAssistant, manifest: ProviderManifest, config: ProviderConfig
) -> ProviderInstanceType:
    """Initialize the provider for one settings entry."""
    return PodcastPlaylistProvider(mass, manifest, config, SUPPORTED_FEATURES)


class PodcastPlaylistProvider(PluginProvider):
    """Maintain a playlist of new, unfinished podcast episodes."""

    playlist_manager: PlaylistManager

    @override
    async def get_config_entries(self) -> tuple[ConfigEntry, ...]:
        """Return the config entries for this provider instance.

        Dynamically builds entries based on the current configuration:
        - Podcast picker with all library podcasts as options
        - Per-podcast add position setting for each selected podcast
        """
        entries: list[ConfigEntry] = []

        # Fetch available podcasts from the library for the picker
        podcast_options = await self._get_podcast_options()

        # Podcast picker (multi-select from library)
        entries.append(
            ConfigEntry(
                key=CONF_PODCASTS,
                type=ConfigEntryType.STRING,
                options=podcast_options,
                default_value=[],
                multi_value=True,
                required=False,
                category="podcast_selection",
            ),
        )

        # RSS feeds (kept as text input for now)
        entries.append(
            ConfigEntry(
                key=CONF_RSS_FEEDS,
                type=ConfigEntryType.STRING,
                default_value=[],
                multi_value=True,
                required=False,
                category="podcast_selection",
            ),
        )

        # Global settings
        entries.append(
            ConfigEntry(
                key=CONF_REFRESH_INTERVAL,
                type=ConfigEntryType.INTEGER,
                range=(REFRESH_INTERVAL_MIN, REFRESH_INTERVAL_MAX),
                default_value=DEFAULT_REFRESH_INTERVAL,
                category="playlist_options",
            ),
        )
        entries.append(
            ConfigEntry(
                key=CONF_SYNC_LIBRARY_PLAYLIST,
                type=ConfigEntryType.BOOLEAN,
                default_value=DEFAULT_SYNC_LIBRARY_PLAYLIST,
                category="playlist_options",
            ),
        )

        # Per-podcast add position entries for each selected podcast
        selected_podcasts = self.get_config_value(CONF_PODCASTS, [])
        if isinstance(selected_podcasts, list):
            # Build a lookup from URI to podcast name
            name_map = {
                str(opt.value): opt.title or str(opt.value)
                for opt in podcast_options
            }
            for podcast_uri in selected_podcasts:
                if not podcast_uri:
                    continue
                uri_str = str(podcast_uri)
                podcast_name = name_map.get(uri_str, uri_str)
                entries.append(
                    ConfigEntry(
                        key=f"{CONF_ADD_POSITION_PREFIX}{uri_str}",
                        type=ConfigEntryType.STRING,
                        options=[
                            ConfigValueOption(
                                ADD_POSITION_TOP, title="Top (newest first)"
                            ),
                            ConfigValueOption(
                                ADD_POSITION_BOTTOM, title="Bottom (oldest first)"
                            ),
                        ],
                        default_value=DEFAULT_ADD_POSITION,
                        category="podcast_options",
                        label=f"Add position: {podcast_name}",
                    ),
                )

        return tuple(entries)

    async def _get_podcast_options(self) -> list[ConfigValueOption]:
        """Fetch all podcasts from the library for the picker options."""
        try:
            podcasts = await self.mass.music.podcasts.library_items(limit=500)
            options: list[ConfigValueOption] = []
            for podcast in podcasts:
                uri = getattr(podcast, "uri", None)
                name = getattr(podcast, "name", None)
                if uri and name:
                    options.append(
                        ConfigValueOption(value=str(uri), title=str(name))
                    )
            return options
        except Exception as err:
            self.logger.warning("Failed to fetch podcast options: %s", err)
            return []

    async def handle_async_init(self) -> None:
        """Initialize the playlist manager."""
        self.playlist_manager = PlaylistManager(self)
        await self.playlist_manager.initialize()

    async def loaded_in_mass(self) -> None:
        """Register the scheduled refresh task and trigger an initial refresh."""
        refresh_interval = int(
            self.get_config_value(CONF_REFRESH_INTERVAL, DEFAULT_REFRESH_INTERVAL)
        )
        task_id = f"refresh_{self.instance_id}"
        self.logger.debug(
            "Registering podcast refresh task %s (every %d hours)", task_id, refresh_interval
        )
        self.mass.tasks.register_scheduled_task(
            task_id=task_id,
            name="Refresh podcast episodes",
            handler=self.playlist_manager.refresh,
            schedule=TaskSchedule.hourly(every=refresh_interval),
            initial_delay=10,
        )
        # The scheduled task's initial_delay is ignored when persisted state
        # from a previous run exists (e.g. after a config reload). Trigger an
        # immediate refresh so new configs take effect right away.
        self.mass.call_later(
            5,
            self.playlist_manager.refresh,
            task_id=f"initial_refresh_{self.instance_id}",
        )

    @override
    async def unload(self, is_removed: bool = False) -> None:
        """Unregister the refresh task and cancel pending initial refresh."""
        self.logger.debug("Unregistering podcast refresh task (removed=%s)", is_removed)
        self.mass.tasks.unregister_scheduled_task(
            f"refresh_{self.instance_id}",
            clear_persisted_state=is_removed,
        )
        self.mass.cancel_timer(f"initial_refresh_{self.instance_id}")

    @override
    async def on_media_item_played(self, report: MediaItemPlaybackProgressReport) -> None:
        """Handle playback progress reports to detect finished episodes."""
        if report.media_type != MediaType.PODCAST_EPISODE:
            return
        if report.fully_played:
            await self.playlist_manager.mark_episode_finished(report.uri)

    @override
    async def browse(self, path: str) -> Sequence[MediaItemType | ItemMapping | BrowseFolder]:
        """Browse this provider's contents."""
        return await self.playlist_manager.browse(path)

    @override
    async def get_playlist(self, prov_playlist_id: str) -> Playlist:
        """Return details of the podcast playlist."""
        return await self.playlist_manager.get_playlist(prov_playlist_id)

    @override
    async def get_playlist_tracks(
        self, prov_playlist_id: str, page: int = 0
    ) -> Sequence[PodcastEpisode]:
        """Return the episodes in the podcast playlist."""
        return await self.playlist_manager.get_playlist_tracks(prov_playlist_id, page=page)
