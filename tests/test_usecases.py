"""End-to-end CLI tests covering the main v0.2 use cases (A, B1, B2, C, D)."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from PIL import ExifTags, Image, ImageCms

from simplewatermark.cli import main


def _save_photo(
    path: Path,
    size: tuple[int, int],
    *,
    fmt: str = "JPEG",
    mode: str = "RGB",
    orientation: int | None = None,
    with_gps: bool = False,
    camera_make: str | None = None,
    with_icc: bool = False,
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    color = (40, 80, 120, 200) if mode == "RGBA" else (40, 80, 120)
    img = Image.new(mode, size, color)
    kwargs: dict[str, object] = {}

    if with_icc:
        srgb = ImageCms.createProfile("sRGB")
        kwargs["icc_profile"] = ImageCms.ImageCmsProfile(srgb).tobytes()

    if orientation is not None or with_gps or camera_make:
        exif = Image.Exif()
        if orientation is not None:
            exif[ExifTags.Base.Orientation] = orientation
        if camera_make:
            exif[ExifTags.Base.Make] = camera_make
            exif[ExifTags.IFD.Exif] = {ExifTags.Base.DateTimeOriginal: "2026:12:17 09:00:00"}
        if with_gps:
            exif[ExifTags.IFD.GPSInfo] = {1: "N", 2: (34.0, 36.0, 12.0)}
        kwargs["exif"] = exif.tobytes()

    img.save(path, format=fmt, **kwargs)
    return path


def test_usecase_a_online_store_25_mixed_products(tmp_path, capsys):
    products = tmp_path / "products"
    # 25 valid mixed photos + 1 broken file
    for i in range(10):
        _save_photo(products / f"portrait_{i:02d}.jpg", (1200, 2000), with_gps=True)
    for i in range(10):
        _save_photo(products / f"landscape_{i:02d}.jpg", (2200, 1400), with_gps=True)
    for i in range(4):
        _save_photo(products / f"cutout_{i:02d}.png", (900, 900), fmt="PNG", mode="RGBA")
    # 1 EXIF-rotated photo: stored 2000x1000, orientation=6 -> 1000x2000 -> scaled 800x1600
    _save_photo(
        products / "exif_rotated.jpg",
        (2000, 1000),
        orientation=6,
        with_gps=True,
    )
    (products / "broken_upload.jpg").write_bytes(b"corrupt data")

    logo = _save_photo(tmp_path / "brand.png", (100, 50), fmt="PNG", mode="RGBA")
    preset = tmp_path / ".watermark.json"
    out_dir = tmp_path / "products_wm"

    assert (
        main([
            "preset",
            "init",
            str(preset),
            "--logo",
            str(logo),
            "--position",
            "bottom-right",
            "--scale",
            "0.18",
            "--scale-basis",
            "longest",
        ])
        == 0
    )
    capsys.readouterr()

    # Dry-run first
    dry_code = main([
        str(products),
        "--preset",
        str(preset),
        "--max-side",
        "1600",
        "--format",
        "webp",
        "--output-dir",
        str(out_dir),
        "--dry-run",
        "--json",
    ])
    assert dry_code == 1
    dry_payload = json.loads(capsys.readouterr().out)
    assert dry_payload["dry_run"] is True
    assert dry_payload["summary"] == {"total": 26, "ok": 25, "skipped": 0, "error": 1}
    assert not out_dir.exists()

    # Real run
    run_code = main([
        str(products),
        "--preset",
        str(preset),
        "--max-side",
        "1600",
        "--format",
        "webp",
        "--output-dir",
        str(out_dir),
        "--json",
    ])
    assert run_code == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["summary"] == {"total": 26, "ok": 25, "skipped": 0, "error": 1}

    with Image.open(out_dir / "exif_rotated_wm.webp") as rotated_out:
        assert rotated_out.format == "WEBP"
        assert rotated_out.size == (800, 1600)
        assert len(rotated_out.getexif()) == 0
        assert rotated_out.getexif().get_ifd(ExifTags.IFD.GPSInfo) == {}


def test_usecase_b1_photographer_proofs_tiled_zip(tmp_path, capsys):
    wedding = tmp_path / "wedding"
    for i in range(4):
        _save_photo(wedding / f"shot_{i}.jpg", (800, 600))
    zip_out = tmp_path / "wedding_proofs.zip"

    code = main([
        str(wedding),
        "--text",
        "PROOF",
        "--tile",
        "--tile-angle",
        "30",
        "--text-scale",
        "0.08",
        "--opacity-pct",
        "25",
        "--max-side",
        "600",
        "--zip",
        str(zip_out),
        "--json",
    ])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["summary"] == {"total": 4, "ok": 4, "skipped": 0, "error": 0}
    with zipfile.ZipFile(zip_out) as zf:
        assert len(zf.namelist()) == 4
        with zf.open("shot_0_wm.jpg") as f, Image.open(f) as sample:
            assert max(sample.size) == 600


def test_usecase_b2_photographer_final_delivery_keeps_exif_copyright_icc_no_gps(tmp_path, capsys):
    final_dir = tmp_path / "wedding" / "final"
    photo = _save_photo(
        final_dir / "portrait.jpg",
        (1000, 800),
        orientation=6,
        camera_make="Nikon",
        with_gps=True,
        with_icc=True,
    )
    sig = _save_photo(tmp_path / "sig.png", (120, 40), fmt="PNG", mode="RGBA")
    delivery = tmp_path / "delivery"

    code = main([
        str(final_dir),
        "--logo",
        str(sig),
        "--position",
        "bottom-right",
        "--scale",
        "0.12",
        "--scale-basis",
        "longest",
        "--opacity-pct",
        "80",
        "--quality",
        "95",
        "--metadata",
        "keep",
        "--copyright",
        "© 2026 Ana Photo",
        "--output-dir",
        str(delivery),
        "--json",
    ])
    assert code == 0
    capsys.readouterr()

    with Image.open(delivery / "portrait_wm.jpg") as out_img:
        # Orientation 6 transposed (1000, 800) -> (800, 1000), not downscaled
        assert out_img.size == (800, 1000)
        assert out_img.info.get("icc_profile") is not None
        ex = out_img.getexif()
        assert ex.get(ExifTags.Base.Make) == "Nikon"
        assert ex.get(ExifTags.Base.Orientation) == 1
        assert ex.get(ExifTags.Base.Copyright) == "© 2026 Ana Photo"
        assert ex.get_ifd(ExifTags.IFD.GPSInfo) == {}
    assert photo.exists()


def test_usecase_c_ai_generated_label(tmp_path, capsys):
    hero = _save_photo(tmp_path / "hero.png", (600, 400), fmt="PNG", mode="RGBA")
    code = main([
        str(hero),
        "--text",
        "Made with AI",
        "--position",
        "bottom-left",
        "--text-scale",
        "0.04",
        "--opacity-pct",
        "70",
        "--json",
    ])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    out_path = Path(payload["items"][0]["output"])
    assert out_path.name == "hero_wm.png"
    with Image.open(out_path) as out_img:
        assert out_img.mode == "RGBA"


def test_usecase_d_document_protection_with_date_template(tmp_path, capsys):
    doc = _save_photo(tmp_path / "id.jpg", (700, 450), with_gps=True)
    code = main([
        str(doc),
        "--text",
        "Only for rental at Pérez Realty – {date}",
        "--tile",
        "--opacity-pct",
        "35",
        "--text-scale",
        "0.05",
        "--json",
    ])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    out_path = Path(payload["items"][0]["output"])
    with Image.open(out_path) as out_img:
        assert len(out_img.getexif()) == 0
        assert out_img.size == (700, 450)
