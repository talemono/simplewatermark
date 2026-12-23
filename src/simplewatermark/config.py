"""Configuration dataclasses, color parsing, and JSON preset management."""

from __future__ import annotations

import json
import math
import os
import re
import string
from dataclasses import asdict, dataclass, fields
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from .errors import ErrorCode, WatermarkError, WatermarkValueError

VALID_POSITIONS = frozenset(
    {"top-left", "top-right", "bottom-left", "bottom-right", "center"}
)
VALID_SCALE_BASES = frozenset({"width", "longest"})
VALID_FORMATS = frozenset({"same", "jpg", "png", "webp"})
VALID_METADATA_MODES = frozenset({"strip", "keep"})
VALID_ON_EXISTS = frozenset({"error", "skip", "overwrite"})
PRESET_VERSION = 1

ALLOWED_TEMPLATE_VARS = frozenset({"date", "datetime", "filename", "index"})
_MAX_FORMAT_SPEC_LEN = 32
_MAX_FORMAT_SPEC_NUM = 1000


def _is_real_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_real_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _parse_template_segments(
    text: str,
) -> list[tuple[str, str | None, str | None, str | None]]:
    """Parse and structurally validate template placeholders and format specs."""
    if not isinstance(text, str):
        raise WatermarkValueError(
            ErrorCode.INVALID_TEMPLATE,
            "Template text must be a string.",
        )

    formatter = string.Formatter()
    try:
        parsed = list(formatter.parse(text))
    except ValueError as exc:
        raise WatermarkValueError(
            ErrorCode.INVALID_TEMPLATE,
            f"Malformed template placeholder in text: {exc}",
        ) from exc

    for _, field_name, format_spec, conversion in parsed:
        if field_name is None:
            continue
        if field_name == "":
            raise WatermarkValueError(
                ErrorCode.INVALID_TEMPLATE,
                "Positional template placeholders '{}' are not supported.",
            )
        if "." in field_name or "[" in field_name:
            raise WatermarkValueError(
                ErrorCode.INVALID_TEMPLATE,
                f"Attribute or index access is not allowed in placeholder: {field_name!r}",
            )
        if field_name not in ALLOWED_TEMPLATE_VARS:
            allowed = ", ".join(sorted(ALLOWED_TEMPLATE_VARS))
            raise WatermarkValueError(
                ErrorCode.INVALID_TEMPLATE,
                f"Unknown template placeholder '{{{field_name}}}'. Allowed: {allowed}.",
            )
        if conversion is not None:
            raise WatermarkValueError(
                ErrorCode.INVALID_TEMPLATE,
                f"Template conversions (!{conversion}) are not allowed.",
            )
        spec = format_spec or ""
        if "{" in spec or "}" in spec:
            raise WatermarkValueError(
                ErrorCode.INVALID_TEMPLATE,
                "Nested placeholders in format specifications are not allowed.",
            )
        if len(spec) > _MAX_FORMAT_SPEC_LEN:
            raise WatermarkValueError(
                ErrorCode.INVALID_TEMPLATE,
                f"Template format specification exceeds maximum length ({_MAX_FORMAT_SPEC_LEN}).",
            )
        for digits in re.findall(r"\d+", spec):
            if int(digits) > _MAX_FORMAT_SPEC_NUM:
                raise WatermarkValueError(
                    ErrorCode.INVALID_TEMPLATE,
                    (
                        "Template format width/precision exceeds maximum allowed "
                        f"({_MAX_FORMAT_SPEC_NUM})."
                    ),
                )

    return parsed


