"""Backward-compatible v0.1 public watermark functions."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from .config import luminance as _luminance
from .config import parse_color as _parse_color
from .errors import ErrorCode, WatermarkError
from .io import open_image
from .render import (
    build_text_overlay,
    calculate_position,
    place_single,
    prepare_logo_for_image,
)

__all__ = [
    "_luminance",
    "_parse_color",
    "add_logo_watermark",
    "add_logo_watermark_prepared",
    "add_text_watermark",
    "calculate_position",
    "prepare_logo_for_image",
]


def add_text_watermark(
    image: Image.Image,
    text: str,
    position: str = "bottom-right",
    opacity: int = 150,
    margin: int = 20,
    font_size: int = 32,
    color: str = "#FFFFFF",
    strong_shadow: bool = False,
    font: Path | str | None = None,
) -> Image.Image:
    """Apply a text watermark to an image (v0.1 compatible API)."""
    overlay = build_text_overlay(
        text=text,
        base_size=image.size,
        font_path=font,
        font_size=font_size,
        text_scale=None,
        color=color,
        opacity=opacity,
        strong_shadow=strong_shadow,
    )
    return place_single(image, overlay, position=position, margin=margin)


def add_logo_watermark(
    image: Image.Image,
    logo_path: Path | str,
    position: str = "bottom-right",
    opacity: int = 150,
    margin: int = 20,
    scale: float = 0.25,
    scale_basis: str = "width",
    sharpen: bool = False,
) -> Image.Image:
    """Apply a logo watermark from a file path (v0.1 compatible API)."""
    if logo_path is None or not str(logo_path).strip():
        raise WatermarkError(
            ErrorCode.LOGO_NOT_FOUND,
            f"Logo file not found: {logo_path}",
        )
    logo_p = Path(logo_path)
    try:
        base_logo = open_image(logo_p).image.convert("RGBA")
    except WatermarkError as exc:
        if exc.code == ErrorCode.FILE_NOT_FOUND.value:
            raise WatermarkError(
                ErrorCode.LOGO_NOT_FOUND,
                f"Logo file not found: {logo_p}",
            ) from exc
        raise

    prepared_logo = prepare_logo_for_image(
        logo=base_logo,
        image_size=image.size,
        scale=scale,
        scale_basis=scale_basis,
        opacity=opacity,
        sharpen=sharpen,
    )
    return add_logo_watermark_prepared(
        image=image,
        prepared_logo=prepared_logo,
        position=position,
        margin=margin,
    )


def add_logo_watermark_prepared(
    image: Image.Image,
    prepared_logo: Image.Image,
    position: str = "bottom-right",
    margin: int = 20,
) -> Image.Image:
    """Composite an already-prepared RGBA logo onto an image (v0.1 compatible API)."""
    return place_single(
        base=image,
        overlay=prepared_logo,
        position=position,
        margin=margin,
    )
