# Podcast Playlist for Music Assistant

A Music Assistant plugin that maintains a playlist of new, unfinished episodes from selected podcasts. New episodes are automatically added to the playlist, and finished episodes are automatically removed.

## Features

- **Automatic episode tracking**: Monitors selected podcasts for new episodes on a configurable schedule.
- **Smart playlist**: Maintains a virtual playlist containing only unfinished episodes from your selected podcasts.
- **Flexible podcast selection**: Choose podcasts from your Music Assistant library or add manual RSS feed URLs.
- **Configurable ordering**: New episodes can be added to the top (newest first) or bottom (oldest first) of the playlist.
- **Automatic cleanup**: Episodes are removed from the playlist when they are played to completion.
- **Library sync** (optional): Mirror the playlist to a real Music Assistant library playlist. New episodes are added and finished episodes are removed — including episodes you added manually. Unfinished episodes are always kept.

## Installation

This plugin is a community provider for Music Assistant. To install it:

1. Enable the community catalog in the Music Assistant Marketplace.
2. Search for "Podcast Playlist" and install it.
3. Add the plugin under **Settings → Plugins**.

## Configuration

After adding the plugin, configure it under **Settings → Plugins → Podcast Playlist**:

| Setting | Description | Default |
| --- | --- | --- |
| **Podcasts** | Select podcasts from your Music Assistant library to monitor. | None |
| **RSS feed URLs** | Additional podcast RSS feed URLs to monitor (one per line). | None |
| **Add new episodes** | Where to add new episodes: at the **top** (newest first) or **bottom** (oldest first). | Top |
| **Refresh interval** | How often to check for new episodes, in hours. | 1 |
| **Sync to library playlist** | Maintain a real library playlist. New episodes are added, finished ones removed (including manual additions). Unfinished episodes are kept. | Off |

## Usage

Once configured, the plugin exposes a **Podcast Playlist** under **Browse → Podcast Playlist**. This virtual playlist always contains the latest unfinished episodes from your selected podcasts.

- Play the playlist on any player to listen to your unfinished episodes in order.
- Episodes are automatically removed when played to completion.
- New episodes appear automatically on the next refresh cycle.

### Library playlist sync

When **Sync to library playlist** is enabled, the plugin creates and maintains a real Music Assistant library playlist named **Podcast Playlist**:

- **New episodes** from your monitored podcasts are added automatically.
- **Finished episodes** (played to completion) are removed automatically — this applies to all episodes, including ones you added manually.
- **Unfinished episodes** are always kept, whether added by the plugin or by you.

This means you can use the library playlist as your personal listening queue — add any episode you want (e.g. older episodes), and the plugin will add new releases and clean up everything once it's finished.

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