def validate_template(text: str, date_format: str = "%Y-%m-%d") -> None:
    """Validate watermark template placeholders, format specs, and date format."""
    parsed = _parse_template_segments(text)

    if not isinstance(date_format, str) or not date_format:
        raise WatermarkValueError(
            ErrorCode.INVALID_TEMPLATE,
            "Date format must be a non-empty string.",
        )
    try:
        sample_date = datetime(2026, 1, 1, 0, 0).strftime(date_format)
    except ValueError as exc:
        raise WatermarkValueError(
            ErrorCode.INVALID_TEMPLATE,
            f"Invalid date format '{date_format}': {exc}",
        ) from exc

    sample_values: dict[str, Any] = {
        "date": sample_date,
        "datetime": "2026-01-01 00:00",
        "filename": "sample.jpg",
        "index": 1,
    }
    for _, field_name, format_spec, _ in parsed:
        if field_name is None:
            continue
        try:
            format(sample_values[field_name], format_spec or "")
        except ValueError as exc:
            raise WatermarkValueError(
                ErrorCode.INVALID_TEMPLATE,
                f"Failed to format template text: {exc}",
            ) from exc


def parse_color(color: str) -> tuple[int, int, int]:
    """Parse '#RRGGBB' or 'r,g,b' into an (r, g, b) tuple."""
    if not isinstance(color, str):
        raise WatermarkValueError(
            ErrorCode.INVALID_COLOR,
            "Color must be a string (#RRGGBB or r,g,b).",
        )

    c = color.strip()
    if not c:
        raise WatermarkValueError(ErrorCode.INVALID_COLOR, "Color cannot be empty.")

    if c.startswith("#"):
        hex_part = c[1:]
        if len(hex_part) != 6 or not all(ch in string.hexdigits for ch in hex_part):
            raise WatermarkValueError(
                ErrorCode.INVALID_COLOR,
                "Invalid hex color (expected #RRGGBB).",
            )
        r = int(hex_part[0:2], 16)
        g = int(hex_part[2:4], 16)
        b = int(hex_part[4:6], 16)
        return r, g, b

    parts = [p.strip() for p in c.split(",")]
    if len(parts) != 3:
        raise WatermarkValueError(
            ErrorCode.INVALID_COLOR,
            "Invalid color format (expected #RRGGBB or r,g,b).",
        )
    try:
        r, g, b = int(parts[0]), int(parts[1]), int(parts[2])
    except ValueError as exc:
        raise WatermarkValueError(
            ErrorCode.INVALID_COLOR,
            "Invalid RGB color values (expected integers 0-255).",
        ) from exc

    for v in (r, g, b):
        if v < 0 or v > 255:
            raise WatermarkValueError(
                ErrorCode.INVALID_COLOR,
                "RGB values must be between 0 and 255.",
            )
    return r, g, b


def luminance(rgb: tuple[int, int, int]) -> float:
    """Calculate relative luminance for contrast selection."""
    r, g, b = rgb
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


