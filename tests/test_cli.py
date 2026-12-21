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
    with Image.open(out_png) as out_img:
        assert out_img.format == "PNG"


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
    with Image.open(out_text) as text_img:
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


def test_cli_preset_dispatch_and_json_errors(tmp_path, capsys, monkeypatch):
    preset_file = tmp_path / "brand.json"

    # Leading --json before `preset init`
    code_init = main(["--json", "preset", "init", str(preset_file), "--text", "Brand"])
    assert code_init == 0
    assert json.loads(capsys.readouterr().out)["status"] == "ok"

    # Leading --json before `preset show`
    code_show = main(["--json", "preset", "show", str(preset_file)])
    assert code_show == 0
    assert json.loads(capsys.readouterr().out)["watermark"]["text"] == "Brand"

    # `preset show` on missing file emits JSON error even without --json
    code_missing = main(["preset", "show", str(tmp_path / "missing.json")])
    assert code_missing == 2
    err_missing = json.loads(capsys.readouterr().out)
    assert err_missing["error"]["code"] == "file_not_found"

    # `preset --json` dispatches to preset and returns JSON error
    code_no_sub = main(["preset", "--json"])
    assert code_no_sub == 2
    err_no_sub = json.loads(capsys.readouterr().out)
    assert err_no_sub["error"]["code"] == "invalid_arguments"

    # `preset init` without --text/--logo gives a tailored error message
    code_no_mode = main(["preset", "init", str(tmp_path / "bad.json"), "--json"])
    assert code_no_mode == 2
    err_no_mode = json.loads(capsys.readouterr().out)
    assert err_no_mode["error"]["code"] == "invalid_arguments"
    assert err_no_mode["error"]["message"] == "Specify --text or --logo."

    # `--text --json` must NOT falsely trigger JSON error mode
    code_false_json = main([
        str(tmp_path / "nope.jpg"),
        "--text",
        "--json",
        "--opacity",
        "999",
    ])
    assert code_false_json == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Error [invalid_arguments]:" in captured.err

    # Positional `--json` after `--` must NOT trigger JSON error mode
    code_after_dash = main(["--opacity", "999", "--", "--json"])
    assert code_after_dash == 2
    captured_dash = capsys.readouterr()
    assert captured_dash.out == ""
    assert "Error [invalid_arguments]:" in captured_dash.err

    # Literal relative directory named "preset" still works as a watermark input
    preset_dir = tmp_path / "preset"
    _make_img(preset_dir / "img.jpg")
    out_dir = tmp_path / "out_preset_dir"
    monkeypatch.chdir(tmp_path)
    code_lit = main([
        "preset",
        "--text",
        "Hi",
        "--output-dir",
        str(out_dir),
        "--json",
    ])
    assert code_lit == 0
    assert json.loads(capsys.readouterr().out)["summary"]["ok"] == 1


def test_cli_margin_pct_conflicts_and_negation_flags(tmp_path, capsys):
    img = _make_img(tmp_path / "photo.png", size=(100, 100), mode="RGBA")
    out_file = tmp_path / "out.png"

    # Valid --margin-pct
    code_ok = main([str(img), "--text", "Hi", "--margin-pct", "5", "-o", str(out_file), "--json"])
    assert code_ok == 0
    assert json.loads(capsys.readouterr().out)["summary"]["ok"] == 1

    # Conflict --margin + --margin-pct
    code_conflict = main([
        str(img),
        "--text",
        "Hi",
        "--margin",
        "10",
        "--margin-pct",
        "5",
        "--json",
    ])
    assert code_conflict == 2
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "invalid_arguments"

    # Out-of-bounds --margin-pct
    code_bounds = main([str(img), "--text", "Hi", "--margin-pct", "60", "--json"])
    assert code_bounds == 2
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "invalid_arguments"

    # Negation flags --no-* override preset true values
    preset_file = tmp_path / "flags.json"
    assert (
        main([
            "preset",
            "init",
            str(preset_file),
            "--text",
            "Hi",
            "--tile",
            "--strong-shadow",
            "--logo-sharpen",
            "--preserve-alpha",
            "--metadata",
            "keep",
            "--keep-gps",
        ])
        == 0
    )
    capsys.readouterr()

    out_neg = tmp_path / "neg.png"
    code_neg = main([
        str(img),
        "--preset",
        str(preset_file),
        "--no-tile",
        "--no-strong-shadow",
        "--no-logo-sharpen",
        "--no-preserve-alpha",
        "--no-keep-gps",
        "-o",
        str(out_neg),
        "--json",
    ])
    assert code_neg == 0
    assert json.loads(capsys.readouterr().out)["summary"]["ok"] == 1
    with Image.open(out_neg) as neg_img:
        assert neg_img.mode == "RGB"


def test_cli_quiet_keeps_stderr_and_single_image_zip_human_output(tmp_path, capsys):
    broken = tmp_path / "broken.jpg"
    broken.write_bytes(b"corrupt")

    code_q = main([str(broken), "--text", "Hi", "--quiet"])
    assert code_q == 1
    captured_q = capsys.readouterr()
    assert captured_q.out == ""
    assert "Error [cannot_open_image]" in captured_q.err

    # 1-image --zip in human mode displays ZIP path
    good = _make_img(tmp_path / "single.jpg")
    zip_out = tmp_path / "single.zip"
    code_z = main([str(good), "--text", "Hi", "--zip", str(zip_out)])
    assert code_z == 0
    captured_z = capsys.readouterr()
    assert f"ZIP: {zip_out}" in captured_z.out
    assert "Output:" not in captured_z.out


def test_cli_system_exit_non_int_code(monkeypatch):
    def _boom(_argv):
        raise SystemExit("fatal string")

    monkeypatch.setattr("simplewatermark.cli._run_watermark", _boom)
    assert main(["a.jpg"]) == 1

    def _none(_argv):
        raise SystemExit(None)

    monkeypatch.setattr("simplewatermark.cli._run_watermark", _none)
    assert main(["a.jpg"]) == 0
