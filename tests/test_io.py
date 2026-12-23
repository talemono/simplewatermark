"""Tests for image loading, resizing, EXIF/GPS/ICC metadata, and atomic saves."""

from __future__ import annotations

import io
import os
import stat
import warnings
from pathlib import Path

import pytest
from PIL import ExifTags, Image, ImageCms

from simplewatermark.config import OutputConfig
from simplewatermark.errors import ErrorCode, WatermarkError
from simplewatermark.io import (
    _HEIC_AVAILABLE,
    _TIFF_STRUCTURAL_TAGS,
    build_exif_bytes,
    decide_output_format,
    open_image,
    prepare_for_save,
    probe_image_size,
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
    # Must suppress DecompressionBombWarning even under error filter
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with pytest.raises(WatermarkError) as exc:
            open_image(photo, max_pixels=5000)
    assert exc.value.code == ErrorCode.IMAGE_TOO_LARGE.value
    assert Image.MAX_IMAGE_PIXELS == prev_limit

    # Also test > 2 * max_pixels (DecompressionBombError path)
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with pytest.raises(WatermarkError) as exc:
            open_image(photo, max_pixels=1000)
    assert exc.value.code == ErrorCode.IMAGE_TOO_LARGE.value
    assert Image.MAX_IMAGE_PIXELS == prev_limit


def test_probe_image_size_orientation_limits_and_errors(tmp_path, monkeypatch):
    with pytest.raises(WatermarkError) as exc:
        probe_image_size(tmp_path / "missing.jpg")
    assert exc.value.code == ErrorCode.FILE_NOT_FOUND.value

    bad = tmp_path / "bad.jpg"
    bad.write_bytes(b"corrupt")
    with pytest.raises(WatermarkError) as exc:
        probe_image_size(bad)
    assert exc.value.code == ErrorCode.CANNOT_OPEN_IMAGE.value

    photo = tmp_path / "orient6.jpg"
    _make_sample_with_exif_and_icc(photo)
    assert probe_image_size(photo) == (80, 120)

    # Suppresses DecompressionBombWarning and maps limits to IMAGE_TOO_LARGE
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with pytest.raises(WatermarkError) as exc:
            probe_image_size(photo, max_pixels=5000)
        assert exc.value.code == ErrorCode.IMAGE_TOO_LARGE.value
        with pytest.raises(WatermarkError) as exc:
            probe_image_size(photo, max_pixels=1000)
        assert exc.value.code == ErrorCode.IMAGE_TOO_LARGE.value

    # Raising max_pixels above Image.MAX_IMAGE_PIXELS succeeds
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 4000)
    assert probe_image_size(photo, max_pixels=20000) == (80, 120)
    assert Image.MAX_IMAGE_PIXELS == 4000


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
    assert decide_output_format(Path("a.bmp"), "same") == (".bmp", "BMP")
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
    with Image.open(out_strip) as reopened_strip:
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
    with Image.open(out_keep) as reopened_keep:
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
    with Image.open(out_gps) as reopened_gps:
        gps_ifd = reopened_gps.getexif().get_ifd(ExifTags.IFD.GPSInfo)
        assert gps_ifd.get(1) == "N"


