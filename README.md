# Podcast Playlist for Music Assistant

> [!WARNING]
> **Beta version — expect bugs and breaking changes.**
> This plugin is in early development and only tested by the developer so far.

A Music Assistant plugin that maintains a library playlist of new, unfinished episodes from selected podcasts. New episodes are automatically added to the playlist, and finished episodes are automatically removed.

## Features

- **Automatic episode tracking**: Monitors selected podcasts for new episodes on a fixed 15-minute cycle (aligned with Music Assistant's own listing cache).
- **Library playlist**: Maintains real Music Assistant library playlists containing only unfinished episodes from your selected podcasts.
- **Podcast picker**: Select podcasts from your Music Assistant library via a graphical multi-select dropdown.
- **Initial episode limit**: When a new podcast is added, only its most recent unfinished episodes are added (configurable) instead of its entire history.
- **Per-podcast ordering**: A main **Default add position** setting (bottom by default) controls where new episodes go; each podcast can override it with its own **Add position** choice (Default = use the main setting, top = moved above existing content, bottom = appended).
- **Per-podcast playlist**: Each podcast can sync into a different playlist instead of the main playlist - to manage multiple playlists for different podcast topics.
- **Automatic cleanup**: Episodes are removed from the managed playlists when they are played to completion. Finish detection reads Music Assistant's playlog every 15 minutes (the same cycle as the episode refresh), so it works via playback, the "Mark as played" action, and even for episodes finished while the plugin was not running. A real-time playback hook additionally removes episodes instantly when the server supports it.
- **Automatic cover art**: Managed playlists get a collage cover generated from the selected podcasts' artwork, regenerated when the lineup or cover art changes. Artwork you set yourself on a playlist is never overridden.

> **Note on "scrobble":** the plugin's manifest declares the `scrobble` capability so that Music Assistant sends it playback progress reports. These reports are used only to detect when an episode has been played to completion, so it can be removed from the playlist. The plugin does not scrobble your listening history to any external service.

## Installation

**From the Marketplace (recommended):** install **Podcast Playlist** from the Music Assistant Marketplace community catalog. An admin enables the community catalog in the Marketplace settings, accepts the at-your-own-risk notice, and then installs the plugin. Afterwards, add it under **Settings → Plugins → Podcast Playlist**.

**For development and testing:** run the Music Assistant dev server with this provider repository — for example the **Music Assistant DEV SERVER** app on Home Assistant with *Provider repository* set to `MikaSturm/music-assistant-podcast-playlist`, or the dev server container with `PROVIDER_REPO=MikaSturm/music-assistant-podcast-playlist`.

## Configuration

After adding the plugin, configure it under **Settings → Plugins → Podcast Playlist**:

| Setting | Description | Default |
| --- | --- | --- |
| **Podcasts** | Select podcasts from your library via a multi-select dropdown. All podcasts in your MA library are available (add RSS feeds via MA's built-in podcast providers first). | None |
| **Default add position** | Main setting for where new episodes are added: **bottom** (oldest first, appended at the end) or **top** (newest first, moved above existing content). Per-podcast settings can override this. | Bottom |
| **Add position** (per podcast) | After selecting podcasts, each one gets its own **Add position** setting under "Per-podcast options": **Default** (use the main setting), **top** (newest first — moved to the top of the playlist) or **bottom** (oldest first — appended at the end). Reopen the settings page after selecting podcasts to see these entries. | Default |
| **Playlist** (per podcast) | Each podcast also gets a **Playlist** dropdown under "Per-podcast options": **Default** routes its episodes to the main managed playlist, or pick a specific compatible playlist to route that podcast's episodes elsewhere. | Default |
| **Initial episode limit** | When a new podcast is added, only this many of its most recent unfinished episodes are added to the playlist instead of its entire history. Episodes beyond the limit are marked as known and never added later. | 5 |
| **Managed playlist** | Dropdown to select which playlist the plugin manages. Lists **Create New** plus all compatible playlists (builtin provider, editable, supporting podcast episodes) — incompatible playlists are never offered. Changing the selection takes effect on the next refresh. When the plugin creates a playlist (or already manages one while the setting is on Create New), the setting automatically switches to that playlist. | Create New |

## Usage

Once configured, the plugin creates and maintains a real Music Assistant library playlist, by default named **Podcast Playlist**:

- **New episodes** from your monitored podcasts are added automatically on each refresh.
- **Episodes are removed only when played to completion** — detected in real time via playback progress reports.
- **Manually added episodes are never removed by the sync.** Even if you add an episode you already listened to in the past, it stays in the playlist until you play it to completion again.

This means you can use the library playlist as your personal listening queue — add any episode you want (e.g. older or previously played episodes), and the plugin will add new releases and remove episodes only after you finish listening to them.

You can find the playlist in your Music Assistant library under **Playlists** and play it on any player. Feel free to rename it — the plugin tracks the playlist by its ID, not its name, and keeps maintaining it after a rename.

**Choosing the playlist:** use the **Managed playlist** dropdown in the settings to pick which playlist the plugin manages. Only compatible playlists are listed (builtin provider, editable, supporting podcast episodes) — playlists from music services, read-only playlists, and track-only playlists are never offered. Select **Create New** to have the plugin create a fresh playlist (named **Podcast Playlist**, or **Podcast Playlist (1)**, **(2)**, … if that name is taken); the setting then automatically switches to the created playlist. Changing the selection takes effect on the next refresh; the previously managed playlist is left untouched.

**Per-podcast playlists:** each selected podcast also gets a **Playlist** dropdown under "Per-podcast options". **Default** routes that podcast's episodes to the main managed playlist; picking a specific playlist routes its episodes there instead. Routing follows the current setting on every sync (add-only: episodes already in a previous playlist stay there until played to completion). Finished episodes are removed from every managed playlist that contains them.

## Known Limitations

The following features have caveats in this version:

| Feature | Status |
| --- | --- |
| **Manual additions** | Episodes you add to a managed playlist yourself are only removed once they are finished *after* the plugin has seen them in the playlist. Re-adding an already finished episode (to re-listen) is respected and never auto-removed. If you add an episode and finish it within the same 15-minute cycle, removal is delayed by one cycle to protect quick re-adds. |

## Development

### Prerequisites

- Python 3.13 or newer
- [uv](https://docs.astral.sh/uv/) package manager

### Setup

```bash
uv sync --locked
```

### Running tests

```bash
uv run pytest
```

### Linting and type checking

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy podcast_playlist
```

## License

Apache-2.0. See [LICENSE](LICENSE) for details.
