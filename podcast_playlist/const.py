"""Constants for the Podcast Playlist provider."""

from __future__ import annotations

from music_assistant_models.enums import ProviderFeature

DOMAIN = "podcast_playlist"

# The single virtual playlist this provider exposes
PLAYLIST_ID = "new_episodes"
PLAYLIST_NAME = "Podcast Playlist"

SUPPORTED_FEATURES = {
    ProviderFeature.BROWSE,
    ProviderFeature.SCROBBLE,
}

# Config keys
CONF_PODCASTS = "podcasts"
CONF_RSS_FEEDS = "rss_feeds"
CONF_REFRESH_INTERVAL = "refresh_interval"
CONF_SYNC_LIBRARY_PLAYLIST = "sync_library_playlist"

# Prefix for per-podcast add position config keys.
# The full key is f"{CONF_ADD_POSITION_PREFIX}{podcast_uri}"
CONF_ADD_POSITION_PREFIX = "add_position_"

# Config values for add_position
ADD_POSITION_TOP = "top"
ADD_POSITION_BOTTOM = "bottom"

# Defaults
DEFAULT_ADD_POSITION = ADD_POSITION_TOP
DEFAULT_REFRESH_INTERVAL = 1  # hours
DEFAULT_SYNC_LIBRARY_PLAYLIST = False

# Refresh interval bounds (in hours)
REFRESH_INTERVAL_MIN = 1
REFRESH_INTERVAL_MAX = 24

# Cache key for storing tracked episode state
CACHE_KEY_TRACKED_EPISODES = "tracked_episodes"

# Maximum number of episodes to keep per podcast in the playlist
MAX_EPISODES_PER_PODCAST = 50

# Name of the library playlist when sync is enabled
LIBRARY_PLAYLIST_NAME = "Podcast Playlist"

# Provider used for creating library playlists
LIBRARY_PLAYLIST_PROVIDER = "builtin"
