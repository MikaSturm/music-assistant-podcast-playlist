"""Tests for the collage cover generation."""

from __future__ import annotations

from io import BytesIO

from PIL import Image

from podcast_playlist.collage import EMPTY_COLOR, create_collage


def _solid_color_png(color: tuple[int, int, int], size: tuple[int, int] = (64, 64)) -> bytes:
    """Create solid-color PNG bytes for testing."""
    buffer = BytesIO()
    Image.new("RGB", size, color).save(buffer, format="PNG")
    return buffer.getvalue()


def _open(data: bytes) -> Image.Image:
    img = Image.open(BytesIO(data))
    img.load()
    return img


def test_single_image_full_bleed() -> None:
    """One image fills the whole 512x512 canvas."""
    red = (200, 30, 30)
    result = create_collage([_solid_color_png(red, (100, 50))])
    img = _open(result)
    assert img.format == "PNG"
    assert img.size == (512, 512)
    assert img.mode == "RGB"
    assert img.getpixel((256, 256)) == red
    assert img.getpixel((5, 5)) == red


def test_two_images_side_by_side() -> None:
    """Two images are split into left/right 256x512 halves."""
    red = (200, 30, 30)
    blue = (30, 30, 200)
    result = create_collage([_solid_color_png(red), _solid_color_png(blue, (30, 90))])
    img = _open(result)
    assert img.size == (512, 512)
    assert img.getpixel((100, 256)) == red
    assert img.getpixel((400, 256)) == blue


def test_four_images_grid() -> None:
    """Four images fill the 2x2 grid quadrants."""
    colors = [(200, 30, 30), (30, 200, 30), (30, 30, 200), (200, 200, 30)]
    result = create_collage([_solid_color_png(c) for c in colors])
    img = _open(result)
    assert img.size == (512, 512)
    assert img.getpixel((128, 128)) == colors[0]
    assert img.getpixel((384, 128)) == colors[1]
    assert img.getpixel((128, 384)) == colors[2]
    assert img.getpixel((384, 384)) == colors[3]


def test_three_images_leave_gray_slot() -> None:
    """Three images fill three quadrants; the fourth stays dark gray."""
    colors = [(200, 30, 30), (30, 200, 30), (30, 30, 200)]
    result = create_collage([_solid_color_png(c) for c in colors])
    img = _open(result)
    assert img.size == (512, 512)
    assert img.getpixel((128, 128)) == colors[0]
    assert img.getpixel((384, 128)) == colors[1]
    assert img.getpixel((128, 384)) == colors[2]
    assert img.getpixel((384, 384)) == EMPTY_COLOR


def test_no_images_gray_canvas() -> None:
    """Zero images produce a valid dark gray 512x512 PNG."""
    result = create_collage([])
    img = _open(result)
    assert img.format == "PNG"
    assert img.size == (512, 512)
    assert img.getpixel((256, 256)) == EMPTY_COLOR


def test_invalid_bytes_skipped() -> None:
    """Undecodable images are skipped; valid ones still produce a collage."""
    red = (200, 30, 30)
    blue = (30, 30, 200)
    result = create_collage(
        [b"not an image", _solid_color_png(red), b"\x00\x01\x02", _solid_color_png(blue)]
    )
    img = _open(result)
    assert img.format == "PNG"
    assert img.size == (512, 512)
    # two valid images -> side by side
    assert img.getpixel((100, 256)) == red
    assert img.getpixel((400, 256)) == blue


def test_all_invalid_bytes_gray_canvas() -> None:
    """Only invalid images produce the gray canvas, not an error."""
    result = create_collage([b"garbage", b"more garbage"])
    img = _open(result)
    assert img.size == (512, 512)
    assert img.getpixel((256, 256)) == EMPTY_COLOR


def test_center_crop_non_square() -> None:
    """Non-square sources are center-cropped, not distorted."""
    # wide image: left third red, middle third green, right third blue
    wide = Image.new("RGB", (300, 100))
    for x in range(300):
        color = (200, 30, 30) if x < 100 else ((30, 200, 30) if x < 200 else (30, 30, 200))
        for y in range(100):
            wide.putpixel((x, y), color)
    buffer = BytesIO()
    wide.save(buffer, format="PNG")
    result = create_collage([buffer.getvalue()])
    img = _open(result)
    # center crop keeps the middle (green) band only
    assert img.getpixel((256, 256)) == (30, 200, 30)