@dataclass
class WatermarkConfig:
    """Watermark appearance and placement configuration."""

    mode: Literal["text", "logo"]
    text: str | None = None
    logo: Path | None = None
    position: Literal[
        "top-left", "top-right", "bottom-left", "bottom-right", "center"
    ] = "bottom-right"
    opacity: int = 150
    margin: int = 20
    margin_pct: float | None = None
    font: Path | None = None
    font_size: int | None = None
    text_scale: float | None = 0.04
    color: str = "#FFFFFF"
    strong_shadow: bool = False
    date_format: str = "%Y-%m-%d"
    scale: float = 0.25
    scale_basis: Literal["width", "longest"] = "width"
    sharpen: bool = False
    tile: bool = False
    tile_angle: float = 30.0
    tile_spacing: float = 1.0
    rotate: int = 0

    def __post_init__(self) -> None:
        if isinstance(self.logo, str) and self.logo.strip():
            self.logo = Path(self.logo)
        if isinstance(self.font, str) and self.font.strip():
            self.font = Path(self.font)

    def validate(self) -> None:
        if self.mode not in {"text", "logo"}:
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                f"Invalid watermark mode: {self.mode!r}. Expected 'text' or 'logo'.",
            )
        if self.logo is not None:
            if isinstance(self.logo, str):
                if self.logo.strip():
                    self.logo = Path(self.logo)
                else:
                    raise WatermarkValueError(
                        ErrorCode.INVALID_ARGUMENTS,
                        "Logo watermark requires a non-empty 'logo' path.",
                    )
            elif not isinstance(self.logo, Path):
                raise WatermarkValueError(
                    ErrorCode.INVALID_ARGUMENTS,
                    "logo must be a Path or string.",
                )
        if self.font is not None:
            if isinstance(self.font, str):
                if self.font.strip():
                    self.font = Path(self.font)
                else:
                    raise WatermarkValueError(
                        ErrorCode.INVALID_ARGUMENTS,
                        "font must be a non-empty Path or string.",
                    )
            elif not isinstance(self.font, Path):
                raise WatermarkValueError(
                    ErrorCode.INVALID_ARGUMENTS,
                    "font must be a Path or string.",
                )
        if self.mode == "text":
            if not isinstance(self.text, str) or not self.text.strip():
                raise WatermarkValueError(
                    ErrorCode.INVALID_ARGUMENTS,
                    "Text watermark requires non-empty 'text'.",
                )
        if self.mode == "logo":
            if self.logo is None or not str(self.logo).strip():
                raise WatermarkValueError(
                    ErrorCode.INVALID_ARGUMENTS,
                    "Logo watermark requires a 'logo' path.",
                )
        if self.position not in VALID_POSITIONS:
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                f"Invalid position: {self.position!r}.",
            )
        if self.scale_basis not in VALID_SCALE_BASES:
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                f"Invalid scale_basis: {self.scale_basis!r}.",
            )
        if not _is_real_int(self.opacity) or not (0 <= self.opacity <= 255):
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                "Opacity must be an integer between 0 and 255.",
            )
        if not _is_real_int(self.margin) or self.margin < 0:
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                "Margin must be a non-negative integer.",
            )
        if self.margin_pct is not None and (
            not _is_real_number(self.margin_pct)
            or not math.isfinite(self.margin_pct)
            or not (0 <= self.margin_pct <= 50)
        ):
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                "margin_pct must be between 0 and 50.",
            )
        if self.font_size is not None and (
            not _is_real_int(self.font_size) or self.font_size < 1
        ):
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                "font_size must be at least 1.",
            )
        if self.text_scale is not None and (
            not _is_real_number(self.text_scale)
            or not math.isfinite(self.text_scale)
            or not (0 < self.text_scale <= 1.0)
        ):
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                "text_scale must be greater than 0 and at most 1.0.",
            )
        if (
            not _is_real_number(self.scale)
            or not math.isfinite(self.scale)
            or self.scale <= 0
        ):
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                "scale must be greater than 0.",
            )
        if not _is_real_number(self.tile_angle) or not math.isfinite(self.tile_angle):
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                "tile_angle must be a finite number.",
            )
        if (
            not _is_real_number(self.tile_spacing)
            or not math.isfinite(self.tile_spacing)
            or self.tile_spacing < 0.1
        ):
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                "tile_spacing must be a finite number >= 0.1.",
            )
        if not _is_real_int(self.rotate):
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                "rotate must be an integer.",
            )
        if not isinstance(self.strong_shadow, bool):
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                "strong_shadow must be a boolean.",
            )
        if not isinstance(self.sharpen, bool):
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                "sharpen must be a boolean.",
            )
        if not isinstance(self.tile, bool):
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                "tile must be a boolean.",
            )
        if not isinstance(self.date_format, str) or not self.date_format:
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                "date_format must be a non-empty string.",
            )
        if self.mode == "text" and self.text is not None:
            validate_template(self.text, self.date_format)
        parse_color(self.color)


