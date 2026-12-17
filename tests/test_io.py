"""Tests for image loading, resizing, EXIF/GPS/ICC metadata, and atomic saves."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from PIL import ExifTags, Image, ImageCms

from simplewatermark.config import OutputConfig
from simplewatermark.errors import ErrorCode, WatermarkError
from simplewatermark.io import (
    _HEIC_AVAILABLE,
    build_exif_bytes,
    decide_output_format,
    open_image,
    resize_max_side,
    save_image_atomic,
    save_image_to_bytes,
)


def _make_sample_with_exif_and_icc(path: Path, fmt: str = "JPEG") -> None:
    srgb = ImageCms.createProfile("sRGB")
    icc = ImageCms.ImageCmsProfile(srgb).tobytes()

    img = Image.new("RGB", (120, 80), "navy")
    exif = Image.Exif()
    exif[ExifTags.Base.Orientation] = 6  # 90 CW rotation needed -> 80x120 after transpose
    exif[ExifTags.Base.Make] = "Canon"
    exif[ExifTags.IFD.Exif] = {ExifTags.Base.DateTimeOriginal: "2026:12:17 10:00:00"}
    exif[ExifTags.IFD.GPSInfo] = {1: "N", 2: (10.0, 20.0, 30.0)}

    img.save(path, format=fmt, exif=exif.tobytes(), icc_profile=icc)


def test_open_image_missing_and_corrupt(tmp_path):
    with pytest.raises(WatermarkError) as exc:
        open_image(tmp_path / "does_not_exist.jpg")
    assert exc.value.code == ErrorCode.FILE_NOT_FOUND.value

    bad = tmp_path / "corrupt.jpg"
    bad.write_bytes(b"not an image")
    with pytest.raises(WatermarkError) as exc:
        open_image(bad)
    assert exc.value.code == ErrorCode.CANNOT_OPEN_IMAGE.value


def test_open_image_exif_transpose_and_max_pixels(tmp_path):
    photo = tmp_path / "photo.jpg"
    _make_sample_with_exif_and_icc(photo)

    loaded = open_image(photo)
    assert loaded.image.size == (80, 120)
    assert loaded.exif_bytes is not None
    assert loaded.icc_profile is not None

    prev_limit = Image.MAX_IMAGE_PIXELS
    with pytest.raises(WatermarkError) as exc:
        open_image(photo, max_pixels=5000)
    assert exc.value.code == ErrorCode.IMAGE_TOO_LARGE.value
    assert Image.MAX_IMAGE_PIXELS == prev_limit


def test_resize_max_side_never_upscales():
    wide = Image.new("RGB", (2000, 1000))
    down = resize_max_side(wide, 1000)
    assert down.size == (1000, 500)

    small = Image.new("RGB", (400, 200))
    same = resize_max_side(small, 1600)
    assert same.size == (400, 200)


def test_decide_output_format():
    assert decide_output_format(Path("a.jpg"), "webp") == (".webp", "WEBP")
    assert decide_output_format(Path("a.png"), "jpg") == (".jpg", "JPEG")
    assert decide_output_format(Path("a.jpeg"), "same") == (".jpg", "JPEG")
    assert decide_output_format(Path("a.tiff"), "same") == (".tiff", "TIFF")
    assert decide_output_format(Path("a.heic"), "same") == (".jpg", "JPEG")


@pytest.mark.parametrize("fmt,ext", [("JPEG", ".jpg"), ("PNG", ".png"), ("WEBP", ".webp")])
def test_metadata_strip_keep_gps_copyright_and_icc(tmp_path, fmt, ext):
    src = tmp_path / f"src{ext}"
    _make_sample_with_exif_and_icc(src, fmt=fmt)
    loaded = open_image(src)

    # 1) Strip by default, still preserve ICC
    out_strip = tmp_path / f"out_strip{ext}"
    save_image_atomic(
        loaded.image,
        out_strip,
        fmt,
        OutputConfig(metadata="strip"),
        orig_exif_bytes=loaded.exif_bytes,
        icc_profile=loaded.icc_profile,
    )
    reopened_strip = Image.open(out_strip)
    assert len(reopened_strip.getexif()) == 0
    assert reopened_strip.info.get("icc_profile") is not None

    # 2) Keep camera EXIF + copyright, strip GPS, Orientation=1
    out_keep = tmp_path / f"out_keep{ext}"
    save_image_atomic(
        loaded.image,
        out_keep,
        fmt,
        OutputConfig(metadata="keep", keep_gps=False, copyright="© 2026 Ana Photo"),
        orig_exif_bytes=loaded.exif_bytes,
        icc_profile=loaded.icc_profile,
    )
    reopened_keep = Image.open(out_keep)
    ex = reopened_keep.getexif()
    assert ex.get(ExifTags.Base.Make) == "Canon"
    assert ex.get(ExifTags.Base.Orientation) == 1
    assert ex.get(ExifTags.Base.Copyright) == "© 2026 Ana Photo"
    assert ex.get(ExifTags.Base.Artist) == "© 2026 Ana Photo"
    sub_exif = ex.get_ifd(ExifTags.IFD.Exif)
    assert sub_exif.get(ExifTags.Base.DateTimeOriginal) == "2026:12:17 10:00:00"
    assert ex.get_ifd(ExifTags.IFD.GPSInfo) == {}
    assert reopened_keep.info.get("icc_profile") is not None

    # 3) Keep GPS when explicitly requested
    out_gps = tmp_path / f"out_gps{ext}"
    save_image_atomic(
        loaded.image,
        out_gps,
        fmt,
        OutputConfig(metadata="keep", keep_gps=True),
        orig_exif_bytes=loaded.exif_bytes,
        icc_profile=loaded.icc_profile,
    )
    gps_ifd = Image.open(out_gps).getexif().get_ifd(ExifTags.IFD.GPSInfo)
    assert gps_ifd.get(1) == "N"


def test_build_exif_bytes_copyright_only():
    exif_bytes = build_exif_bytes(None, "strip", False, "Copyright 2026 Studio")
    assert exif_bytes is not None
    img = Image.new("RGB", (20, 20), "white")
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif_bytes)
    buf.seek(0)
    assert Image.open(buf).getexif().get(ExifTags.Base.Copyright) == "Copyright 2026 Studio"


def test_alpha_preservation_and_flatten():
    rgba = Image.new("RGBA", (40, 40), (255, 0, 0, 128))
    png_bytes = save_image_to_bytes(rgba, "PNG", OutputConfig(preserve_alpha=True))
    assert Image.open(io.BytesIO(png_bytes)).mode == "RGBA"

    jpg_bytes = save_image_to_bytes(
        rgba, "JPEG", OutputConfig(preserve_alpha=True, background="#000000")
    )
    jpg_img = Image.open(io.BytesIO(jpg_bytes))
    assert jpg_img.mode == "RGB"
    # Red (255,0,0) at ~50% over black -> R around 128, G/B near 0
    r, g, b = jpg_img.getpixel((20, 20))
    assert 115 <= r <= 140 and g < 10 and b < 10


def test_save_image_atomic_cleans_up_on_error(tmp_path):
    target_dir = tmp_path / "already_a_dir"
    target_dir.mkdir()
    img = Image.new("RGB", (10, 10), "white")

    with pytest.raises(WatermarkError) as exc:
        save_image_atomic(img, target_dir, "PNG", OutputConfig())
    assert exc.value.code == ErrorCode.WRITE_FAILED.value
    assert list(tmp_path.glob(".swm_*.tmp")) == []


@pytest.mark.skipif(not _HEIC_AVAILABLE, reason="pillow-heif not installed")
def test_heic_open_and_convert(tmp_path):
    import pillow_heif

    heic_path = tmp_path / "sample.heic"
    img = Image.new("RGB", (64, 48), "teal")
    heif_file = pillow_heif.from_pillow(img)
    heif_file.save(heic_path)

    loaded = open_image(heic_path)
    assert loaded.image.size == (64, 48)
    ext, fmt = decide_output_format(heic_path, "same")
    assert (ext, fmt) == (".jpg", "JPEG")
