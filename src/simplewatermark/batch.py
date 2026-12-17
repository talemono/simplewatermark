"""Streaming batch processor for single images, directories, globs, and ZIPs."""

from __future__ import annotations

import glob
import os
import tempfile
import zipfile
from collections import OrderedDict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from PIL import ExifTags, Image, UnidentifiedImageError

from .config import OutputConfig, WatermarkConfig
from .errors import ErrorCode, WatermarkError, WatermarkValueError
from .fonts import load_font
from .io import (
    decide_output_format,
    get_supported_extensions,
    open_image,
    resize_max_side,
    save_image_atomic,
    save_image_to_bytes,
)
from .render import (
    apply_watermark,
    expand_template,
    prepare_logo_for_image,
)

_LOGO_CACHE_LIMIT = 32


@dataclass
class ItemResult:
    """Per-file outcome in a batch run."""

    input: str
    output: str | None
    status: Literal["ok", "skipped", "error"]
    width: int | None = None
    height: int | None = None
    code: str | None = None
    message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "input": self.input,
            "output": self.output,
            "status": self.status,
        }
        if self.status == "error":
            payload["code"] = self.code
            payload["message"] = self.message
        else:
            if self.width is not None:
                payload["width"] = self.width
            if self.height is not None:
                payload["height"] = self.height
        return payload


@dataclass
class BatchResult:
    """Aggregate counters and item results for a batch run."""

    dry_run: bool
    total: int = 0
    ok: int = 0
    skipped: int = 0
    error: int = 0
    output_dir: str | None = None
    zip_path: str | None = None
    items: list[ItemResult] = field(default_factory=list)


@dataclass
class _DiscoveredInput:
    path: Path
    rel_path: Path
    pre_error: tuple[str, str] | None = None


def _is_hidden_path(path: Path, root: Path | None = None) -> bool:
    rel = path.relative_to(root) if root is not None else Path(path.name)
    return any(part.startswith(".") for part in rel.parts if part not in {".", ".."})


def discover_inputs(
    raw_inputs: Sequence[str],
    *,
    recursive: bool = False,
) -> list[_DiscoveredInput]:
    """Resolve input files, directories, and glob patterns in deterministic order."""
    supported = get_supported_extensions()
    discovered: list[_DiscoveredInput] = []
    seen_resolved: set[Path] = set()

    for raw in raw_inputs:
        if glob.has_magic(raw):
            matches = sorted(Path(m) for m in glob.glob(raw, recursive=recursive))
            for match in matches:
                if not match.is_file() or _is_hidden_path(match):
                    continue
                if match.suffix.lower() not in supported:
                    continue
                resolved = match.resolve()
                if resolved in seen_resolved:
                    continue
                seen_resolved.add(resolved)
                discovered.append(_DiscoveredInput(path=match, rel_path=Path(match.name)))
            continue

        p = Path(raw)
        if p.is_dir():
            candidates = sorted(
                (c for c in (p.rglob("*") if recursive else p.iterdir())),
                key=lambda item: item.relative_to(p).as_posix(),
            )
            for c in candidates:
                if not c.is_file() or _is_hidden_path(c, root=p):
                    continue
                if c.suffix.lower() not in supported:
                    continue
                resolved = c.resolve()
                if resolved in seen_resolved:
                    continue
                seen_resolved.add(resolved)
                discovered.append(_DiscoveredInput(path=c, rel_path=c.relative_to(p)))
        elif p.is_file():
            resolved = p.resolve()
            if p.suffix.lower() not in supported:
                discovered.append(
                    _DiscoveredInput(
                        path=p,
                        rel_path=Path(p.name),
                        pre_error=(
                            ErrorCode.UNSUPPORTED_FORMAT.value,
                            f"Unsupported image format: {p.suffix or '(none)'}",
                        ),
                    )
                )
                continue
            if resolved in seen_resolved:
                continue
            seen_resolved.add(resolved)
            discovered.append(_DiscoveredInput(path=p, rel_path=Path(p.name)))
        else:
            discovered.append(
                _DiscoveredInput(
                    path=p,
                    rel_path=Path(p.name),
                    pre_error=(
                        ErrorCode.FILE_NOT_FOUND.value,
                        f"Input path not found: {p}",
                    ),
                )
            )

    return discovered


