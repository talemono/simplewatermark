"""Watermark rendering: text/logo overlays, template expansion, and tiling."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from .config import (
    ALLOWED_TEMPLATE_VARS,
    WatermarkConfig,
    _parse_template_segments,
    luminance,
    parse_color,
    validate_template,
)
from .errors import ErrorCode, WatermarkError, WatermarkValueError
from .fonts import load_font
from .io import open_image

__all__ = [
    "ALLOWED_TEMPLATE_VARS",
    "apply_watermark",
    "build_text_overlay",
    "calculate_position",
    "expand_template",
    "place_single",
    "place_tiled",
    "prepare_logo_for_image",
    "validate_template",
]


def expand_template(
    text: str,
    *,
    filename: str = "",
    index: int = 1,
    date_format: str = "%Y-%m-%d",
    now: datetime | None = None,
) -> str:
    """Validate and expand supported placeholders in watermark text."""
    parsed = _parse_template_segments(text)

    if not isinstance(date_format, str) or not date_format:
        raise WatermarkValueError(
            ErrorCode.INVALID_TEMPLATE,
            "Date format must be a non-empty string.",
        )

    ts = now or datetime.now()
    try:
        date_str = ts.strftime(date_format)
    except ValueError as exc:
        raise WatermarkValueError(
            ErrorCode.INVALID_TEMPLATE,
            f"Invalid date format '{date_format}': {exc}",
        ) from exc

    values: dict[str, object] = {
        "date": date_str,
        "datetime": ts.strftime("%Y-%m-%d %H:%M"),
        "filename": filename,
        "index": index,
    }
    parts: list[str] = []
    for literal_text, field_name, format_spec, _ in parsed:
        if literal_text:
            parts.append(literal_text)
        if field_name is not None:
            try:
                parts.append(format(values[field_name], format_spec or ""))
            except ValueError as exc:
                raise WatermarkValueError(
                    ErrorCode.INVALID_TEMPLATE,
                    f"Failed to format template text: {exc}",
                ) from exc
    return "".join(parts)


def calculate_position(
    base_size: tuple[int, int],
    overlay_size: tuple[int, int],
    position: str = "bottom-right",
    margin: int = 20,
) -> tuple[int, int]:
    """Compute top-left coordinates for overlay placement, clamped to base bounds."""
    base_w, base_h = base_size
    over_w, over_h = overlay_size

    if position == "top-left":
        x, y = margin, margin
    elif position == "top-right":
        x, y = base_w - over_w - margin, margin
    elif position == "bottom-left":
        x, y = margin, base_h - over_h - margin
    elif position == "center":
        x, y = (base_w - over_w) // 2, (base_h - over_h) // 2
    else:
        x, y = base_w - over_w - margin, base_h - over_h - margin

    max_x = max(0, base_w - over_w)
    max_y = max(0, base_h - over_h)
    return max(0, min(x, max_x)), max(0, min(y, max_y))


def build_text_overlay(
    text: str,
    base_size: tuple[int, int],
    *,
    font_path: Path | str | None = None,
    font_size: int | None = None,
    text_scale: float | None = 0.04,
    color: str = "#FFFFFF",
    opacity: int = 150,
    strong_shadow: bool = False,
) -> Image.Image:
    """Render text with contrast shadow onto a tight RGBA overlay image."""
    if font_size is not None:
        effective_size = max(1, int(font_size))
    else:
        scale_val = text_scale if text_scale is not None else 0.04
        effective_size = max(8, int(round(min(base_size) * scale_val)))

    font = load_font(font_path, effective_size)

    scratch = Image.new("RGBA", (1, 1), (0, 0, 0, 0))
    scratch_draw = ImageDraw.Draw(scratch)
    bbox = scratch_draw.textbbox((0, 0), text, font=font)
    text_w = max(1, bbox[2] - bbox[0])
    text_h = max(1, bbox[3] - bbox[1])

    pad = 2
    overlay = Image.new("RGBA", (text_w + pad * 2, text_h + pad * 2), (255, 255, 255, 0))
    draw = ImageDraw.Draw(overlay)
    ox = pad - bbox[0]
    oy = pad - bbox[1]

    rgb = parse_color(color)
    shadow_rgb = (0, 0, 0) if luminance(rgb) > 140 else (255, 255, 255)
    alpha = max(0, min(255, int(opacity)))

    base_shadow_alpha = max(0, alpha // 2)
    draw.text(
        (ox + 1, oy + 1),
        text,
        font=font,
        fill=(shadow_rgb[0], shadow_rgb[1], shadow_rgb[2], base_shadow_alpha),
    )

    if strong_shadow:
        extra_alpha = max(0, int(alpha * 0.4))
        for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            draw.text(
                (ox + dx, oy + dy),
                text,
                font=font,
                fill=(shadow_rgb[0], shadow_rgb[1], shadow_rgb[2], extra_alpha),
            )

    draw.text((ox, oy), text, font=font, fill=(rgb[0], rgb[1], rgb[2], alpha))
    return overlay


def prepare_logo_for_image(
    logo: Image.Image,
    image_size: tuple[int, int],
    scale: float,
    scale_basis: str,
    opacity: int,
    sharpen: bool,
) -> Image.Image:
    """Resize, optionally sharpen, and adjust opacity of a logo overlay."""
    if scale <= 0:
        scale = 0.01

    logo_rgba = logo.copy() if logo.mode == "RGBA" else logo.convert("RGBA")

    img_w, img_h = image_size
    basis = max(img_w, img_h) if scale_basis == "longest" else img_w

    target_width = max(1, int(basis * scale))
    ratio = target_width / logo_rgba.width
    if ratio != 1:
        target_height = max(1, int(round(logo_rgba.height * ratio)))
        logo_rgba = logo_rgba.resize(
            (target_width, target_height),
            resample=Image.Resampling.LANCZOS,
        )

    if sharpen:
        logo_rgba = logo_rgba.filter(ImageFilter.SHARPEN)

    if opacity < 255:
        factor = max(0, int(opacity)) / 255.0
        alpha = logo_rgba.split()[3].point(lambda p: int(round(p * factor)))
        logo_rgba.putalpha(alpha)

    return logo_rgba


def place_single(
    base: Image.Image,
    overlay: Image.Image,
    position: str = "bottom-right",
    margin: int = 20,
) -> Image.Image:
    """Composite a single overlay onto the base image."""
    result = base.copy() if base.mode == "RGBA" else base.convert("RGBA")
    overlay_rgba = overlay if overlay.mode == "RGBA" else overlay.convert("RGBA")
    x, y = calculate_position(
        result.size, overlay_rgba.size, position=position, margin=margin
    )
    result.alpha_composite(overlay_rgba, dest=(x, y))
    return result


def place_tiled(
    base: Image.Image,
    overlay: Image.Image,
    angle: float = 30.0,
    spacing: float = 1.0,
) -> Image.Image:
    """Composite an overlay across the image in a rotated staggered brick grid."""
    if (
        isinstance(spacing, bool)
        or not isinstance(spacing, (int, float))
        or not math.isfinite(spacing)
        or spacing < 0.1
    ):
        raise WatermarkValueError(
            ErrorCode.INVALID_ARGUMENTS,
            "tile_spacing must be a finite number >= 0.1.",
        )

    overlay_rgba = overlay if overlay.mode == "RGBA" else overlay.convert("RGBA")
    rot_deg = angle % 360
    rotated = (
        overlay_rgba.rotate(rot_deg, resample=Image.Resampling.BICUBIC, expand=True)
        if rot_deg != 0
        else overlay_rgba
    )

    result = base.copy() if base.mode == "RGBA" else base.convert("RGBA")
    base_w, base_h = result.size
    rw, rh = rotated.size
    step_x = max(1, int(round(rw * spacing)))
    step_y = max(1, int(round(rh * spacing)))

    y = -rh
    row = 0
    while y < base_h:
        x = -rw - (step_x // 2 if row % 2 == 1 else 0)
        while x < base_w:
            if x + rw > 0 and y + rh > 0:
                dst_x = max(0, x)
                dst_y = max(0, y)
                src_x = max(0, -x)
                src_y = max(0, -y)
                result.alpha_composite(
                    rotated,
                    dest=(dst_x, dst_y),
                    source=(src_x, src_y),
                )
            x += step_x
        y += step_y
        row += 1

    return result


def apply_watermark(
    image: Image.Image,
    config: WatermarkConfig,
    *,
    prepared_logo: Image.Image | None = None,
    base_logo: Image.Image | None = None,
    filename: str = "",
    index: int = 1,
    now: datetime | None = None,
) -> Image.Image:
    """Apply configured rotation and text/logo watermark (single or tiled)."""
    deg = int(config.rotate) % 360
    if deg == 0:
        working = image
    elif deg % 90 == 0:
        working = image.rotate(-deg, expand=True)
    else:
        src_rgba = image if image.mode == "RGBA" else image.convert("RGBA")
        working = src_rgba.rotate(-deg, resample=Image.Resampling.BICUBIC, expand=True)

    if config.mode == "text":
        expanded_text = expand_template(
            config.text or "",
            filename=filename,
            index=index,
            date_format=config.date_format,
            now=now,
        )
        overlay = build_text_overlay(
            expanded_text,
            working.size,
            font_path=config.font,
            font_size=config.font_size,
            text_scale=config.text_scale,
            color=config.color,
            opacity=config.opacity,
            strong_shadow=config.strong_shadow,
        )
    else:
        if prepared_logo is not None:
            overlay = prepared_logo
        else:
            logo_img = base_logo
            if logo_img is None:
                if config.logo is None or not str(config.logo).strip():
                    raise WatermarkError(
                        ErrorCode.LOGO_NOT_FOUND,
                        f"Logo file not found: {config.logo}",
                    )
                logo_path = Path(config.logo)
                try:
                    logo_img = open_image(logo_path).image.convert("RGBA")
                except WatermarkError as exc:
                    if exc.code == ErrorCode.FILE_NOT_FOUND.value:
                        raise WatermarkError(
                            ErrorCode.LOGO_NOT_FOUND,
                            f"Logo file not found: {logo_path}",
                        ) from exc
                    raise

            overlay = prepare_logo_for_image(
                logo=logo_img,
                image_size=working.size,
                scale=config.scale,
                scale_basis=config.scale_basis,
                opacity=config.opacity,
                sharpen=config.sharpen,
            )

    if config.tile:
        return place_tiled(
            working,
            overlay,
            angle=config.tile_angle,
            spacing=config.tile_spacing,
        )

    margin_px = (
        config.margin
        if config.margin_pct is None
        else int(round(min(working.size) * (config.margin_pct / 100.0)))
    )
    return place_single(
        working,
        overlay,
        position=config.position,
        margin=margin_px,
    )
