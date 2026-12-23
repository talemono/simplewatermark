"""Tests for simplewatermark.core (backward-compatible v0.1 API, no GUI)."""

import pytest
from PIL import Image

from simplewatermark.core import (
    _luminance,
    _parse_color,
    add_logo_watermark,
    add_logo_watermark_prepared,
    add_text_watermark,
    calculate_position,
    prepare_logo_for_image,
)
from simplewatermark.errors import ErrorCode, WatermarkError

# --- _parse_color ---


def test_parse_color_hex_white():
    assert _parse_color("#FFFFFF") == (255, 255, 255)


def test_parse_color_hex_black():
    assert _parse_color("#000000") == (0, 0, 0)


def test_parse_color_hex_mixed():
    assert _parse_color("#FF00CC") == (255, 0, 204)


def test_parse_color_rgb_format():
    assert _parse_color("100, 150, 200") == (100, 150, 200)


def test_parse_color_empty_raises():
    with pytest.raises(WatermarkError) as exc:
        _parse_color("")
    assert isinstance(exc.value, ValueError)
    assert exc.value.code == ErrorCode.INVALID_COLOR.value


def test_parse_color_hex_invalid_length_raises():
    for bad in ("#FFF", "#FFFFFFFF"):
        with pytest.raises(WatermarkError) as exc:
            _parse_color(bad)
        assert isinstance(exc.value, ValueError)
        assert exc.value.code == ErrorCode.INVALID_COLOR.value


def test_parse_color_rgb_invalid_parts_raises():
    for bad in ("1,2", "1,2,3,4"):
        with pytest.raises(WatermarkError) as exc:
            _parse_color(bad)
        assert isinstance(exc.value, ValueError)
        assert exc.value.code == ErrorCode.INVALID_COLOR.value


def test_parse_color_rgb_out_of_range_raises():
    for bad in ("-1, 0, 0", "0, 256, 0"):
        with pytest.raises(WatermarkError) as exc:
            _parse_color(bad)
        assert isinstance(exc.value, ValueError)
        assert exc.value.code == ErrorCode.INVALID_COLOR.value


# --- _luminance ---


def test_luminance_black():
    assert _luminance((0, 0, 0)) == 0.0


def test_luminance_white():
    result = _luminance((255, 255, 255))
    assert isinstance(result, float)
    assert result > 200.0


def test_luminance_mid_gray():
    result = _luminance((128, 128, 128))
    assert isinstance(result, float)
    assert 50.0 < result < 150.0


# --- calculate_position ---

# Base 200x100, overlay 40x20, margin 10


def test_calculate_position_top_left():
    assert calculate_position((200, 100), (40, 20), position="top-left", margin=10) == (10, 10)


def test_calculate_position_top_right():
    assert calculate_position((200, 100), (40, 20), position="top-right", margin=10) == (150, 10)


def test_calculate_position_bottom_left():
    assert calculate_position((200, 100), (40, 20), position="bottom-left", margin=10) == (10, 70)


def test_calculate_position_bottom_right():
    assert calculate_position((200, 100), (40, 20), position="bottom-right", margin=10) == (150, 70)


def test_calculate_position_center():
    assert calculate_position((200, 100), (40, 20), position="center", margin=10) == (80, 40)


def test_calculate_position_default_bottom_right():
    assert calculate_position((200, 100), (40, 20), margin=10) == (150, 70)


# --- add_text_watermark ---


def test_add_text_watermark_returns_image(sample_image):
    result = add_text_watermark(sample_image, "test")
    assert isinstance(result, Image.Image)
    assert result.size == sample_image.size
    assert result.mode == "RGBA"
    assert result.tobytes() != sample_image.convert("RGBA").tobytes()


# --- add_logo_watermark / add_logo_watermark_prepared ---


def test_add_logo_watermark_returns_image(sample_image, logo_path):
    result = add_logo_watermark(sample_image, logo_path)
    assert isinstance(result, Image.Image)
    assert result.size == sample_image.size
    assert result.mode == "RGBA"

    dark = Image.new("RGB", (200, 100), "black")
    dark_result = add_logo_watermark(dark, logo_path)
    assert dark_result.tobytes() != dark.convert("RGBA").tobytes()


def test_add_logo_watermark_missing_and_bomb(sample_image, logo_path, tmp_path, monkeypatch):
    with pytest.raises(WatermarkError) as exc_missing:
        add_logo_watermark(sample_image, tmp_path / "no_logo.png")
    assert exc_missing.value.code == ErrorCode.LOGO_NOT_FOUND.value

    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 100)
    with pytest.raises(WatermarkError) as exc_bomb:
        add_logo_watermark(sample_image, logo_path)
    assert exc_bomb.value.code == ErrorCode.IMAGE_TOO_LARGE.value


def test_add_logo_watermark_prepared_returns_image(sample_image, logo_path):
    with Image.open(logo_path) as opened:
        logo = opened.convert("RGBA")
    prepared = prepare_logo_for_image(
        logo=logo,
        image_size=sample_image.size,
        scale=0.25,
        scale_basis="width",
        opacity=150,
        sharpen=False,
    )
    result = add_logo_watermark_prepared(sample_image, prepared, position="bottom-right", margin=20)
    assert isinstance(result, Image.Image)
    assert result.size == sample_image.size
    assert result.mode == "RGBA"


# --- prepare_logo_for_image ---


def test_prepare_logo_for_image_scale_width(logo_path):
    with Image.open(logo_path) as opened:
        logo = opened.convert("RGBA")
    # 200 * 0.25 = 50 width
    result = prepare_logo_for_image(
        logo=logo,
        image_size=(200, 100),
        scale=0.25,
        scale_basis="width",
        opacity=200,
        sharpen=False,
    )
    assert result.width == 50
    assert result.mode == "RGBA"


def test_prepare_logo_for_image_scale_longest(logo_path):
    with Image.open(logo_path) as opened:
        logo = opened.convert("RGBA")
    # max(200,100)=200, 200*0.25=50
    result = prepare_logo_for_image(
        logo=logo,
        image_size=(200, 100),
        scale=0.25,
        scale_basis="longest",
        opacity=255,
        sharpen=False,
    )
    assert result.width == 50
    assert result.mode == "RGBA"