@pytest.mark.parametrize("src_mode", ["RGB", "RGBA", "L", "CMYK"])
def test_tiff_metadata_keep_resized_rotated_and_modes(tmp_path, src_mode):
    src = tmp_path / f"src_{src_mode}.tiff"
    exif = Image.Exif()
    exif[ExifTags.Base.Make] = "Leica"
    Image.new(src_mode, (120, 80)).save(src, format="TIFF", exif=exif.tobytes())

    loaded = open_image(src)
    assert loaded.image.size == (120, 80)

    # Resize, rotate 90, convert to RGBA, and save TIFF with metadata=keep
    resized = resize_max_side(loaded.image, 60)  # 60x40
    rotated = resized.rotate(-90, expand=True).convert("RGBA")  # 40x60
    out_tiff = tmp_path / f"out_{src_mode}.tiff"
    save_image_atomic(
        rotated,
        out_tiff,
        "TIFF",
        OutputConfig(metadata="keep"),
        orig_exif_bytes=loaded.exif_bytes,
        icc_profile=loaded.icc_profile,
    )
    with Image.open(out_tiff) as reopened:
        reopened.load()
        assert reopened.size == (40, 60)
        assert reopened.mode == "RGBA"
        ex = reopened.getexif()
        assert ex.get(ExifTags.Base.Make) == "Leica"
        assert ex.get(ExifTags.Base.Orientation) == 1

    # TIFF -> JPEG with metadata=keep must not leak TIFF structural IFD0 tags
    out_jpg = tmp_path / f"out_{src_mode}.jpg"
    save_image_atomic(
        rotated,
        out_jpg,
        "JPEG",
        OutputConfig(metadata="keep"),
        orig_exif_bytes=loaded.exif_bytes,
    )
    with Image.open(out_jpg) as reopened_jpg:
        jpg_exif = reopened_jpg.getexif()
        assert jpg_exif.get(ExifTags.Base.Make) == "Leica"
        assert not (set(jpg_exif.keys()) & _TIFF_STRUCTURAL_TAGS)


def test_tiff_orient6_probe_open_and_metadata_keep(tmp_path):
    src = tmp_path / "orient6.tiff"
    exif = Image.Exif()
    exif[ExifTags.Base.Orientation] = 6  # 120x80 -> 80x120
    exif[ExifTags.Base.Make] = "Hasselblad"
    Image.new("RGB", (120, 80), "navy").save(src, format="TIFF", exif=exif.tobytes())

    assert probe_image_size(src) == (80, 120)
    loaded = open_image(src)
    assert loaded.image.size == (80, 120)

    out_tiff = tmp_path / "orient6_out.tiff"
    save_image_atomic(
        loaded.image.convert("RGBA"),
        out_tiff,
        "TIFF",
        OutputConfig(metadata="keep"),
        orig_exif_bytes=loaded.exif_bytes,
    )
    with Image.open(out_tiff) as reopened:
        reopened.load()
        assert reopened.size == (80, 120)
        ex = reopened.getexif()
        assert ex.get(ExifTags.Base.Make) == "Hasselblad"
        assert ex.get(ExifTags.Base.Orientation) == 1


def test_open_image_corrupt_exif_falls_back_gracefully(tmp_path, monkeypatch):
    photo = tmp_path / "photo.jpg"
    Image.new("RGB", (32, 24), "green").save(photo, format="JPEG")

    def _boom_getexif(self):
        raise ValueError("corrupt exif table")

    monkeypatch.setattr(Image.Image, "getexif", _boom_getexif)
    loaded = open_image(photo)
    assert loaded.image.size == (32, 24)
    assert loaded.exif_bytes is None


def test_non_rgb_icc_profiles_are_stripped(tmp_path):
    fake_cmyk_icc = b"\x00" * 16 + b"CMYK" + b"\x00" * 64
    fake_gray_icc = b"\x00" * 16 + b"GRAY" + b"\x00" * 64

    cmyk_path = tmp_path / "cmyk.jpg"
    Image.new("CMYK", (32, 32), (0, 255, 255, 0)).save(
        cmyk_path, format="JPEG", icc_profile=fake_cmyk_icc
    )
    loaded = open_image(cmyk_path)
    assert loaded.icc_profile is None

    # Direct save calls also refuse to attach non-RGB ICC profiles
    rgb_img = Image.new("RGB", (32, 32), "red")
    raw_bytes = save_image_to_bytes(
        rgb_img, "JPEG", OutputConfig(), icc_profile=fake_gray_icc
    )
    with Image.open(io.BytesIO(raw_bytes)) as reopened:
        assert reopened.info.get("icc_profile") is None