@dataclass
class OutputConfig:
    """Output file format, resizing, metadata, and collision settings."""

    format: Literal["same", "jpg", "png", "webp"] = "same"
    quality: int = 90
    max_side: int | None = None
    max_pixels: int | None = None
    preserve_alpha: bool = True
    background: str = "#FFFFFF"
    metadata: Literal["strip", "keep"] = "strip"
    keep_gps: bool = False
    copyright: str | None = None
    suffix: str = "_wm"
    on_exists: Literal["error", "skip", "overwrite"] = "error"

    def validate(self) -> None:
        if self.format not in VALID_FORMATS:
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                f"Invalid output format: {self.format!r}.",
            )
        if not _is_real_int(self.quality) or not (1 <= self.quality <= 100):
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                "quality must be an integer between 1 and 100.",
            )
        if self.max_side is not None and (
            not _is_real_int(self.max_side) or self.max_side < 1
        ):
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                "max_side must be an integer >= 1.",
            )
        if self.max_pixels is not None and (
            not _is_real_int(self.max_pixels) or self.max_pixels < 1
        ):
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                "max_pixels must be an integer >= 1.",
            )
        if not isinstance(self.preserve_alpha, bool):
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                "preserve_alpha must be a boolean.",
            )
        parse_color(self.background)
        if self.metadata not in VALID_METADATA_MODES:
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                f"Invalid metadata mode: {self.metadata!r}. Expected 'strip' or 'keep'.",
            )
        if not isinstance(self.keep_gps, bool):
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                "keep_gps must be a boolean.",
            )
        if self.copyright is not None and not isinstance(self.copyright, str):
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                "copyright must be a string.",
            )
        if not isinstance(self.suffix, str):
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                "suffix must be a string.",
            )
        if any(bad in self.suffix for bad in ("/", "\\", "\x00", "..")):
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                "suffix must not contain path separators ('/', '\\'), null bytes, or '..'.",
            )
        if self.on_exists not in VALID_ON_EXISTS:
            raise WatermarkValueError(
                ErrorCode.INVALID_ARGUMENTS,
                f"Invalid on_exists policy: {self.on_exists!r}.",
            )


@dataclass
class Preset:
    """Loaded JSON preset containing watermark and output configuration."""

    version: int
    watermark: WatermarkConfig
    output: OutputConfig


_WATERMARK_FIELDS = frozenset(f.name for f in fields(WatermarkConfig))
_OUTPUT_FIELDS = frozenset(f.name for f in fields(OutputConfig))

_WM_INT_FIELDS = frozenset({"opacity", "margin", "font_size", "rotate"})
_WM_FLOAT_FIELDS = frozenset({"margin_pct", "text_scale", "scale", "tile_angle", "tile_spacing"})
_WM_BOOL_FIELDS = frozenset({"strong_shadow", "sharpen", "tile"})
_WM_STR_FIELDS = frozenset({"mode", "text", "position", "color", "date_format", "scale_basis"})
_WM_PATH_FIELDS = frozenset({"logo", "font"})

_OUT_INT_FIELDS = frozenset({"quality", "max_side", "max_pixels"})
_OUT_BOOL_FIELDS = frozenset({"preserve_alpha", "keep_gps"})
_OUT_STR_FIELDS = frozenset(
    {"format", "background", "metadata", "copyright", "suffix", "on_exists"}
)


def _resolve_preset_path(raw: Any, base_dir: Path, field_name: str) -> Path | None:
    if raw is None:
        return None
    if not isinstance(raw, str) or not raw.strip():
        raise WatermarkValueError(
            ErrorCode.INVALID_PRESET,
            f"Preset field '{field_name}' must be a non-empty path string.",
        )
    p = Path(raw)
    if p.is_absolute():
        return p
    return (base_dir / p).resolve()


