"""Command-line interface for SimpleWatermark (human and AI-agent friendly)."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any, NoReturn

from . import __version__
from .batch import BatchResult, process_batch
from .config import (
    OutputConfig,
    WatermarkConfig,
    load_preset,
    merge_configs,
    save_preset,
)
from .errors import ErrorCode, WatermarkError, WatermarkValueError

SCHEMA_VERSION = 1

_HELP_EPILOG = """Examples:
  # Online store product photos (resize, logo, WebP, strip GPS/EXIF)
  simplewatermark products/ --logo brand.png --scale 0.18 --scale-basis longest \\
    --max-side 1600 --format webp --output-dir products_wm/ --json

  # Photographer client proofs (diagonal tiled text into a ZIP)
  simplewatermark wedding/ --text "PROOF" --tile --tile-angle 30 --text-scale 0.08 \\
    --opacity-pct 25 --max-side 2048 --zip wedding_proofs.zip --json

  # Photographer final delivery (keep camera EXIF & copyright, strip GPS)
  simplewatermark wedding/final/ --logo sig.png --scale 0.12 --scale-basis longest \\
    --quality 95 --metadata keep --copyright "© 2026 Ana Photo" --output-dir delivery/

  # Label an AI-generated image
  simplewatermark hero.png --text "Made with AI" --position bottom-left --text-scale 0.025

  # Protect an ID document with a date template
  simplewatermark id.jpg --text "Only for Pérez Realty – {date}" --tile --opacity-pct 35

  # Create and reuse a brand preset
  simplewatermark preset init .watermark.json --logo brand.png --scale 0.18 --scale-basis longest
  simplewatermark products/ --preset .watermark.json --dry-run --json
"""


class _CLIArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that raises WatermarkValueError instead of exiting directly."""

    def error(self, message: str) -> NoReturn:
        raise WatermarkValueError(ErrorCode.INVALID_ARGUMENTS, message)


def _add_watermark_and_output_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--text",
        help="Watermark text (supports {date}, {datetime}, {filename}, {index}).",
    )
    parser.add_argument("--logo", type=Path, help="Path to logo image file.")
    parser.add_argument(
        "--position",
        choices=["top-left", "top-right", "bottom-left", "bottom-right", "center"],
        default=None,
        help="Watermark placement for single-stamp mode (default: bottom-right).",
    )
    parser.add_argument(
        "--opacity",
        type=int,
        default=None,
        help="Watermark opacity 0-255 (default: 150).",
    )
    parser.add_argument(
        "--opacity-pct",
        type=int,
        default=None,
        help="Watermark opacity percentage 0-100 (alternative to --opacity).",
    )
    parser.add_argument(
        "--margin",
        type=int,
        default=None,
        help="Edge margin in pixels (default: 20).",
    )
    parser.add_argument(
        "--margin-pct",
        type=float,
        default=None,
        help="Edge margin as percentage of shortest side (0-50).",
    )
    parser.add_argument("--font", type=Path, default=None, help="Path to custom .ttf/.otf font.")
    parser.add_argument(
        "--font-size",
        type=int,
        default=None,
        help="Fixed text size in pixels (overrides --text-scale).",
    )
    parser.add_argument(
        "--text-scale",
        type=float,
        default=None,
        help="Text size relative to shortest side, e.g. 0.04 (default: 0.04).",
    )
    parser.add_argument(
        "--text-color",
        type=str,
        default=None,
        help="Text color as #RRGGBB or r,g,b (default: #FFFFFF).",
    )
    parser.add_argument(
        "--strong-shadow",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Add stronger shadow around text for contrast.",
    )
    parser.add_argument(
        "--date-format",
        type=str,
        default=None,
        help="strftime format for {date} template variable (default: %%Y-%%m-%%d).",
    )
    parser.add_argument(
        "--scale",
        type=float,
        default=None,
        help="Logo scale relative to image basis (default: 0.25).",
    )
    parser.add_argument(
        "--logo-scale-basis",
        "--scale-basis",
        dest="scale_basis",
        choices=["width", "longest"],
        default=None,
        help="Logo sizing basis: 'width' (default) or 'longest' side.",
    )
    parser.add_argument(
        "--logo-sharpen",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Apply a light sharpen filter to the scaled logo.",
    )
    parser.add_argument(
        "--tile",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Repeat the watermark diagonally across the entire image.",
    )
    parser.add_argument(
        "--tile-angle",
        type=float,
        default=None,
        help="Rotation angle in degrees for --tile mode (default: 30).",
    )
    parser.add_argument(
        "--tile-spacing",
        type=float,
        default=None,
        help="Tile grid spacing multiplier (default: 1.0).",
    )
    parser.add_argument(
        "--rotate",
        type=int,
        default=None,
        help="Rotate base image clockwise in degrees (multiples of 90 recommended).",
    )

    parser.add_argument(
        "--format",
        choices=["same", "jpg", "png", "webp"],
        default=None,
        help="Output format (default: same as input).",
    )
    parser.add_argument(
        "--quality",
        type=int,
        default=None,
        help="JPEG/WEBP quality 1-100 (default: 90).",
    )
    parser.add_argument(
        "--max-side",
        type=int,
        default=None,
        help="Downscale longest side to at most this many pixels before watermarking.",
    )
    parser.add_argument(
        "--max-pixels",
        type=int,
        default=None,
        help="Override Pillow max pixel limit (for very high-res photos).",
    )
    parser.add_argument(
        "--background",
        type=str,
        default=None,
        help="Background color when flattening alpha, e.g. for JPEG (default: #FFFFFF).",
    )
    parser.add_argument(
        "--preserve-alpha",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Preserve transparency for PNG/WEBP/TIFF outputs (default: enabled).",
    )
    parser.add_argument(
        "--metadata",
        choices=["strip", "keep"],
        default=None,
        help=(
            "EXIF policy: 'strip' (default, removes GPS/camera) "
            "or 'keep' (strips GPS by default)."
        ),
    )
    parser.add_argument(
        "--keep-gps",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Keep GPS EXIF tags when --metadata keep is set (default: stripped).",
    )
    parser.add_argument(
        "--copyright",
        type=str,
        default=None,
        help="Write EXIF Copyright and Artist tags to outputs.",
    )
    parser.add_argument(
        "--suffix",
        type=str,
        default=None,
        help="Filename suffix before extension when saving outputs (default: _wm).",
    )
    parser.add_argument(
        "--on-exists",
        choices=["error", "skip", "overwrite"],
        default=None,
        help="Collision policy when output file exists (default: error).",
    )


