"""Internal data models for the Podcast Playlist provider."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from mashumaro import DataClassDictMixin


@dataclass
class TrackedEpisode(DataClassDictMixin):
    """A podcast episode tracked in the playlist."""

    uri: str
    podcast_uri: str
    podcast_name: str
    episode_name: str
    date_added: datetime
    duration: float = 0
    fully_played: bool = False


@dataclass
class PodcastState(DataClassDictMixin):
    """State for a single monitored podcast."""

    uri: str
    name: str
    # URIs of the episodes we have already seen (to detect new ones)
    known_episode_uris: list[str] = field(default_factory=list)
    # Timestamp of the most recent refresh
    last_refresh: datetime | None = None


@dataclass
class PlaylistState(DataClassDictMixin):
    """Persisted state of the podcast playlist."""

    # Episodes currently in the playlist, in order
    episodes: list[TrackedEpisode] = field(default_factory=list)
    # Per-podcast tracking state
    podcasts: dict[str, PodcastState] = field(default_factory=dict)
    # Library database ID of the synced playlist (if library sync is enabled)
    library_playlist_id: str | None = None
    # Episode URIs the plugin has added to the library playlist.
    # Used to know which episodes are safe to remove when finished,
    # without touching manually added episodes.
    library_synced_uris: list[str] = field(default_factory=list)