def _coerce_section(
    raw: dict[str, Any],
    allowed_fields: frozenset[str],
    section_name: str,
    *,
    int_fields: frozenset[str],
    float_fields: frozenset[str],
    bool_fields: frozenset[str],
    str_fields: frozenset[str],
    path_fields: frozenset[str],
    base_dir: Path,
) -> dict[str, Any]:
    unknown = set(raw) - allowed_fields
    if unknown:
        raise WatermarkValueError(
            ErrorCode.INVALID_PRESET,
            f"Unknown field(s) in preset '{section_name}': {', '.join(sorted(unknown))}.",
        )
    coerced: dict[str, Any] = {}
    for key, val in raw.items():
        if val is None:
            coerced[key] = None
            continue
        if key in path_fields:
            coerced[key] = _resolve_preset_path(val, base_dir, f"{section_name}.{key}")
        elif key in int_fields:
            if not _is_real_int(val):
                raise WatermarkValueError(
                    ErrorCode.INVALID_PRESET,
                    f"Preset field '{section_name}.{key}' must be an integer.",
                )
            coerced[key] = val
        elif key in float_fields:
            if not _is_real_number(val):
                raise WatermarkValueError(
                    ErrorCode.INVALID_PRESET,
                    f"Preset field '{section_name}.{key}' must be a number.",
                )
            coerced[key] = float(val)
        elif key in bool_fields:
            if not isinstance(val, bool):
                raise WatermarkValueError(
                    ErrorCode.INVALID_PRESET,
                    f"Preset field '{section_name}.{key}' must be a boolean.",
                )
            coerced[key] = val
        elif key in str_fields:
            if not isinstance(val, str):
                raise WatermarkValueError(
                    ErrorCode.INVALID_PRESET,
                    f"Preset field '{section_name}.{key}' must be a string.",
                )
            coerced[key] = val
    return coerced


def load_preset(path: Path | str) -> Preset:
    """Load and validate a versioned JSON preset file."""
    path = Path(path)
    if not path.is_file():
        raise WatermarkError(
            ErrorCode.FILE_NOT_FOUND,
            f"Preset file not found: {path}",
        )
    try:
        raw_text = path.read_text(encoding="utf-8")
        data = json.loads(raw_text)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise WatermarkValueError(
            ErrorCode.INVALID_PRESET,
            f"Failed to parse preset '{path}': {exc}",
        ) from exc

    if not isinstance(data, dict):
        raise WatermarkValueError(
            ErrorCode.INVALID_PRESET,
            "Preset root must be a JSON object.",
        )

    allowed_top = {"version", "watermark", "output"}
    unknown_top = set(data) - allowed_top
    if unknown_top:
        raise WatermarkValueError(
            ErrorCode.INVALID_PRESET,
            f"Unknown top-level preset key(s): {', '.join(sorted(unknown_top))}.",
        )

    version = data.get("version")
    if not _is_real_int(version) or version != PRESET_VERSION:
        raise WatermarkValueError(
            ErrorCode.INVALID_PRESET,
            f"Unsupported preset version: {version!r}. Expected {PRESET_VERSION}.",
        )

    wm_raw = data.get("watermark")
    if not isinstance(wm_raw, dict):
        raise WatermarkValueError(
            ErrorCode.INVALID_PRESET,
            "Preset must contain a 'watermark' object.",
        )
    if "mode" not in wm_raw:
        raise WatermarkValueError(
            ErrorCode.INVALID_PRESET,
            "Preset 'watermark.mode' is required ('text' or 'logo').",
        )

    out_raw = data.get("output", {})
    if not isinstance(out_raw, dict):
        raise WatermarkValueError(
            ErrorCode.INVALID_PRESET,
            "Preset 'output' must be a JSON object.",
        )

    base_dir = path.resolve().parent
    wm_kwargs = _coerce_section(
        wm_raw,
        _WATERMARK_FIELDS,
        "watermark",
        int_fields=_WM_INT_FIELDS,
        float_fields=_WM_FLOAT_FIELDS,
        bool_fields=_WM_BOOL_FIELDS,
        str_fields=_WM_STR_FIELDS,
        path_fields=_WM_PATH_FIELDS,
        base_dir=base_dir,
    )
    if "font_size" in wm_kwargs and wm_kwargs["font_size"] is not None:
        if "text_scale" not in wm_kwargs:
            wm_kwargs["text_scale"] = None

    out_kwargs = _coerce_section(
        out_raw,
        _OUTPUT_FIELDS,
        "output",
        int_fields=_OUT_INT_FIELDS,
        float_fields=frozenset(),
        bool_fields=_OUT_BOOL_FIELDS,
        str_fields=_OUT_STR_FIELDS,
        path_fields=frozenset(),
        base_dir=base_dir,
    )

    try:
        wm_cfg = WatermarkConfig(**wm_kwargs)
        wm_cfg.validate()
        out_cfg = OutputConfig(**out_kwargs)
        out_cfg.validate()
    except WatermarkValueError as exc:
        raise WatermarkValueError(ErrorCode.INVALID_PRESET, exc.message) from exc

    return Preset(version=PRESET_VERSION, watermark=wm_cfg, output=out_cfg)