def _unique_zip_name(stem: str, suffix: str, ext: str, used: set[str]) -> str:
    candidate = f"{stem}{suffix}{ext}"
    if candidate not in used:
        used.add(candidate)
        return candidate
    counter = 1
    while True:
        numbered = f"{stem}{suffix}-{counter}{ext}"
        if numbered not in used:
            used.add(numbered)
            return numbered
        counter += 1


def _probe_dimensions_dry_run(
    path: Path,
    rotate: int,
    max_side: int | None,
    max_pixels: int | None,
) -> tuple[int, int]:
    """Validate image header and compute output dimensions without decoding pixels."""
    if not path.is_file():
        raise WatermarkError(ErrorCode.FILE_NOT_FOUND, f"Input image not found: {path}")

    effective_limit = max_pixels if max_pixels is not None else Image.MAX_IMAGE_PIXELS
    try:
        with Image.open(path) as img:
            w, h = img.size
            if effective_limit is not None and w * h > effective_limit:
                raise WatermarkError(
                    ErrorCode.IMAGE_TOO_LARGE,
                    f"Image '{path}' exceeds max pixel limit ({effective_limit}).",
                )
            orientation = img.getexif().get(ExifTags.Base.Orientation, 1)
            if orientation in {5, 6, 7, 8}:
                w, h = h, w
    except WatermarkError:
        raise
    except Image.DecompressionBombError as exc:
        raise WatermarkError(
            ErrorCode.IMAGE_TOO_LARGE,
            f"Image '{path}' exceeds safe pixel limit: {exc}",
        ) from exc
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise WatermarkError(
            ErrorCode.CANNOT_OPEN_IMAGE,
            f"Cannot open image '{path}': {exc}",
        ) from exc

    if max_side is not None and max(w, h) > max_side:
        if w >= h:
            h = max(1, int(round(h * (max_side / w))))
            w = max_side
        else:
            w = max(1, int(round(w * (max_side / h))))
            h = max_side

    deg = int(rotate) % 360
    if deg in {90, 270}:
        w, h = h, w
    return w, h


