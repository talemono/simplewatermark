"""Font resolution with a bundled cross-platform fallback."""

from __future__ import annotations

import io
from importlib import resources
from pathlib import Path

from PIL import ImageFont

from .errors import ErrorCode, WatermarkError

_BUNDLED_FONT_BYTES: bytes | None = None


def _get_bundled_font_bytes() -> bytes:
    global _BUNDLED_FONT_BYTES
    if _BUNDLED_FONT_BYTES is None:
        font_resource = resources.files("simplewatermark").joinpath(
            "assets/fonts/DejaVuSans.ttf"
        )
        _BUNDLED_FONT_BYTES = font_resource.read_bytes()
    return _BUNDLED_FONT_BYTES


def load_font(
    font_path: Path | str | None,
    font_size: int,
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load an explicit font file or fall back to the bundled DejaVuSans font."""
    size = max(1, int(font_size))

    if font_path is not None:
        path = Path(font_path)
        if not path.is_file():
            raise WatermarkError(
                ErrorCode.FONT_NOT_FOUND,
                f"Font file not found: {path}",
            )
        try:
            return ImageFont.truetype(str(path), size)
        except OSError as exc:
            raise WatermarkError(
                ErrorCode.FONT_NOT_FOUND,
                f"Could not load font '{path}': {exc}",
            ) from exc

    try:
        font_bytes = _get_bundled_font_bytes()
        return ImageFont.truetype(io.BytesIO(font_bytes), size)
    except OSError:
        return ImageFont.load_default(size=size)