def _extract_overrides(args: argparse.Namespace) -> tuple[dict[str, Any], dict[str, Any]]:
    if args.opacity is not None and args.opacity_pct is not None:
        raise WatermarkValueError(
            ErrorCode.INVALID_ARGUMENTS,
            "Specify either --opacity or --opacity-pct, not both.",
        )
    if args.margin is not None and args.margin_pct is not None:
        raise WatermarkValueError(
            ErrorCode.INVALID_ARGUMENTS,
            "Specify either --margin or --margin-pct, not both.",
        )
    if args.font_size is not None and args.text_scale is not None:
        raise WatermarkValueError(
            ErrorCode.INVALID_ARGUMENTS,
            "Specify either --font-size or --text-scale, not both.",
        )

    opacity: int | None = args.opacity
    if opacity is not None and not (0 <= opacity <= 255):
        raise WatermarkValueError(
            ErrorCode.INVALID_ARGUMENTS,
            "--opacity must be between 0 and 255.",
        )
    if args.opacity_pct is not None:
        if not (0 <= args.opacity_pct <= 100):
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                "--opacity-pct must be between 0 and 100.",
            )
        opacity = int(round((args.opacity_pct / 100.0) * 255))

    wm_overrides: dict[str, Any] = {
        "text": args.text,
        "logo": args.logo,
        "position": args.position,
        "opacity": opacity,
        "margin": args.margin,
        "margin_pct": args.margin_pct,
        "font": args.font,
        "font_size": args.font_size,
        "text_scale": args.text_scale,
        "color": args.text_color,
        "strong_shadow": args.strong_shadow,
        "date_format": args.date_format,
        "scale": args.scale,
        "scale_basis": args.scale_basis,
        "sharpen": args.logo_sharpen,
        "tile": args.tile,
        "tile_angle": args.tile_angle,
        "tile_spacing": args.tile_spacing,
        "rotate": args.rotate,
    }
    out_overrides: dict[str, Any] = {
        "format": args.format,
        "quality": args.quality,
        "max_side": args.max_side,
        "max_pixels": args.max_pixels,
        "background": args.background,
        "preserve_alpha": args.preserve_alpha,
        "metadata": args.metadata,
        "keep_gps": args.keep_gps,
        "copyright": args.copyright,
        "suffix": args.suffix,
        "on_exists": args.on_exists,
    }
    return wm_overrides, out_overrides


