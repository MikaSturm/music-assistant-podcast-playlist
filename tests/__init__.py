"""Tests of the provider in this repository.

The provider is loaded by the server from its folder, never installed as a
package (``package = false``), so this file makes pytest put the repository
root on ``sys.path`` where the ``podcast_playlist`` folder is importable.
"""

from pathlib import Path

# the domain of the provider, which names its folder
DOMAIN = "podcast_playlist"
REPOSITORY = Path(__file__).parents[1]
