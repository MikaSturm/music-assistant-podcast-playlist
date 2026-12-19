"""Collage cover generation for managed playlists.

Builds a 512x512 RGB PNG from the cover art of the configured podcasts.
Podcast episodes have no artists/albums, so MA's Playlist Metadata provider
cannot build a collage for them — this module fills that gap.
"""

from __future__ import annotations

import logging
from io import BytesIO

from PIL import Image

LOGGER = logging.getLogger(__name__)

CANVAS_SIZE = 512
TILE_SIZE = 256
EMPTY_COLOR = (32, 32, 32)
# 2x2 grid slot positions for 3-4 image collages
GRID_SLOTS = [(0, 0), (TILE_SIZE, 0), (0, TILE_SIZE), (TILE_SIZE, TILE_SIZE)]


def _center_crop(image: Image.Image, aspect: float) -> Image.Image:
    """Center-crop the image to the given width/height aspect ratio."""
    width, height = image.size
    if width / height > aspect:
        # too wide: crop the sides
        new_width = int(height * aspect)
        left = (width - new_width) // 2
        return image.crop((left, 0, left + new_width, height))
    # too tall: crop top/bottom
    new_height = int(width / aspect)
    top = (height - new_height) // 2
    return image.crop((0, top, width, top + new_height))


def create_collage(images: list[bytes]) -> bytes:
    """Create a 512x512 RGB PNG collage from image bytes.

    Layout depends on the number of successfully decoded images:
    - 0: plain dark gray canvas
    - 1: center-cropped square, full-bleed 512x512
    - 2: each center-cropped to 1:2, 256x512 side by side
    - 3-4: center-cropped squares, 256x256 in a 2x2 grid; unfilled slots
      stay dark gray
    - more than 4: the first 4 are used

    Images that fail to decode are skipped with a warning.
    """
    decoded: list[Image.Image] = []
    for data in images:
        try:
            with Image.open(BytesIO(data)) as source:
                decoded.append(source.convert("RGB"))
        except Exception as err:
            LOGGER.warning("Skipping undecodable cover image: %s", err)

    canvas = Image.new("RGB", (CANVAS_SIZE, CANVAS_SIZE), EMPTY_COLOR)
    count = len(decoded)
    tile: Image.Image
    if count == 1:
        tile = _center_crop(decoded[0], 1.0).resize(
            (CANVAS_SIZE, CANVAS_SIZE), Image.Resampling.LANCZOS
        )
        canvas.paste(tile, (0, 0))
    elif count == 2:
        for index, item in enumerate(decoded):
            tile = _center_crop(item, 0.5).resize(
                (TILE_SIZE, CANVAS_SIZE), Image.Resampling.LANCZOS
            )
            canvas.paste(tile, (index * TILE_SIZE, 0))
    elif count >= 3:
        for index, item in enumerate(decoded[:4]):
            tile = _center_crop(item, 1.0).resize((TILE_SIZE, TILE_SIZE), Image.Resampling.LANCZOS)
            canvas.paste(tile, GRID_SLOTS[index])

    buffer = BytesIO()
    canvas.save(buffer, format="PNG")
    return buffer.getvalue()
