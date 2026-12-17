"""Tests for the SimpleWatermark CLI (--json, exit codes, presets, v0.1 compatibility)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from PIL import Image

from simplewatermark import __version__
from simplewatermark.cli import main


def _make_img(path: Path, size: tuple[int, int] = (120, 80), mode: str = "RGB") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    color = (10, 20, 30, 180) if mode == "RGBA" else (10, 20, 30)
    Image.new(mode, size, color).save(path)
    return path


def test_cli_version_and_help(capsys):
    code = main(["--version"])
    assert code == 0
    assert f"simplewatermark {__version__}" in capsys.readouterr().out

    code_help = main(["--help"])
    assert code_help == 0
    help_text = capsys.readouterr().out
    assert "Examples:" in help_text
    assert "PROOF" in help_text
    assert "Made with AI" in help_text


def test_cli_module_execution():
    proc = subprocess.run(
        [sys.executable, "-m", "simplewatermark", "--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert __version__ in proc.stdout


def test_cli_json_output_and_summary_only(tmp_path, capsys):
    src = tmp_path / "imgs"
    _make_img(src / "1.jpg")
    _make_img(src / "2.jpg")
    (src / "3_broken.jpg").write_bytes(b"corrupt")
    out_dir = tmp_path / "out"

    code = main([
        str(src),
        "--text",
        "Test",
        "--output-dir",
        str(out_dir),
        "--json",
    ])
    assert code == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema_version"] == 1
    assert payload["tool"] == "simplewatermark"
    assert payload["version"] == __version__
    assert payload["dry_run"] is False
    assert payload["summary"] == {"total": 3, "ok": 2, "skipped": 0, "error": 1}
    assert payload["output"] == {"dir": str(out_dir), "zip": None}
    assert len(payload["items"]) == 3

    out_summary_dir = tmp_path / "out_summary"
    code2 = main([
        str(src),
        "--text",
        "Test",
        "--output-dir",
        str(out_summary_dir),
        "--json-summary-only",
    ])
    assert code2 == 1
    payload2 = json.loads(capsys.readouterr().out)
    assert payload2["summary"] == {"total": 3, "ok": 2, "skipped": 0, "error": 1}
    assert len(payload2["items"]) == 1
    assert payload2["items"][0]["status"] == "error"


def test_cli_exit_codes_for_errors_and_no_inputs(tmp_path, capsys):
    # Invalid arguments (missing --text/--logo/--preset) with --json -> exit 2 + JSON error
    img = _make_img(tmp_path / "a.jpg")
    code = main([str(img), "--json"])
    assert code == 2
    err = json.loads(capsys.readouterr().out)
    assert err["error"]["code"] == "invalid_arguments"

    # Unknown argparse flag with --json -> exit 2 + JSON error
    code_bad_flag = main([str(img), "--does-not-exist", "--json"])
    assert code_bad_flag == 2
    err_flag = json.loads(capsys.readouterr().out)
    assert err_flag["error"]["code"] == "invalid_arguments"

    # Invalid color -> exit 2 + invalid_color
    code_color = main([str(img), "--text", "Hi", "--text-color", "nope", "--json"])
    assert code_color == 2
    err_color = json.loads(capsys.readouterr().out)
    assert err_color["error"]["code"] == "invalid_color"

    # Invalid template -> exit 2 + invalid_template
    code_tpl = main([str(img), "--text", "{unknown}", "--json"])
    assert code_tpl == 2
    err_tpl = json.loads(capsys.readouterr().out)
    assert err_tpl["error"]["code"] == "invalid_template"

    # Missing logo -> exit 2 + logo_not_found
    code_logo = main([str(img), "--logo", str(tmp_path / "no_logo.png"), "--json"])
    assert code_logo == 2
    err_logo = json.loads(capsys.readouterr().out)
    assert err_logo["error"]["code"] == "logo_not_found"

    # Empty folder -> exit 3 + no_inputs
    empty = tmp_path / "empty"
    empty.mkdir()
    code_empty = main([str(empty), "--text", "Hi", "--json"])
    assert code_empty == 3
    err_empty = json.loads(capsys.readouterr().out)
    assert err_empty["error"]["code"] == "no_inputs"

    # Explicit missing literal file -> exit 1 with per-item error
    code_missing = main([str(tmp_path / "ghost.jpg"), "--text", "Hi", "--json"])
    assert code_missing == 1
    payload_missing = json.loads(capsys.readouterr().out)
    assert payload_missing["items"][0]["code"] == "file_not_found"


def test_cli_preset_init_show_and_override(tmp_path, capsys):
    logo = _make_img(tmp_path / "brand.png", size=(40, 20), mode="RGBA")
    preset_file = tmp_path / ".watermark.json"

    code_init = main([
        "preset",
        "init",
        str(preset_file),
        "--logo",
        str(logo),
        "--scale",
        "0.2",
        "--scale-basis",
        "longest",
        "--format",
        "webp",
        "--json",
    ])
    assert code_init == 0
    assert json.loads(capsys.readouterr().out)["status"] == "ok"

    code_show = main(["preset", "show", str(preset_file)])
    assert code_show == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown["watermark"]["mode"] == "logo"
    assert shown["watermark"]["scale_basis"] == "longest"
    assert shown["output"]["format"] == "webp"

    photo = _make_img(tmp_path / "prod.jpg")
    out_png = tmp_path / "prod_override.png"
    code_run = main([
        str(photo),
        "--preset",
        str(preset_file),
        "--format",
        "png",
        "-o",
        str(out_png),
        "--json",
    ])
    assert code_run == 0
    run_res = json.loads(capsys.readouterr().out)
    assert run_res["summary"]["ok"] == 1
    assert out_png.is_file()
    assert Image.open(out_png).format == "PNG"


def test_cli_v01_flags_backward_compatibility(tmp_path, capsys):
    photo = _make_img(tmp_path / "photo.png", size=(100, 60), mode="RGBA")
    logo = _make_img(tmp_path / "logo.png", size=(20, 20), mode="RGBA")
    out_text = tmp_path / "out_text.png"
    out_logo = tmp_path / "out_logo.png"

    assert (
        main([
            str(photo),
            "--text",
            "demo",
            "--position",
            "center",
            "--opacity",
            "100",
            "--text-color",
            "#FFCC00",
            "--strong-shadow",
            "--rotate",
            "90",
            "-o",
            str(out_text),
        ])
        == 0
    )
    capsys.readouterr()
    text_img = Image.open(out_text)
    assert text_img.size == (60, 100)
    assert text_img.mode == "RGBA"

    assert (
        main([
            str(photo),
            "--logo",
            str(logo),
            "--opacity-pct",
            "60",
            "--scale",
            "0.25",
            "--logo-scale-basis",
            "longest",
            "--logo-sharpen",
            "-o",
            str(out_logo),
        ])
        == 0
    )
    capsys.readouterr()
    assert out_logo.is_file()
