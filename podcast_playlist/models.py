"""Internal data models for the Podcast Playlist provider."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime  # noqa: TC003 - mashumaro resolves annotations at runtime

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
    # Path of the podcast's current thumb image, used for cover change
    # detection (recorded on every refresh, refreshed on cover regeneration)
    cover_path: str | None = None


@dataclass
class PlaylistState(DataClassDictMixin):
    """Persisted state of the podcast playlist."""

    # Episodes currently tracked for the library playlist, in order
    episodes: list[TrackedEpisode] = field(default_factory=list)
    # Per-podcast tracking state
    podcasts: dict[str, PodcastState] = field(default_factory=dict)
    # Library database ID of the managed playlist
    library_playlist_id: str | None = None
    # Last seen value of the managed-playlist setting, used to detect
    # when the user changes the selection (so the new choice takes effect)
    playlist_choice: str | None = None
    # Epoch of the last playlog finish check. Used as the window start for
    # "finished since the previous check" queries; across restarts the gap
    # since this timestamp is the time the plugin was offline.
    last_check_at: float | None = None
    # First-sighting time (epoch) of manually added episodes found in managed
    # playlists. Compared against playlog finish times to tell "finished
    # after it was added" (remove) from "added after it was finished"
    # (manual re-add for re-listening, keep).
    manual_seen: dict[str, float] = field(default_factory=dict)
    # Manually added episodes whose add and finish fell within the same check
    # interval (order unknowable). Removal is pended one interval: if the
    # episode is still fully played at the next check it is removed, if a
    # re-listen cleared the played flag it is kept.
    pending_removal: list[str] = field(default_factory=list)
    # Episodes whose removal from the managed playlists failed (e.g. the
    # playlist changed between listing and removal). Retried on every finish
    # check until the removal succeeds; dropped when a re-listen cleared the
    # played flag (the re-listen is respected).
    pending_playlist_removal: list[str] = field(default_factory=list)
    # Maps playlist item_id → fingerprint of the lineup/artwork the current
    # cover was generated from, so covers are only regenerated when the
    # configured podcasts or their cover art changed.
    cover_fingerprints: dict[str, str] = field(default_factory=dict)
