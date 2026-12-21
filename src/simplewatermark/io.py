"""Image loading, resizing, metadata handling, and atomic saving."""

from __future__ import annotations

import io
import os
import tempfile
import threading
import warnings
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

# TIFF structural raster tags that must not be copied into re-encoded EXIF IFD0.
_TIFF_STRUCTURAL_TAGS: frozenset[int] = frozenset(
    {
        254,
        255,
        256,
        257,
        258,
        259,
        262,
        266,
        273,
        277,
        278,
        279,
        284,
        317,
        320,
        322,
        323,
        324,
        325,
        330,
        338,
        339,
        347,
        512,
        513,
        514,
        530,
    }
)

_MAX_PIXELS_LOCK = threading.Lock()
_UMASK_LOCK = threading.Lock()


def get_supported_extensions() -> frozenset[str]:
    """Return supported lowercase image file extensions."""
    if _HEIC_AVAILABLE:
        return BASE_SUPPORTED_EXTENSIONS | {".heic", ".heif"}
    return BASE_SUPPORTED_EXTENSIONS


def _is_rgb_icc_profile(icc_profile: Any) -> bool:
    """Return True only when icc_profile is a bytes ICC profile in RGB color space."""
    return (
        isinstance(icc_profile, bytes)
        and len(icc_profile) >= 20
        and icc_profile[16:20] == b"RGB "
    )


def _default_file_mode() -> int:
    """Compute standard file permissions respecting the current process umask."""
    with _UMASK_LOCK:
        current_umask = os.umask(0o077)
        os.umask(current_umask)
    return 0o666 & ~current_umask


@dataclass
class LoadedImage:
    """Opened and EXIF-oriented image along with preserved metadata bytes."""

    image: Image.Image
    exif_bytes: bytes | None
    icc_profile: bytes | None
    source_format: str | None


def probe_image_size(path: Path, max_pixels: int | None = None) -> tuple[int, int]:
    """Read EXIF-oriented (width, height) and enforce pixel limits without decoding pixels."""
    path = Path(path)
    if not path.is_file():
        raise WatermarkError(
            ErrorCode.FILE_NOT_FOUND,
            f"Input image not found: {path}",
        )

    with _MAX_PIXELS_LOCK:
        prev_limit = Image.MAX_IMAGE_PIXELS
        effective_limit = max_pixels if max_pixels is not None else prev_limit
        if max_pixels is not None:
            Image.MAX_IMAGE_PIXELS = max_pixels

        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", Image.DecompressionBombWarning)
                with Image.open(path) as img:
                    w, h = img.size
                    if effective_limit is not None and w * h > effective_limit:
                        raise WatermarkError(
                            ErrorCode.IMAGE_TOO_LARGE,
                            f"Image '{path}' exceeds max pixel limit ({effective_limit}).",
                        )
                    # Pillow >= 13 TiffImageFile already applies EXIF orientation to img.size
                    # (and stores un-oriented dimensions in _tile_size).
                    if not hasattr(img, "_tile_size"):
                        try:
                            orientation = img.getexif().get(ExifTags.Base.Orientation, 1)
                        except Exception:  # noqa: BLE001
                            orientation = 1
                        if orientation in {5, 6, 7, 8}:
                            w, h = h, w
                    return w, h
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


def open_image(path: Path, max_pixels: int | None = None) -> LoadedImage:
    """Open an image, apply EXIF orientation, and capture EXIF/ICC metadata."""
    path = Path(path)
    if not path.is_file():
        raise WatermarkError(
            ErrorCode.FILE_NOT_FOUND,
            f"Input image not found: {path}",
        )

    with _MAX_PIXELS_LOCK:
        prev_limit = Image.MAX_IMAGE_PIXELS
        effective_limit = max_pixels if max_pixels is not None else prev_limit
        if max_pixels is not None:
            Image.MAX_IMAGE_PIXELS = max_pixels

        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", Image.DecompressionBombWarning)
                with Image.open(path) as img:
                    if effective_limit is not None and img.width * img.height > effective_limit:
                        raise WatermarkError(
                            ErrorCode.IMAGE_TOO_LARGE,
                            f"Image '{path}' exceeds max pixel limit ({effective_limit}).",
                        )

                    raw_icc = img.info.get("icc_profile")
                    icc_profile = raw_icc if _is_rgb_icc_profile(raw_icc) else None
                    source_format = img.format

                    try:
                        raw_exif = img.getexif()
                        exif_bytes = raw_exif.tobytes() if len(raw_exif) > 0 else None
                    except Exception:  # noqa: BLE001
                        exif_bytes = None

                    try:
                        transposed = ImageOps.exif_transpose(img)
                    except Exception:  # noqa: BLE001
                        transposed = img
                        exif_bytes = None

                    result_img = transposed.copy() if transposed is img else transposed
                    return LoadedImage(
                        image=result_img,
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
            for tag in _TIFF_STRUCTURAL_TAGS:
                if tag in exif:
                    del exif[tag]
            if not keep_gps:
                if ExifTags.IFD.GPSInfo in exif:
                    del exif[ExifTags.IFD.GPSInfo]
                if hasattr(exif, "_ifds") and ExifTags.IFD.GPSInfo in exif._ifds:
                    del exif._ifds[ExifTags.IFD.GPSInfo]
            if len(exif) > 0:
                # Image was already rotated according to EXIF during open.
                exif[ExifTags.Base.Orientation] = 1
                has_data = True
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
    has_alpha = image.mode in {"RGBA", "LA", "PA", "RGBa"} or "transparency" in image.info

    if supports_alpha and preserve_alpha:
        if has_alpha:
            if image.mode in {"PA", "RGBa"}:
                return image.convert("RGBA")
            if pillow_format == "WEBP" and image.mode not in {"RGB", "RGBA"}:
                return image.convert("RGBA")
            if pillow_format == "TIFF" and image.mode == "P":
                return image.convert("RGBA")
            return image
        if pillow_format == "WEBP" and image.mode != "RGB":
            return image.convert("RGB")
        if pillow_format == "PNG" and image.mode not in {"1", "L", "P", "RGB", "I;16"}:
            return image.convert("RGB")
        return image

    if has_alpha:
        rgba = image if image.mode == "RGBA" else image.convert("RGBA")
        bg_rgb = parse_color(background)
        flattened = Image.new("RGB", rgba.size, bg_rgb)
        flattened.paste(rgba, mask=rgba.split()[3])
        return flattened

    if pillow_format in {"JPEG", "BMP", "WEBP"} and image.mode != "RGB":
        return image.convert("RGB")
    if pillow_format == "PNG" and image.mode not in {"1", "L", "P", "RGB", "I;16"}:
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
        if _is_rgb_icc_profile(icc_profile):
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
    except (OSError, ValueError) as exc:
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
        try:
            os.chmod(tmp_path, _default_file_mode())
        except OSError:
            pass
        os.replace(tmp_path, output_path)
        tmp_path = None
    except (OSError, ValueError) as exc:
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
