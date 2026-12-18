# Podcast Playlist for Music Assistant

> [!WARNING]
> **Alpha version — expect bugs and breaking changes.**
> This plugin is in early development. It has not been tested against a live Music Assistant server and is not yet submitted to the community catalog. Some advertised features are not fully working yet — see [Known Limitations](#known-limitations) below.

A Music Assistant plugin that maintains a playlist of new, unfinished episodes from selected podcasts. New episodes are automatically added to the playlist, and finished episodes are automatically removed.

## Known Limitations

The following features are **not yet working** or have significant caveats in this alpha version:

| Feature | Status |
| --- | --- |
| **RSS feed URLs** | Not working. The config field accepts URLs, but they are resolved as Music Assistant URIs, not fetched as external feeds. Only podcasts already in your MA library (added via a podcast provider like Podcast Index, iTunes, or RSS Feed) will be monitored. |
| **Add to top (library playlist)** | The per-podcast add position only affects the virtual playlist. New episodes are always appended to the end of the synced library playlist (the MA API does not support inserting at arbitrary positions). |
| **Offline finish detection** | Episodes finished while the plugin is not running are not automatically removed from the library playlist. They stay until manually removed or played to completion again while the plugin is running. |
| **Testing** | No integration tests against a live Music Assistant server. Only unit tests for data models and config entries exist. |
| **Community catalog** | Not yet submitted. Manual installation from source is required. |

## Features

- **Automatic episode tracking**: Monitors selected podcasts for new episodes on a configurable schedule.
- **Smart playlist**: Maintains a virtual playlist containing only unfinished episodes from your selected podcasts.
- **Podcast picker**: Select podcasts from your Music Assistant library via a graphical multi-select dropdown.
- **Per-podcast ordering**: Choose individually for each podcast whether new episodes are added to the top (newest first) or bottom (oldest first).
- **Automatic cleanup**: Episodes are removed from the playlist when they are played to completion.
- **Library sync** (optional): Mirror the playlist to a real Music Assistant library playlist. New episodes are added automatically. Episodes are removed only when played to completion — including episodes you added manually, which are kept until you finish them.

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
| **Refresh interval** | How often to check for new episodes, in hours. | 1 |
| **Sync to library playlist** | Maintain a real library playlist. New episodes are added. Episodes are removed only when played to completion. | Off |

## Usage

Once configured, the plugin exposes a **Podcast Playlist** under **Browse → Podcast Playlist**. This virtual playlist always contains the latest unfinished episodes from your selected podcasts.

- Play the playlist on any player to listen to your unfinished episodes in order.
- Episodes are automatically removed when played to completion.
- New episodes appear automatically on the next refresh cycle.

### Library playlist sync

When **Sync to library playlist** is enabled, the plugin creates and maintains a real Music Assistant library playlist named **Podcast Playlist**:

- **New episodes** from your monitored podcasts are added automatically on each refresh.
- **Episodes are removed only when played to completion** — detected in real time via playback progress reports.
- **Manually added episodes are never removed by the sync.** Even if you add an episode you already listened to in the past, it stays in the playlist until you play it to completion again.

This means you can use the library playlist as your personal listening queue — add any episode you want (e.g. older or previously played episodes), and the plugin will add new releases and remove episodes only after you finish listening to them.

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
