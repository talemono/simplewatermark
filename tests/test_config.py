"""Tests for configuration, color parsing, bundled fonts, and JSON presets."""

from __future__ import annotations

import json

import pytest
from PIL import Image, ImageFont

from simplewatermark.config import (
    OutputConfig,
    WatermarkConfig,
    load_preset,
    luminance,
    merge_configs,
    parse_color,
    save_preset,
)
from simplewatermark.errors import ErrorCode, WatermarkError, WatermarkValueError
from simplewatermark.fonts import load_font


def test_parse_color_valid():
    assert parse_color("#FFFFFF") == (255, 255, 255)
    assert parse_color("#000000") == (0, 0, 0)
    assert parse_color("#FF00CC") == (255, 0, 204)
    assert parse_color("100, 150, 200") == (100, 150, 200)


@pytest.mark.parametrize(
    "bad_color",
    [
        "",
        "   ",
        "#FFF",
        "#FFFFFFFF",
        "#GGGGGG",
        "#-1+2 3",
        "#-f-f-f",
        "# 12345",
        "1,2",
        "1,2,3,4",
        "-1,0,0",
        "0,256,0",
        "a,b,c",
    ],
)
def test_parse_color_invalid(bad_color):
    with pytest.raises(WatermarkValueError) as exc_info:
        parse_color(bad_color)
    assert isinstance(exc_info.value, ValueError)
    assert exc_info.value.code == ErrorCode.INVALID_COLOR.value


def test_luminance():
    assert luminance((0, 0, 0)) == 0.0
    assert luminance((255, 255, 255)) > 200.0
    assert 50.0 < luminance((128, 128, 128)) < 150.0


def test_config_validation():
    WatermarkConfig(mode="text", text="Sample").validate()
    WatermarkConfig(mode="text", text="Sample", tile_spacing=0.1).validate()
    OutputConfig().validate()
    OutputConfig(suffix="").validate()

    with pytest.raises(WatermarkValueError) as exc:
        WatermarkConfig(mode="text", text="   ").validate()
    assert exc.value.code == ErrorCode.INVALID_ARGUMENTS.value

    with pytest.raises(WatermarkValueError) as exc:
        WatermarkConfig(mode="logo", logo=None).validate()
    assert exc.value.code == ErrorCode.INVALID_ARGUMENTS.value

    with pytest.raises(WatermarkValueError):
        WatermarkConfig(mode="text", text="hi", opacity=256).validate()

    with pytest.raises(WatermarkValueError):
        OutputConfig(quality=0).validate()


@pytest.mark.parametrize(
    "bad_spacing",
    [0, -1.0, 0.09, 0.001, float("nan"), float("inf"), float("-inf"), False],
)
def test_config_tile_spacing_bounds(bad_spacing):
    with pytest.raises(WatermarkValueError) as exc:
        WatermarkConfig(mode="text", text="hi", tile_spacing=bad_spacing).validate()
    assert exc.value.code == ErrorCode.INVALID_ARGUMENTS.value


@pytest.mark.parametrize(
    "bad_suffix",
    ["/../../escaped", "../escape", "sub/dir", "sub\\dir", "bad\x00suffix", ".."],
)
def test_output_config_suffix_traversal_rejected(bad_suffix):
    with pytest.raises(WatermarkValueError) as exc:
        OutputConfig(suffix=bad_suffix).validate()
    assert exc.value.code == ErrorCode.INVALID_ARGUMENTS.value


@pytest.mark.parametrize(
    "bad_template",
    [
        "{unknown}",
        "{filename:{filename.__class__.__name__[0]}}",
        "{index!r}",
        "{index:999999999}",
        "{filename:d}",
        "{index:" + "0" * 33 + "}",
    ],
)
def test_config_validates_text_template(bad_template):
    with pytest.raises(WatermarkValueError) as exc:
        WatermarkConfig(mode="text", text=bad_template).validate()
    assert exc.value.code == ErrorCode.INVALID_TEMPLATE.value


def test_config_normalizes_str_paths_and_rejects_invalid_types(tmp_path):
    logo_file = tmp_path / "brand.png"
    font_file = tmp_path / "custom.ttf"

    wm_logo = WatermarkConfig(mode="logo", logo=str(logo_file))  # type: ignore[arg-type]
    assert wm_logo.logo == logo_file
    wm_logo.validate()

    wm_text = WatermarkConfig(mode="text", text="Hi", font=str(font_file))  # type: ignore[arg-type]
    assert wm_text.font == font_file
    wm_text.validate()

    for bad_logo in ("", "   ", 123):
        with pytest.raises(WatermarkValueError) as exc:
            WatermarkConfig(mode="logo", logo=bad_logo).validate()  # type: ignore[arg-type]
        assert exc.value.code == ErrorCode.INVALID_ARGUMENTS.value

    for bad_font in ("", "   ", 123):
        with pytest.raises(WatermarkValueError) as exc:
            WatermarkConfig(mode="text", text="Hi", font=bad_font).validate()  # type: ignore[arg-type]
        assert exc.value.code == ErrorCode.INVALID_ARGUMENTS.value


