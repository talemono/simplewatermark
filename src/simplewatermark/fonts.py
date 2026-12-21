"""Font resolution with a bundled cross-platform fallback."""

from __future__ import annotations

import io
import threading
from collections import OrderedDict
from importlib import resources
from pathlib import Path
from typing import Any

from PIL import ImageFont

from .errors import ErrorCode, WatermarkError

_BUNDLED_FONT_BYTES: bytes | None = None
_BUNDLED_FONT_LOCK = threading.Lock()
_FONT_CACHE_MAX = 32
_FONT_CACHE_LOCAL = threading.local()


def _get_bundled_font_bytes() -> bytes:
    global _BUNDLED_FONT_BYTES
    if _BUNDLED_FONT_BYTES is None:
        with _BUNDLED_FONT_LOCK:
            if _BUNDLED_FONT_BYTES is None:
                font_resource = resources.files("simplewatermark").joinpath(
                    "assets/fonts/DejaVuSans.ttf"
                )
                _BUNDLED_FONT_BYTES = font_resource.read_bytes()
    return _BUNDLED_FONT_BYTES


def _get_thread_font_cache() -> (
    OrderedDict[tuple[Any, ...], ImageFont.FreeTypeFont | ImageFont.ImageFont]
):
    cache: (
        OrderedDict[tuple[Any, ...], ImageFont.FreeTypeFont | ImageFont.ImageFont]
        | None
    ) = getattr(_FONT_CACHE_LOCAL, "cache", None)
    if cache is None:
        cache = OrderedDict()
        _FONT_CACHE_LOCAL.cache = cache
    return cache


def _cache_put(
    cache: OrderedDict[tuple[Any, ...], ImageFont.FreeTypeFont | ImageFont.ImageFont],
    key: tuple[Any, ...],
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    cache[key] = font
    cache.move_to_end(key)
    while len(cache) > _FONT_CACHE_MAX:
        cache.popitem(last=False)
    return font


def load_font(
    font_path: Path | str | None,
    font_size: int,
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load an explicit font file or fall back to the bundled DejaVuSans font."""
    size = max(1, int(font_size))
    cache = _get_thread_font_cache()

    if font_path is not None:
        path = Path(font_path)
        if not path.is_file():
            raise WatermarkError(
                ErrorCode.FONT_NOT_FOUND,
                f"Font file not found: {path}",
            )
        try:
            stat = path.stat()
        except OSError as exc:
            raise WatermarkError(
                ErrorCode.FONT_NOT_FOUND,
                f"Could not load font '{path}': {exc}",
            ) from exc
        key: tuple[Any, ...] = (
            "file",
            str(path.resolve()),
            stat.st_mtime_ns,
            stat.st_size,
            size,
        )
        cached = cache.get(key)
        if cached is not None:
            cache.move_to_end(key)
            return cached
        try:
            font: ImageFont.FreeTypeFont | ImageFont.ImageFont = ImageFont.truetype(
                str(path), size
            )
        except OSError as exc:
            raise WatermarkError(
                ErrorCode.FONT_NOT_FOUND,
                f"Could not load font '{path}': {exc}",
            ) from exc
        return _cache_put(cache, key, font)

    bundled_key: tuple[Any, ...] = ("bundled", size)
    cached = cache.get(bundled_key)
    if cached is not None:
        cache.move_to_end(bundled_key)
        return cached

    try:
        font_bytes = _get_bundled_font_bytes()
        font = ImageFont.truetype(io.BytesIO(font_bytes), size)
    except OSError:
        font = ImageFont.load_default(size=size)
    return _cache_put(cache, bundled_key, font)
