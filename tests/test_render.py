"""Tests for rendering, templates, tiling, text_scale, and oversized overlays."""

from __future__ import annotations

from datetime import datetime

import pytest
from PIL import Image

from simplewatermark.config import WatermarkConfig
from simplewatermark.errors import ErrorCode, WatermarkValueError
from simplewatermark.render import (
    apply_watermark,
    build_text_overlay,
    calculate_position,
    expand_template,
    place_tiled,
    prepare_logo_for_image,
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
    ],
)
def test_expand_template_invalid_raises(bad_template):
    with pytest.raises(WatermarkValueError) as exc:
        expand_template(bad_template, filename="a.jpg")
    assert exc.value.code == ErrorCode.INVALID_TEMPLATE.value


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


def test_place_tiled_invalid_spacing_raises():
    base = Image.new("RGB", (100, 100))
    overlay = Image.new("RGBA", (20, 20))
    with pytest.raises(WatermarkValueError) as exc:
        place_tiled(base, overlay, spacing=0)
    assert exc.value.code == ErrorCode.INVALID_ARGUMENTS.value