def test_preset_save_and_load_accepts_str_paths(tmp_path):
    assets_dir = tmp_path / "assets"
    assets_dir.mkdir()
    logo_file = assets_dir / "logo.png"
    Image.new("RGBA", (20, 20), (255, 255, 255, 255)).save(logo_file)

    preset_dir = tmp_path / "presets"
    preset_dir.mkdir()
    preset_path = preset_dir / "brand.json"

    wm = WatermarkConfig(mode="logo", logo=str(logo_file))  # type: ignore[arg-type]
    save_preset(str(preset_path), wm, OutputConfig())

    raw = json.loads(preset_path.read_text(encoding="utf-8"))
    assert raw["watermark"]["logo"] == "../assets/logo.png"

    loaded = load_preset(str(preset_path))
    assert loaded.watermark.logo == logo_file.resolve()


def test_preset_save_and_load_resolves_relative_paths(tmp_path, monkeypatch):
    assets_dir = tmp_path / "brand"
    assets_dir.mkdir()
    logo_file = assets_dir / "logo.png"
    Image.new("RGBA", (20, 20), (255, 255, 255, 255)).save(logo_file)

    preset_dir = tmp_path / "project"
    preset_dir.mkdir()
    preset_path = preset_dir / ".watermark.json"

    wm = WatermarkConfig(
        mode="logo",
        logo=logo_file,
        position="bottom-right",
        scale=0.18,
        scale_basis="longest",
        opacity=180,
    )
    out = OutputConfig(format="webp", max_side=1600, quality=88)
    save_preset(preset_path, wm, out)

    raw = json.loads(preset_path.read_text(encoding="utf-8"))
    assert raw["version"] == 1
    assert raw["watermark"]["logo"] == "../brand/logo.png"

    # Loading from a completely different working directory still resolves logo.png
    other_dir = tmp_path / "elsewhere"
    other_dir.mkdir()
    monkeypatch.chdir(other_dir)

    loaded = load_preset(preset_path)
    assert loaded.version == 1
    assert loaded.watermark.mode == "logo"
    assert loaded.watermark.logo == logo_file.resolve()
    assert loaded.watermark.scale == 0.18
    assert loaded.watermark.scale_basis == "longest"
    assert loaded.output.format == "webp"
    assert loaded.output.max_side == 1600


def test_load_preset_missing_file(tmp_path):
    with pytest.raises(WatermarkError) as exc:
        load_preset(tmp_path / "missing.json")
    assert exc.value.code == ErrorCode.FILE_NOT_FOUND.value


@pytest.mark.parametrize(
    "payload",
    [
        "not json{",
        "[]",
        json.dumps({"version": 2, "watermark": {"mode": "text", "text": "x"}}),
        json.dumps({"version": 1, "extra": 1, "watermark": {"mode": "text", "text": "x"}}),
        json.dumps({"version": 1, "watermark": {"text": "x"}}),
        json.dumps({"version": 1, "watermark": {"mode": "text", "text": "x", "unknown": 1}}),
        json.dumps({"version": 1, "watermark": {"mode": "text", "text": "x", "opacity": True}}),
        json.dumps(
            {"version": 1, "watermark": {"mode": "text", "text": "x"}, "output": {"bad": 1}}
        ),
        json.dumps({"version": 1, "watermark": {"mode": "text", "text": "x", "color": "nope"}}),
        json.dumps({"version": 1, "watermark": {"mode": "text", "text": "{invalid_var}"}}),
        json.dumps(
            {
                "version": 1,
                "watermark": {"mode": "text", "text": "x"},
                "output": {"suffix": "../escape"},
            }
        ),
    ],
)
def test_load_preset_invalid(tmp_path, payload):
    p = tmp_path / "bad.json"
    p.write_text(payload, encoding="utf-8")
    with pytest.raises(WatermarkValueError) as exc:
        load_preset(p)
    assert exc.value.code == ErrorCode.INVALID_PRESET.value


def test_merge_configs_precedence_and_mode_switch(tmp_path):
    logo_file = tmp_path / "logo.png"
    Image.new("RGBA", (10, 10)).save(logo_file)
    preset_path = tmp_path / ".watermark.json"
    save_preset(
        preset_path,
        WatermarkConfig(mode="logo", logo=logo_file, opacity=180, margin_pct=5.0),
        OutputConfig(format="webp", max_side=1600),
    )
    preset = load_preset(preset_path)

    # Override mode to text, override margin in px and format
    wm, out = merge_configs(
        preset,
        {"text": "PROOF", "opacity": 90, "margin": 12},
        {"format": "jpg"},
    )
    assert wm.mode == "text"
    assert wm.text == "PROOF"
    assert wm.logo is None
    assert wm.opacity == 90
    assert wm.margin == 12
    assert wm.margin_pct is None
    assert out.format == "jpg"
    assert out.max_side == 1600


def test_merge_configs_font_size_and_text_scale_precedence(tmp_path):
    preset_path = tmp_path / "p.json"
    save_preset(
        preset_path,
        WatermarkConfig(mode="text", text="Hi", font_size=40, text_scale=None),
        OutputConfig(),
    )
    preset = load_preset(preset_path)
    assert preset.watermark.font_size == 40
    assert preset.watermark.text_scale is None

    wm, _ = merge_configs(preset, {"text_scale": 0.06}, {})
    assert wm.text_scale == 0.06
    assert wm.font_size is None


def test_load_font_bundled_cached_and_missing(tmp_path):
    bundled_a = load_font(None, 24)
    bundled_b = load_font(None, 24)
    assert isinstance(bundled_a, ImageFont.FreeTypeFont)
    assert bundled_a is bundled_b

    with pytest.raises(WatermarkError) as exc:
        load_font(tmp_path / "no_font.ttf", 24)
    assert exc.value.code == ErrorCode.FONT_NOT_FOUND.value