def _build_main_parser() -> _CLIArgumentParser:
    parser = _CLIArgumentParser(
        prog="simplewatermark",
        description=(
            "Fast, local watermarking for photos — "
            "online stores, photographers, and AI agents."
        ),
        epilog=_HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"simplewatermark {__version__}",
    )
    parser.add_argument(
        "inputs",
        nargs="*",
        help="Input image files, directories, or glob patterns.",
    )
    parser.add_argument(
        "--preset",
        type=Path,
        default=None,
        help="Load defaults from a JSON preset file (CLI flags override preset values).",
    )
    _add_watermark_and_output_args(parser)

    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Output file path (single input image only).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Directory to write watermarked images into (preserves subfolders).",
    )
    parser.add_argument(
        "--zip",
        dest="zip_path",
        type=Path,
        default=None,
        help="Write all watermarked images into a ZIP archive.",
    )
    parser.add_argument(
        "--recursive",
        action="store_true",
        help="Recursively scan input directories for images.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate processing and report planned outputs without writing files.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON output to stdout.",
    )
    parser.add_argument(
        "--json-summary-only",
        action="store_true",
        help="Emit JSON with summary counts and failed items only (for very large batches).",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress human-readable stdout summary.",
    )
    return parser


def _build_preset_parser() -> _CLIArgumentParser:
    parser = _CLIArgumentParser(
        prog="simplewatermark preset",
        description="Create or inspect SimpleWatermark JSON preset files.",
    )
    sub = parser.add_subparsers(dest="preset_cmd")

    init_p = sub.add_parser("init", help="Create a JSON preset file.")
    init_p.add_argument("path", type=Path, help="Output preset JSON path (e.g. .watermark.json).")
    _add_watermark_and_output_args(init_p)
    init_p.add_argument("--json", action="store_true", help="Emit JSON output to stdout.")
    init_p.add_argument("--quiet", action="store_true", help="Suppress stdout message.")

    show_p = sub.add_parser("show", help="Load and print a resolved JSON preset.")
    show_p.add_argument("path", type=Path, help="Preset JSON path to inspect.")
    show_p.add_argument("--json", action="store_true", help="Emit JSON output (default).")
    return parser


def _serialize_config_dict(obj: WatermarkConfig | OutputConfig) -> dict[str, Any]:
    raw = asdict(obj)
    out: dict[str, Any] = {}
    for k, v in raw.items():
        if v is None:
            continue
        out[k] = str(v) if isinstance(v, Path) else v
    return out


def _batch_result_to_json(res: BatchResult) -> str:
    payload = {
        "schema_version": SCHEMA_VERSION,
        "tool": "simplewatermark",
        "version": __version__,
        "dry_run": res.dry_run,
        "summary": {
            "total": res.total,
            "ok": res.ok,
            "skipped": res.skipped,
            "error": res.error,
        },
        "output": {
            "dir": res.output_dir,
            "zip": res.zip_path,
        },
        "items": [item.to_dict() for item in res.items],
    }
    return json.dumps(payload, indent=2)


def _error_to_json(code: str, message: str) -> str:
    payload = {
        "schema_version": SCHEMA_VERSION,
        "tool": "simplewatermark",
        "version": __version__,
        "error": {
            "code": code,
            "message": message,
        },
    }
    return json.dumps(payload, indent=2)


def _get_value_options(parser: argparse.ArgumentParser) -> frozenset[str]:
    opts: set[str] = set()
    for action in parser._actions:
        if action.option_strings and action.nargs != 0:
            opts.update(action.option_strings)
    return frozenset(opts)


def _has_json_flag(argv: list[str], value_options: frozenset[str]) -> bool:
    """Scan argv up to '--' for --json/--json-summary-only, skipping option values."""
    i = 0
    while i < len(argv):
        tok = argv[i]
        if tok == "--":
            break
        if tok in {"--json", "--json-summary-only"}:
            return True
        if tok in value_options:
            i += 2
            continue
        i += 1
    return False


def _extract_preset_dispatch(raw_argv: list[str]) -> tuple[list[str], bool] | None:
    """Detect preset subcommand invocations, supporting leading --json/--quiet flags.

    Returns (preset_argv, is_show) or None if raw_argv should route to _run_watermark.
    Preserves literal files/directories named 'preset' (e.g. 'preset --text Hi').
    """
    global_preset_flags = {"--json", "--quiet"}
    preset_subcmds = {"init", "show", "-h", "--help"}

    idx = 0
    while idx < len(raw_argv) and raw_argv[idx] in global_preset_flags:
        idx += 1

    if idx >= len(raw_argv) or raw_argv[idx] != "preset":
        return None

    leading = raw_argv[:idx]
    rest = raw_argv[idx + 1 :]

    j = 0
    while j < len(rest) and rest[j] in global_preset_flags:
        j += 1

    hoisted = leading + rest[:j]
    sub_argv = rest[j:]

    if not sub_argv:
        return hoisted, False

    if sub_argv[0] not in preset_subcmds:
        return None

    if sub_argv[0] in {"-h", "--help"}:
        return sub_argv, False

    is_show = sub_argv[0] == "show"
    return [sub_argv[0], *hoisted, *sub_argv[1:]], is_show


