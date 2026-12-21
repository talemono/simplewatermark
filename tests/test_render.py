"""Tests for rendering, templates, tiling, text_scale, and oversized overlays."""

from __future__ import annotations

from datetime import datetime

import pytest
from PIL import ExifTags, Image

from simplewatermark.config import WatermarkConfig
from simplewatermark.errors import ErrorCode, WatermarkError, WatermarkValueError
from simplewatermark.render import (
    apply_watermark,
    build_text_overlay,
    calculate_position,
    expand_template,
    place_single,
    place_tiled,
    prepare_logo_for_image,
    validate_template,
)


def test_expand_template_variables_and_escaped_braces():
    fixed_now = datetime(2026, 12, 17, 14, 30)
    out = expand_template(
        "PROOF #{index:03d} - {filename} - {date} ({datetime}) {{ok}}",
        filename="ring.jpg",
        index=7,
        date_format="%Y-%m-%d",
        now=fixed_now,
    )
    assert out == "PROOF #007 - ring.jpg - 2026-12-17 (2026-12-17 14:30) {ok}"


@pytest.mark.parametrize(
    "bad_template",
    [
        "{unknown}",
        "{}",
        "{filename.upper}",
        "{filename[0]}",
        "unclosed {date",
        "{filename:d}",
        "{filename:{filename.__class__.__name__[0]}}",
        "{index:{index.__class__.__mro__}}",
        "{index:{index.nonexistent}}",
        "{index!r}",
        "{index!s}",
        "{index!a}",
        "{index:999999999}",
        "{filename:.1001}",
        "{index:" + "0" * 33 + "}",
    ],
)
def test_expand_and_validate_template_invalid_raises(bad_template):
    with pytest.raises(WatermarkValueError) as exc:
        validate_template(bad_template)
    assert exc.value.code == ErrorCode.INVALID_TEMPLATE.value

    with pytest.raises(WatermarkValueError) as exc2:
        expand_template(bad_template, filename="a.jpg")
    assert exc2.value.code == ErrorCode.INVALID_TEMPLATE.value


def test_calculate_position_clamps_oversized_overlay():
    assert calculate_position((200, 100), (300, 150), position="bottom-right", margin=20) == (0, 0)
    assert calculate_position((200, 100), (300, 150), position="center", margin=20) == (0, 0)


def test_text_scale_proportional_to_image_size():
    small_overlay = build_text_overlay(
        "WATERMARK", (400, 300), font_size=None, text_scale=0.05, color="#FF0000"
    )
    large_overlay = build_text_overlay(
        "WATERMARK", (1600, 1200), font_size=None, text_scale=0.05, color="#FF0000"
    )
    assert large_overlay.width > small_overlay.width * 3


def test_prepare_logo_does_not_mutate_source():
    src_logo = Image.new("RGBA", (40, 40), (255, 0, 0, 255))
    prepared = prepare_logo_for_image(
        logo=src_logo,
        image_size=(200, 200),
        scale=0.5,
        scale_basis="width",
        opacity=100,
        sharpen=False,
    )
    assert src_logo.size == (40, 40)
    assert src_logo.getpixel((0, 0))[3] == 255
    assert prepared.size == (100, 100)
    assert prepared.getpixel((0, 0))[3] < 255


def _region_has_non_black(img: Image.Image, box: tuple[int, int, int, int]) -> bool:
    crop = img.crop(box).convert("RGB")
    return any(crop.tobytes())


def test_place_tiled_text_covers_corners_and_center():
    base = Image.new("RGB", (600, 400), (0, 0, 0))
    cfg = WatermarkConfig(
        mode="text",
        text="PROOF",
        color="#FF0000",
        opacity=200,
        text_scale=0.08,
        tile=True,
        tile_angle=30.0,
        tile_spacing=1.0,
    )
    result = apply_watermark(base, cfg)

    assert _region_has_non_black(result, (0, 0, 150, 100))
    assert _region_has_non_black(result, (450, 0, 600, 100))
    assert _region_has_non_black(result, (0, 300, 150, 400))
    assert _region_has_non_black(result, (450, 300, 600, 400))
    assert _region_has_non_black(result, (225, 150, 375, 250))