def test_bmp_and_exotic_modes_prepare_and_save(tmp_path):
    bmp_path = tmp_path / "sample.bmp"
    Image.new("RGB", (30, 20), (10, 20, 30)).save(bmp_path, format="BMP")
    loaded = open_image(bmp_path)
    assert loaded.image.size == (30, 20)

    out_bmp = tmp_path / "out.bmp"
    save_image_atomic(
        Image.new("RGBA", (30, 20), (255, 0, 0, 128)),
        out_bmp,
        "BMP",
        OutputConfig(background="#000000"),
    )
    with Image.open(out_bmp) as reopened_bmp:
        assert reopened_bmp.mode == "RGB"
        r, g, b = reopened_bmp.getpixel((15, 10))
        assert 120 <= r <= 136 and g == 0 and b == 0

    # Alpha-bearing LA/PA/RGBa/P+transparency flatten cleanly to JPEG/BMP using background
    la_img = Image.new("LA", (16, 16), (200, 128))
    pa_img = Image.new("PA", (16, 16), (10, 128))
    rgba_pre = Image.new("RGBa", (16, 16), (100, 0, 0, 128))
    p_trans = Image.new("P", (16, 16), 0)
    p_trans.info["transparency"] = 0
    for img in (la_img, pa_img, rgba_pre, p_trans):
        for fmt in ("JPEG", "BMP", "PNG", "WEBP", "TIFF"):
            data = save_image_to_bytes(img, fmt, OutputConfig(background="#00FF00"))
            with Image.open(io.BytesIO(data)) as out:
                out.load()

    # Non-RGB non-alpha modes save cleanly across all formats
    for mode in ("CMYK", "L", "1", "I;16"):
        img = Image.new(mode, (16, 16))
        for fmt in ("JPEG", "BMP", "PNG", "WEBP", "TIFF"):
            prepared = prepare_for_save(img, fmt, preserve_alpha=True, background="#FFFFFF")
            assert prepared.size == (16, 16)
            data = save_image_to_bytes(img, fmt, OutputConfig())
            with Image.open(io.BytesIO(data)) as out:
                out.load()


def test_encoder_value_error_mapped_to_write_failed(tmp_path):
    # >16,383 px triggers WebP ValueError in Pillow
    too_wide = Image.new("RGB", (16384, 2), "white")
    with pytest.raises(WatermarkError) as exc_bytes:
        save_image_to_bytes(too_wide, "WEBP", OutputConfig())
    assert exc_bytes.value.code == ErrorCode.WRITE_FAILED.value

    out_webp = tmp_path / "too_wide.webp"
    with pytest.raises(WatermarkError) as exc_atomic:
        save_image_atomic(too_wide, out_webp, "WEBP", OutputConfig())
    assert exc_atomic.value.code == ErrorCode.WRITE_FAILED.value
    assert not out_webp.exists()
    assert list(tmp_path.glob(".swm_*.tmp")) == []


def test_save_image_atomic_applies_umask_permissions(tmp_path):
    if os.name != "posix":
        pytest.skip("POSIX permissions test")
    out_file = tmp_path / "perms.png"
    save_image_atomic(Image.new("RGB", (10, 10), "white"), out_file, "PNG", OutputConfig())
    cur_umask = os.umask(0o077)
    os.umask(cur_umask)
    expected_mode = 0o666 & ~cur_umask
    actual_mode = stat.S_IMODE(out_file.stat().st_mode)
    assert actual_mode == expected_mode


def test_build_exif_bytes_copyright_only():
    exif_bytes = build_exif_bytes(None, "strip", False, "Copyright 2026 Studio")
    assert exif_bytes is not None
    img = Image.new("RGB", (20, 20), "white")
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif_bytes)
    buf.seek(0)
    with Image.open(buf) as opened:
        assert opened.getexif().get(ExifTags.Base.Copyright) == "Copyright 2026 Studio"


def test_alpha_preservation_and_flatten():
    rgba = Image.new("RGBA", (40, 40), (255, 0, 0, 128))
    png_bytes = save_image_to_bytes(rgba, "PNG", OutputConfig(preserve_alpha=True))
    with Image.open(io.BytesIO(png_bytes)) as png_img:
        assert png_img.mode == "RGBA"

    jpg_bytes = save_image_to_bytes(
        rgba, "JPEG", OutputConfig(preserve_alpha=True, background="#000000")
    )
    with Image.open(io.BytesIO(jpg_bytes)) as jpg_img:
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