def _run_preset(argv: list[str], *, json_requested: bool = False) -> int:
    parser = _build_preset_parser()
    if not argv or all(tok in {"--json", "--quiet"} for tok in argv):
        if json_requested:
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                "Specify a preset subcommand: 'init' or 'show'.",
            )
        parser.print_help()
        return 2

    args = parser.parse_args(argv)
    if args.preset_cmd is None:
        if json_requested:
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                "Specify a preset subcommand: 'init' or 'show'.",
            )
        parser.print_help()
        return 2

    if args.preset_cmd == "init":
        wm_overrides, out_overrides = _extract_overrides(args)
        if wm_overrides.get("text") is None and wm_overrides.get("logo") is None:
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                "Specify --text or --logo.",
            )
        wm_cfg, out_cfg = merge_configs(None, wm_overrides, out_overrides)
        save_preset(args.path, wm_cfg, out_cfg)
        if args.json:
            print(
                json.dumps(
                    {
                        "schema_version": SCHEMA_VERSION,
                        "tool": "simplewatermark",
                        "version": __version__,
                        "status": "ok",
                        "preset": str(args.path),
                    },
                    indent=2,
                )
            )
        elif not args.quiet:
            print(f"Preset saved to: {args.path}")
        return 0

    preset = load_preset(args.path)
    print(
        json.dumps(
            {
                "version": preset.version,
                "watermark": _serialize_config_dict(preset.watermark),
                "output": _serialize_config_dict(preset.output),
            },
            indent=2,
        )
    )
    return 0


def _run_watermark(argv: list[str]) -> int:
    parser = _build_main_parser()
    args = parser.parse_args(argv)

    if not args.inputs:
        raise WatermarkValueError(
            ErrorCode.INVALID_ARGUMENTS,
            "Provide at least one input image, directory, or glob pattern.",
        )

    preset = load_preset(args.preset) if args.preset is not None else None
    wm_overrides, out_overrides = _extract_overrides(args)
    wm_cfg, out_cfg = merge_configs(preset, wm_overrides, out_overrides)

    summary_only = bool(args.json_summary_only)
    json_mode = bool(args.json or summary_only)

    result = process_batch(
        args.inputs,
        wm_cfg,
        out_cfg,
        output_file=args.output,
        output_dir=args.output_dir,
        zip_path=args.zip_path,
        recursive=bool(args.recursive),
        dry_run=bool(args.dry_run),
        summary_only=summary_only,
    )

    if json_mode:
        print(_batch_result_to_json(result))
    else:
        if not args.quiet:
            prefix = "[dry-run] " if result.dry_run else ""
            print(
                f"{prefix}Processed {result.total} image(s): "
                f"{result.ok} ok, {result.skipped} skipped, {result.error} error(s)."
            )
            if result.zip_path:
                print(f"ZIP: {result.zip_path}")
            elif result.ok == 1 and result.total == 1 and result.items:
                print(f"Output: {result.items[0].output}")
            elif result.output_dir:
                print(f"Output dir: {result.output_dir}")
        for item in result.items:
            if item.status == "error":
                print(
                    f"Error [{item.code}] {item.input}: {item.message}",
                    file=sys.stderr,
                )

    return 1 if result.error > 0 else 0


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint returning exit code 0, 1, 2, or 3."""
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    value_options = _get_value_options(_build_main_parser())
    json_requested = _has_json_flag(raw_argv, value_options)
    preset_dispatch = _extract_preset_dispatch(raw_argv)
    if preset_dispatch is not None and preset_dispatch[1]:
        json_requested = True

    try:
        if preset_dispatch is not None:
            return _run_preset(preset_dispatch[0], json_requested=json_requested)
        return _run_watermark(raw_argv)
    except SystemExit as exc:
        if isinstance(exc.code, int):
            return int(exc.code)
        return 0 if exc.code is None else 1
    except WatermarkError as exc:
        if json_requested:
            print(_error_to_json(exc.code, exc.message))
        else:
            print(f"Error [{exc.code}]: {exc.message}", file=sys.stderr)
        return 3 if exc.code == ErrorCode.NO_INPUTS.value else 2