def process_batch(
    raw_inputs: Sequence[str],
    watermark_cfg: WatermarkConfig,
    output_cfg: OutputConfig,
    *,
    output_file: Path | None = None,
    output_dir: Path | None = None,
    zip_path: Path | None = None,
    recursive: bool = False,
    dry_run: bool = False,
    summary_only: bool = False,
) -> BatchResult:
    """Process one or many images sequentially with bounded memory."""
    watermark_cfg.validate()
    output_cfg.validate()

    targets_specified = sum(x is not None for x in (output_file, output_dir, zip_path))
    if targets_specified > 1:
        raise WatermarkValueError(
            ErrorCode.INVALID_ARGUMENTS,
            "Specify at most one of --output, --output-dir, or --zip.",
        )

    # Pre-flight validation of template/font/logo before scanning/writing outputs.
    base_logo: Image.Image | None = None
    if watermark_cfg.mode == "text":
        expand_template(
            watermark_cfg.text or "",
            filename="sample",
            index=1,
            date_format=watermark_cfg.date_format,
        )
        load_font(watermark_cfg.font, 16)
    else:
        logo_p = watermark_cfg.logo
        if logo_p is None or not logo_p.is_file():
            raise WatermarkError(
                ErrorCode.LOGO_NOT_FOUND,
                f"Logo file not found: {logo_p}",
            )
        try:
            with Image.open(logo_p) as opened_logo:
                base_logo = opened_logo.convert("RGBA")
        except (UnidentifiedImageError, OSError, ValueError) as exc:
            raise WatermarkError(
                ErrorCode.CANNOT_OPEN_IMAGE,
                f"Cannot open logo '{logo_p}': {exc}",
            ) from exc

    discovered = discover_inputs(raw_inputs, recursive=recursive)
    if not discovered:
        raise WatermarkError(
            ErrorCode.NO_INPUTS,
            "No supported images found.",
        )

    if output_file is not None and len(discovered) > 1:
        raise WatermarkValueError(
            ErrorCode.INVALID_ARGUMENTS,
            "--output can only be used with a single input image; "
            "use --output-dir or --zip for multiple images.",
        )

    zip_skip_all = False
    if zip_path is not None:
        if zip_path.is_dir():
            raise WatermarkError(
                ErrorCode.WRITE_FAILED,
                f"Output ZIP path is a directory: {zip_path}",
            )
        resolved_inputs = {d.path.resolve() for d in discovered if d.pre_error is None}
        if zip_path.resolve() in resolved_inputs:
            raise WatermarkError(
                ErrorCode.WOULD_OVERWRITE_INPUT,
                f"Refusing to overwrite input file with ZIP: {zip_path}",
            )
        if zip_path.exists():
            if output_cfg.on_exists == "error":
                raise WatermarkError(
                    ErrorCode.OUTPUT_EXISTS,
                    f"Output ZIP already exists: {zip_path}",
                )
            if output_cfg.on_exists == "skip":
                zip_skip_all = True

    result = BatchResult(
        dry_run=dry_run,
        output_dir=str(output_dir) if output_dir is not None else None,
        zip_path=str(zip_path) if zip_path is not None else None,
    )

    prepared_logos: OrderedDict[tuple[int, int], Image.Image] = OrderedDict()
    used_zip_names: set[str] = set()
    batch_now = datetime.now()

    zip_tmp_path: Path | None = None
    zf: zipfile.ZipFile | None = None
    try:
        if zip_path is not None and not dry_run and not zip_skip_all:
            try:
                zip_path.parent.mkdir(parents=True, exist_ok=True)
                tmp_file = tempfile.NamedTemporaryFile(
                    dir=zip_path.parent,
                    prefix=".swm_",
                    suffix=".zip.tmp",
                    delete=False,
                )
                zip_tmp_path = Path(tmp_file.name)
                tmp_file.close()
                zf = zipfile.ZipFile(
                    zip_tmp_path,
                    "w",
                    compression=zipfile.ZIP_DEFLATED,
                )
            except OSError as exc:
                raise WatermarkError(
                    ErrorCode.WRITE_FAILED,
                    f"Could not create ZIP archive '{zip_path}': {exc}",
                ) from exc

        for idx, item in enumerate(discovered, start=1):
            result.total += 1
            if item.pre_error is not None:
                code, msg = item.pre_error
                result.error += 1
                result.items.append(
                    ItemResult(
                        input=str(item.path),
                        output=None,
                        status="error",
                        code=code,
                        message=msg,
                    )
                )
                continue

            if output_file is not None:
                if output_cfg.format == "same" and output_file.suffix:
                    ext, pillow_fmt = decide_output_format(output_file, "same")
                else:
                    ext, pillow_fmt = decide_output_format(item.path, output_cfg.format)
                dest_path: Path | None = output_file
                arcname: str | None = None
            elif zip_path is not None:
                ext, pillow_fmt = decide_output_format(item.path, output_cfg.format)
                dest_path = None
                arcname = _unique_zip_name(
                    item.path.stem, output_cfg.suffix, ext, used_zip_names
                )
            elif output_dir is not None:
                ext, pillow_fmt = decide_output_format(item.path, output_cfg.format)
                dest_path = (
                    output_dir
                    / item.rel_path.parent
                    / f"{item.path.stem}{output_cfg.suffix}{ext}"
                )
                arcname = None
            else:
                ext, pillow_fmt = decide_output_format(item.path, output_cfg.format)
                dest_path = item.path.parent / f"{item.path.stem}{output_cfg.suffix}{ext}"
                arcname = None

            if zip_skip_all:
                result.skipped += 1
                if not summary_only:
                    result.items.append(
                        ItemResult(
                            input=str(item.path),
                            output=str(zip_path),
                            status="skipped",
                        )
                    )
                continue

            if dest_path is not None:
                if dest_path.resolve() == item.path.resolve():
                    result.error += 1
                    result.items.append(
                        ItemResult(
                            input=str(item.path),
                            output=None,
                            status="error",
                            code=ErrorCode.WOULD_OVERWRITE_INPUT.value,
                            message=f"Output path would overwrite input: {dest_path}",
                        )
                    )
                    continue

                if dest_path.exists():
                    if output_cfg.on_exists == "skip":
                        result.skipped += 1
                        if not summary_only:
                            result.items.append(
                                ItemResult(
                                    input=str(item.path),
                                    output=str(dest_path),
                                    status="skipped",
                                )
                            )
                        continue
                    if output_cfg.on_exists == "error":
                        result.error += 1
                        result.items.append(
                            ItemResult(
                                input=str(item.path),
                                output=None,
                                status="error",
                                code=ErrorCode.OUTPUT_EXISTS.value,
                                message=f"Output file already exists: {dest_path}",
                            )
                        )
                        continue

            output_label = arcname if arcname is not None else str(dest_path)

            if dry_run:
                try:
                    w, h = _probe_dimensions_dry_run(
                        item.path,
                        rotate=watermark_cfg.rotate,
                        max_side=output_cfg.max_side,
                        max_pixels=output_cfg.max_pixels,
                    )
                except WatermarkError as exc:
                    result.error += 1
                    result.items.append(
                        ItemResult(
                            input=str(item.path),
                            output=None,
                            status="error",
                            code=exc.code,
                            message=exc.message,
                        )
                    )
                    continue

                result.ok += 1
                if not summary_only:
                    result.items.append(
                        ItemResult(
                            input=str(item.path),
                            output=output_label,
                            status="ok",
                            width=w,
                            height=h,
                        )
                    )
                continue

            try:
                loaded = open_image(item.path, max_pixels=output_cfg.max_pixels)
                working = resize_max_side(loaded.image, output_cfg.max_side)

                prepared_logo: Image.Image | None = None
                deg = int(watermark_cfg.rotate) % 360
                if watermark_cfg.mode == "logo" and base_logo is not None and deg % 90 == 0:
                    rot_size = (
                        (working.height, working.width)
                        if deg in {90, 270}
                        else working.size
                    )
                    prepared_logo = prepared_logos.get(rot_size)
                    if prepared_logo is None:
                        prepared_logo = prepare_logo_for_image(
                            logo=base_logo,
                            image_size=rot_size,
                            scale=watermark_cfg.scale,
                            scale_basis=watermark_cfg.scale_basis,
                            opacity=watermark_cfg.opacity,
                            sharpen=watermark_cfg.sharpen,
                        )
                        prepared_logos[rot_size] = prepared_logo
                        if len(prepared_logos) > _LOGO_CACHE_LIMIT:
                            prepared_logos.popitem(last=False)
                    else:
                        prepared_logos.move_to_end(rot_size)

                watermarked = apply_watermark(
                    working,
                    watermark_cfg,
                    prepared_logo=prepared_logo,
                    base_logo=base_logo,
                    filename=item.path.name,
                    index=idx,
                    now=batch_now,
                )
                out_w, out_h = watermarked.size

                if zf is not None and arcname is not None:
                    encoded = save_image_to_bytes(
                        watermarked,
                        pillow_fmt,
                        output_cfg,
                        orig_exif_bytes=loaded.exif_bytes,
                        icc_profile=loaded.icc_profile,
                    )
                    zf.writestr(arcname, encoded)
                    del encoded
                elif dest_path is not None:
                    save_image_atomic(
                        watermarked,
                        dest_path,
                        pillow_fmt,
                        output_cfg,
                        orig_exif_bytes=loaded.exif_bytes,
                        icc_profile=loaded.icc_profile,
                    )

                del watermarked, working, loaded

                result.ok += 1
                if not summary_only:
                    result.items.append(
                        ItemResult(
                            input=str(item.path),
                            output=output_label,
                            status="ok",
                            width=out_w,
                            height=out_h,
                        )
                    )
            except WatermarkError as exc:
                result.error += 1
                result.items.append(
                    ItemResult(
                        input=str(item.path),
                        output=None,
                        status="error",
                        code=exc.code,
                        message=exc.message,
                    )
                )

        if zf is not None and zip_path is not None and zip_tmp_path is not None:
            zf.close()
            zf = None
            os.replace(zip_tmp_path, zip_path)
            zip_tmp_path = None
    except OSError as exc:
        raise WatermarkError(
            ErrorCode.WRITE_FAILED,
            f"Failed to finalize ZIP '{zip_path}': {exc}",
        ) from exc
    finally:
        if zf is not None:
            try:
                zf.close()
            except Exception:  # noqa: BLE001
                pass
        if zip_tmp_path is not None and zip_tmp_path.exists():
            try:
                zip_tmp_path.unlink()
            except OSError:
                pass

    return result