def _serialize_path(p: Path, base_dir: Path) -> str:
    resolved = p.resolve()
    try:
        rel = os.path.relpath(resolved, base_dir.resolve())
        return Path(rel).as_posix()
    except ValueError:
        return resolved.as_posix()


def _serialize_dataclass(obj: Any, base_dir: Path) -> dict[str, Any]:
    raw = asdict(obj)
    out: dict[str, Any] = {}
    for key, val in raw.items():
        if val is None:
            continue
        if isinstance(val, Path):
            out[key] = _serialize_path(val, base_dir)
        else:
            out[key] = val
    return out


def save_preset(
    path: Path | str, watermark: WatermarkConfig, output: OutputConfig
) -> None:
    """Validate and write watermark/output configuration to a JSON preset file."""
    path = Path(path)
    watermark.validate()
    output.validate()

    base_dir = path.resolve().parent
    payload = {
        "version": PRESET_VERSION,
        "watermark": _serialize_dataclass(watermark, base_dir),
        "output": _serialize_dataclass(output, base_dir),
    }

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        raise WatermarkError(
            ErrorCode.WRITE_FAILED,
            f"Could not write preset '{path}': {exc}",
        ) from exc


def merge_configs(
    preset: Preset | None,
    wm_overrides: dict[str, Any],
    out_overrides: dict[str, Any],
) -> tuple[WatermarkConfig, OutputConfig]:
    """Merge defaults < preset < explicit CLI overrides and validate."""
    wm_dict: dict[str, Any] = (
        asdict(preset.watermark)
        if preset is not None
        else {
            f.name: f.default
            for f in fields(WatermarkConfig)
            if f.name != "mode"
        }
    )
    out_dict: dict[str, Any] = (
        asdict(preset.output)
        if preset is not None
        else asdict(OutputConfig())
    )

    clean_wm = {k: v for k, v in wm_overrides.items() if v is not None}
    clean_out = {k: v for k, v in out_overrides.items() if v is not None}

    if "text" in clean_wm and "logo" in clean_wm:
        raise WatermarkValueError(
            ErrorCode.INVALID_ARGUMENTS,
            "Cannot specify both --text and --logo.",
        )

    if "text" in clean_wm:
        wm_dict["mode"] = "text"
        wm_dict["logo"] = None
    elif "logo" in clean_wm:
        wm_dict["mode"] = "logo"
        wm_dict["text"] = None

    if "text_scale" in clean_wm and "font_size" not in clean_wm:
        wm_dict["font_size"] = None
    elif "font_size" in clean_wm and "text_scale" not in clean_wm:
        wm_dict["text_scale"] = None

    if "margin" in clean_wm and "margin_pct" not in clean_wm:
        wm_dict["margin_pct"] = None

    wm_dict.update(clean_wm)
    out_dict.update(clean_out)

    if "mode" not in wm_dict:
        raise WatermarkValueError(
            ErrorCode.INVALID_ARGUMENTS,
            "Specify --text, --logo, or --preset.",
        )

    wm_cfg = WatermarkConfig(**wm_dict)
    out_cfg = OutputConfig(**out_dict)
    wm_cfg.validate()
    out_cfg.validate()
    return wm_cfg, out_cfg
