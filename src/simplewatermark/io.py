"""Image loading, resizing, metadata handling, and atomic saving."""

from __future__ import annotations

import io
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import ExifTags, Image, ImageOps, UnidentifiedImageError

from .config import OutputConfig, parse_color
from .errors import ErrorCode, WatermarkError

try:
    from pillow_heif import register_heif_opener

    register_heif_opener()
    _HEIC_AVAILABLE = True
except ImportError:
    _HEIC_AVAILABLE = False

BASE_SUPPORTED_EXTENSIONS: frozenset[str] = frozenset(
    {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
)


def get_supported_extensions() -> frozenset[str]:
    """Return supported lowercase image file extensions."""
    if _HEIC_AVAILABLE:
        return BASE_SUPPORTED_EXTENSIONS | {".heic", ".heif"}
    return BASE_SUPPORTED_EXTENSIONS


@dataclass
class LoadedImage:
    """Opened and EXIF-oriented image along with preserved metadata bytes."""

    image: Image.Image
    exif_bytes: bytes | None
    icc_profile: bytes | None
    source_format: str | None


def open_image(path: Path, max_pixels: int | None = None) -> LoadedImage:
    """Open an image, apply EXIF orientation, and capture EXIF/ICC metadata."""
    if not path.is_file():
        raise WatermarkError(
            ErrorCode.FILE_NOT_FOUND,
            f"Input image not found: {path}",
        )

    prev_limit = Image.MAX_IMAGE_PIXELS
    effective_limit = max_pixels if max_pixels is not None else prev_limit
    if max_pixels is not None:
        Image.MAX_IMAGE_PIXELS = max_pixels

    try:
        with Image.open(path) as img:
            if effective_limit is not None and img.width * img.height > effective_limit:
                raise WatermarkError(
                    ErrorCode.IMAGE_TOO_LARGE,
                    f"Image '{path}' exceeds max pixel limit ({effective_limit}).",
                )

            icc_profile = img.info.get("icc_profile")
            if icc_profile is not None and not isinstance(icc_profile, bytes):
                icc_profile = None
            source_format = img.format

            raw_exif = img.getexif()
            exif_bytes = raw_exif.tobytes() if len(raw_exif) > 0 else None

            transposed = ImageOps.exif_transpose(img)
            copied = transposed.copy()
            return LoadedImage(
                image=copied,
                exif_bytes=exif_bytes,
                icc_profile=icc_profile,
                source_format=source_format,
            )
    except Image.DecompressionBombError as exc:
        raise WatermarkError(
            ErrorCode.IMAGE_TOO_LARGE,
            f"Image '{path}' exceeds safe pixel limit: {exc}",
        ) from exc
    except WatermarkError:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise WatermarkError(
            ErrorCode.CANNOT_OPEN_IMAGE,
            f"Cannot open image '{path}': {exc}",
        ) from exc
    finally:
        Image.MAX_IMAGE_PIXELS = prev_limit


def resize_max_side(image: Image.Image, max_side: int | None) -> Image.Image:
    """Resize image down so its longest side is at most max_side (never upscales)."""
    if max_side is None or max(image.size) <= max_side:
        return image
    resized = image.copy()
    resized.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    return resized


def decide_output_format(ref_path: Path, fmt_option: str) -> tuple[str, str]:
    """Return (extension, pillow_format) for the target output."""
    choice = fmt_option.lower()
    if choice == "jpg":
        return ".jpg", "JPEG"
    if choice == "png":
        return ".png", "PNG"
    if choice == "webp":
        return ".webp", "WEBP"

    ext = ref_path.suffix.lower()
    if ext in {".jpg", ".jpeg"}:
        return ".jpg", "JPEG"
    if ext == ".png":
        return ".png", "PNG"
    if ext == ".webp":
        return ".webp", "WEBP"
    if ext == ".bmp":
        return ".bmp", "BMP"
    if ext in {".tif", ".tiff"}:
        return ".tiff" if ext == ".tiff" else ".tif", "TIFF"
    if ext in {".heic", ".heif"}:
        return ".jpg", "JPEG"
    return ".png", "PNG"


def _encode_exif_string(value: str) -> str | bytes:
    """Encode EXIF string preserving non-ASCII characters when possible."""
    if value.isascii():
        return value
    try:
        return value.encode("latin-1")
    except UnicodeEncodeError:
        return value.encode("utf-8")


def build_exif_bytes(
    orig_exif_bytes: bytes | None,
    metadata: str,
    keep_gps: bool,
    copyright_text: str | None,
) -> bytes | None:
    """Build EXIF payload according to strip/keep/GPS/copyright policy."""
    exif = Image.Exif()
    has_data = False

    if metadata == "keep" and orig_exif_bytes:
        try:
            exif.load(orig_exif_bytes)
            if not keep_gps:
                if ExifTags.IFD.GPSInfo in exif:
                    del exif[ExifTags.IFD.GPSInfo]
                if hasattr(exif, "_ifds") and ExifTags.IFD.GPSInfo in exif._ifds:
                    del exif._ifds[ExifTags.IFD.GPSInfo]
            # Image was already rotated according to EXIF during open.
            exif[ExifTags.Base.Orientation] = 1
            has_data = len(exif) > 0
        except Exception:  # noqa: BLE001
            exif = Image.Exif()
            has_data = False

    if copyright_text:
        encoded = _encode_exif_string(copyright_text)
        exif[ExifTags.Base.Copyright] = encoded
        exif[ExifTags.Base.Artist] = encoded
        has_data = True

    if not has_data:
        return None
    return exif.tobytes()


def prepare_for_save(
    image: Image.Image,
    pillow_format: str,
    preserve_alpha: bool,
    background: str,
) -> Image.Image:
    """Convert image mode appropriately for the target output format."""
    supports_alpha = pillow_format in {"PNG", "WEBP", "TIFF"}
    if supports_alpha and preserve_alpha:
        return image

    if image.mode == "RGBA":
        bg_rgb = parse_color(background)
        flattened = Image.new("RGB", image.size, bg_rgb)
        flattened.paste(image, mask=image.split()[3])
        return flattened
    if image.mode != "RGB" and pillow_format == "JPEG":
        return image.convert("RGB")
    return image


def _build_save_kwargs(
    pillow_format: str,
    output_cfg: OutputConfig,
    orig_exif_bytes: bytes | None,
    icc_profile: bytes | None,
) -> dict[str, Any]:
    kwargs: dict[str, Any] = {}
    if pillow_format == "JPEG":
        kwargs["quality"] = output_cfg.quality
        kwargs["optimize"] = True
        if output_cfg.quality >= 90:
            kwargs["subsampling"] = 0
    elif pillow_format == "WEBP":
        kwargs["quality"] = output_cfg.quality

    if pillow_format in {"JPEG", "PNG", "WEBP", "TIFF"}:
        if icc_profile:
            kwargs["icc_profile"] = icc_profile
        exif_bytes = build_exif_bytes(
            orig_exif_bytes=orig_exif_bytes,
            metadata=output_cfg.metadata,
            keep_gps=output_cfg.keep_gps,
            copyright_text=output_cfg.copyright,
        )
        if exif_bytes:
            kwargs["exif"] = exif_bytes
    return kwargs


def save_image_to_bytes(
    image: Image.Image,
    pillow_format: str,
    output_cfg: OutputConfig,
    *,
    orig_exif_bytes: bytes | None = None,
    icc_profile: bytes | None = None,
) -> bytes:
    """Encode watermarked image into an in-memory byte buffer."""
    prepared = prepare_for_save(
        image,
        pillow_format,
        preserve_alpha=output_cfg.preserve_alpha,
        background=output_cfg.background,
    )
    kwargs = _build_save_kwargs(
        pillow_format, output_cfg, orig_exif_bytes, icc_profile
    )
    buf = io.BytesIO()
    try:
        prepared.save(buf, format=pillow_format, **kwargs)
    except OSError as exc:
        raise WatermarkError(
            ErrorCode.WRITE_FAILED,
            f"Failed to encode image as {pillow_format}: {exc}",
        ) from exc
    return buf.getvalue()


def save_image_atomic(
    image: Image.Image,
    output_path: Path,
    pillow_format: str,
    output_cfg: OutputConfig,
    *,
    orig_exif_bytes: bytes | None = None,
    icc_profile: bytes | None = None,
) -> None:
    """Write image atomically via a temporary file in the target directory."""
    prepared = prepare_for_save(
        image,
        pillow_format,
        preserve_alpha=output_cfg.preserve_alpha,
        background=output_cfg.background,
    )
    kwargs = _build_save_kwargs(
        pillow_format, output_cfg, orig_exif_bytes, icc_profile
    )

    tmp_path: Path | None = None
    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            dir=output_path.parent,
            prefix=".swm_",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            tmp_path = Path(tmp.name)
            prepared.save(tmp, format=pillow_format, **kwargs)
        os.replace(tmp_path, output_path)
        tmp_path = None
    except OSError as exc:
        raise WatermarkError(
            ErrorCode.WRITE_FAILED,
            f"Failed to write image '{output_path}': {exc}",
        ) from exc
    finally:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
