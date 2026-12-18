# Podcast Playlist for Music Assistant

> [!WARNING]
> **Alpha version — expect bugs and breaking changes.**
> This plugin is in early development. It has not been tested against a live Music Assistant server and is not yet submitted to the community catalog. Some advertised features are not fully working yet — see [Known Limitations](#known-limitations) below.

A Music Assistant plugin that maintains a library playlist of new, unfinished episodes from selected podcasts. New episodes are automatically added to the playlist, and finished episodes are automatically removed.

## Known Limitations

The following features are **not yet working** or have significant caveats in this alpha version:

| Feature | Status |
| --- | --- |
| **RSS feed URLs** | Not working. The config field accepts URLs, but they are resolved as Music Assistant URIs, not fetched as external feeds. Only podcasts already in your MA library (added via a podcast provider like Podcast Index, iTunes, or RSS Feed) will be monitored. |
| **Add to top (library playlist)** | The per-podcast add position only affects the internal tracking order. New episodes are always appended to the end of the library playlist (the MA API does not support inserting at arbitrary positions). |
| **Offline finish detection** | Episodes finished while the plugin is not running are not automatically removed from the library playlist. They stay until manually removed or played to completion again while the plugin is running. |
| **Testing** | No integration tests against a live Music Assistant server. Only unit tests for data models and config entries exist. |
| **Community catalog** | Not yet submitted. Manual installation from source is required. |

## Features

- **Automatic episode tracking**: Monitors selected podcasts for new episodes on a configurable schedule.
- **Library playlist**: Maintains a real Music Assistant library playlist named **Podcast Playlist** containing only unfinished episodes from your selected podcasts.
- **Podcast picker**: Select podcasts from your Music Assistant library via a graphical multi-select dropdown.
- **Initial episode limit**: When a new podcast is added, only its most recent unfinished episodes are added (configurable) instead of its entire history.
- **Per-podcast ordering**: Choose individually for each podcast whether new episodes are added to the top (newest first) or bottom (oldest first) of the internal tracking order.
- **Automatic cleanup**: Episodes are removed from the playlist when they are played to completion.

## Installation

This plugin is not yet available in the community catalog. To install it manually:

1. Clone this repository into your Music Assistant custom providers directory.
2. Restart Music Assistant.
3. Add the plugin under **Settings → Plugins → Podcast Playlist**.

## Configuration

After adding the plugin, configure it under **Settings → Plugins → Podcast Playlist**:

| Setting | Description | Default |
| --- | --- | --- |
| **Podcasts** | Select podcasts from your library via a multi-select dropdown. All podcasts in your MA library are available. | None |
| **RSS feed URLs** | Not yet working — see [Known Limitations](#known-limitations). | None |
| **Add position** (per podcast) | After selecting podcasts, each one gets its own **Add position** setting under "Per-podcast options": **top** (newest first) or **bottom** (oldest first). Reopen the settings page after selecting podcasts to see these entries. | Top |
| **Playlist** (per podcast) | Each podcast also gets a **Playlist** dropdown under "Per-podcast options": **Default** routes its episodes to the main managed playlist, or pick a specific compatible playlist to route that podcast's episodes elsewhere. | Default |
| **Refresh interval** | How often to check for new episodes, in hours. | 1 |
| **Initial episode limit** | When a new podcast is added, only this many of its most recent unfinished episodes are added to the playlist instead of its entire history. Episodes beyond the limit are marked as known and never added later. | 5 |
| **Managed playlist** | Dropdown to select which playlist the plugin manages. Lists **Create New** plus all compatible playlists (builtin provider, editable, supporting podcast episodes) — incompatible playlists are never offered. Changing the selection takes effect on the next refresh. | Create New |

## Usage

Once configured, the plugin creates and maintains a real Music Assistant library playlist named **Podcast Playlist**:

- **New episodes** from your monitored podcasts are added automatically on each refresh.
- **Episodes are removed only when played to completion** — detected in real time via playback progress reports.
- **Manually added episodes are never removed by the sync.** Even if you add an episode you already listened to in the past, it stays in the playlist until you play it to completion again.

This means you can use the library playlist as your personal listening queue — add any episode you want (e.g. older or previously played episodes), and the plugin will add new releases and remove episodes only after you finish listening to them.

You can find the playlist in your Music Assistant library under **Playlists → Podcast Playlist** and play it on any player. Feel free to rename it — the plugin tracks the playlist by its ID, not its name, and keeps maintaining it after a rename.

**Choosing the playlist:** use the **Managed playlist** dropdown in the settings to pick which playlist the plugin manages. Only compatible playlists are listed (builtin provider, editable, supporting podcast episodes) — playlists from music services, read-only playlists, and track-only playlists are never offered. Select **Create New** to have the plugin create a fresh playlist (named **Podcast Playlist**, or **Podcast Playlist (1)**, **(2)**, … if that name is taken). Changing the selection takes effect on the next refresh; the previously managed playlist is left untouched.

**Per-podcast playlists:** each selected podcast also gets a **Playlist** dropdown under "Per-podcast options". **Default** routes that podcast's episodes to the main managed playlist; picking a specific playlist routes its episodes there instead. Routing follows the current setting on every sync (add-only: episodes already in a previous playlist stay there until played to completion). Finished episodes are removed from every managed playlist that contains them.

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
