"""Constants for the Podcast Playlist provider."""

from __future__ import annotations

from music_assistant_models.enums import ProviderFeature

DOMAIN = "podcast_playlist"

SUPPORTED_FEATURES = {
    ProviderFeature.SCROBBLE,
}

# Config keys
CONF_PODCASTS = "podcasts"
CONF_INITIAL_EPISODE_LIMIT = "initial_episode_limit"
CONF_MANAGED_PLAYLIST = "managed_playlist"
CONF_DEFAULT_ADD_POSITION = "default_add_position"

# Prefix for per-podcast add position config keys.
# The full key is f"{CONF_ADD_POSITION_PREFIX}{podcast_uri}"
CONF_ADD_POSITION_PREFIX = "add_position_"

# Prefix for per-podcast playlist override config keys.
# The full key is f"{CONF_PLAYLIST_PREFIX}{podcast_uri}"
CONF_PLAYLIST_PREFIX = "playlist_"

# Config values for add_position
ADD_POSITION_TOP = "top"
ADD_POSITION_BOTTOM = "bottom"

# Special value of a per-podcast add position override: use the main
# default_add_position setting. Any other value is an explicit position.
ADD_POSITION_DEFAULT = "default"

# Special value of a per-podcast playlist override: route the podcast's
# episodes to the main managed playlist. Any other value is a library
# playlist ID.
PLAYLIST_DEFAULT = "default"

# Special value of managed_playlist: create a new playlist instead of
# managing an existing one. Any other value is a library playlist ID.
MANAGED_PLAYLIST_CREATE_NEW = "create_new"

# Defaults
DEFAULT_ADD_POSITION = ADD_POSITION_BOTTOM
DEFAULT_INITIAL_EPISODE_LIMIT = 5
DEFAULT_MANAGED_PLAYLIST = MANAGED_PLAYLIST_CREATE_NEW

# Interval of the unified refresh run (new-episode refresh + playlog finish
# check), in seconds. Aligned with MA's own listing cache expiration
# (LISTING_CACHE_EXPIRATION = 15 min): a run sees a fresh episode listing,
# and runs are cheap (local DB reads; provider fetches are bounded by that
# same cache). MA's task scheduler only supports hourly+ schedules, so the
# loop uses a self-rescheduling call_later chain instead of a registered
# task. Not configurable: a fixed interval keeps behavior predictable.
REFRESH_INTERVAL_SECONDS = 15 * 60

# Watchdog timeout for a single refresh run, in seconds. Bounds a hung run
# (e.g. a stalled network call) so it cannot stall the refresh loop; the
# next run stays scheduled regardless. Must stay below the interval.
REFRESH_RUN_TIMEOUT_SECONDS = 5 * 60

# Initial episode limit bounds (episodes added when a new podcast is added)
INITIAL_EPISODE_LIMIT_MIN = 1
INITIAL_EPISODE_LIMIT_MAX = 50

# Cache key for storing tracked episode state
CACHE_KEY_TRACKED_EPISODES = "tracked_episodes"

# Cache category (int) for the persisted plugin state. Entries are scoped
# per provider instance via the cache `provider` parameter, so a reinstall
# (new instance id) starts with fresh state and multiple instances do not
# share state.
CACHE_CATEGORY_STATE = 1

# Maximum number of episodes to fetch per podcast
MAX_EPISODES_PER_PODCAST = 50

# Name of the library playlist this provider maintains
LIBRARY_PLAYLIST_NAME = "Podcast Playlist"

# Provider used for creating library playlists
LIBRARY_PLAYLIST_PROVIDER = "builtin"