def test_place_tiled_logo_covers_corners_and_center(tmp_path):
    logo_path = tmp_path / "mark.png"
    Image.new("RGBA", (80, 40), (0, 255, 0, 255)).save(logo_path)

    base = Image.new("RGB", (600, 400), (0, 0, 0))
    cfg = WatermarkConfig(
        mode="logo",
        logo=logo_path,
        opacity=180,
        scale=0.2,
        tile=True,
        tile_angle=30.0,
        tile_spacing=1.1,
    )
    result = apply_watermark(base, cfg)

    assert _region_has_non_black(result, (0, 0, 150, 100))
    assert _region_has_non_black(result, (450, 0, 600, 100))
    assert _region_has_non_black(result, (0, 300, 150, 400))
    assert _region_has_non_black(result, (450, 300, 600, 400))
    assert _region_has_non_black(result, (225, 150, 375, 250))


@pytest.mark.parametrize(
    "bad_spacing", [0, -0.5, 0.05, float("nan"), float("inf"), float("-inf"), False]
)
def test_place_tiled_invalid_spacing_raises(bad_spacing):
    base = Image.new("RGB", (100, 100))
    overlay = Image.new("RGBA", (20, 20))
    with pytest.raises(WatermarkValueError) as exc:
        place_tiled(base, overlay, spacing=bad_spacing)
    assert exc.value.code == ErrorCode.INVALID_ARGUMENTS.value


def test_place_tiled_small_spacing_covers_top_left_edge():
    base = Image.new("RGB", (120, 120), (0, 0, 0))
    # Overlay with colored pixel only at its bottom-right quadrant;
    # with spacing=0.25, tiles starting at negative offsets must still hit (0..10, 0..10)
    overlay = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
    for y in range(25, 40):
        for x in range(25, 40):
            overlay.putpixel((x, y), (255, 0, 0, 255))

    result = place_tiled(base, overlay, angle=0.0, spacing=0.25)
    assert _region_has_non_black(result, (0, 0, 10, 10))


def test_place_single_and_tiled_accept_rgb_overlay():
    base = Image.new("RGB", (100, 100), (0, 0, 0))
    rgb_overlay = Image.new("RGB", (20, 20), (0, 255, 0))

    single = place_single(base, rgb_overlay, position="top-left", margin=5)
    assert single.mode == "RGBA"
    assert single.getpixel((10, 10))[:3] == (0, 255, 0)

    tiled = place_tiled(base, rgb_overlay, angle=30.0, spacing=1.0)
    assert tiled.mode == "RGBA"
    assert _region_has_non_black(tiled, (0, 0, 100, 100))


def test_apply_watermark_non_90_rotate_uses_rgba_transparent_corners():
    base = Image.new("RGB", (100, 60), (200, 50, 50))
    cfg = WatermarkConfig(mode="text", text="HI", rotate=45, opacity=180)
    result = apply_watermark(base, cfg)
    assert result.mode == "RGBA"
    # Expanded corners after 45-degree rotation must be transparent, not opaque black
    assert result.getpixel((0, 0))[3] == 0
    assert result.getpixel((result.width - 1, 0))[3] == 0
    assert result.getpixel((0, result.height - 1))[3] == 0


def test_apply_watermark_logo_exif_str_path_and_bomb(tmp_path, monkeypatch):
    # EXIF-oriented logo with str path
    logo_path = tmp_path / "orient_logo.jpg"
    exif = Image.Exif()
    exif[ExifTags.Base.Orientation] = 6  # 80x40 -> 40x80
    Image.new("RGB", (80, 40), "blue").save(logo_path, format="JPEG", exif=exif.tobytes())

    base = Image.new("RGB", (200, 200), (0, 0, 0))
    cfg = WatermarkConfig(mode="logo", logo=str(logo_path), scale=0.25)  # type: ignore[arg-type]
    result = apply_watermark(base, cfg)
    assert _region_has_non_black(result, (0, 0, 200, 200))

    # Oversized logo triggers IMAGE_TOO_LARGE instead of uncaught DecompressionBombError
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 100)
    with pytest.raises(WatermarkError) as exc:
        apply_watermark(base, cfg)
    assert exc.value.code == ErrorCode.IMAGE_TOO_LARGE.value

    # Missing logo maps to LOGO_NOT_FOUND
    missing_cfg = WatermarkConfig(mode="logo", logo=tmp_path / "missing_logo.png")
    with pytest.raises(WatermarkError) as exc_missing:
        apply_watermark(base, missing_cfg)
    assert exc_missing.value.code == ErrorCode.LOGO_NOT_FOUND.value
