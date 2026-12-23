"""Scale and memory tests (marked slow; excluded from quick default runs)."""

from __future__ import annotations

import tracemalloc
import zipfile

import pytest
from PIL import Image

from simplewatermark.batch import process_batch
from simplewatermark.config import OutputConfig, WatermarkConfig

pytestmark = pytest.mark.slow


def test_scale_1000_images_streaming_to_zip(tmp_path):
    src = tmp_path / "many"
    src.mkdir()
    sample = Image.new("RGB", (64, 64), (30, 90, 150))
    for i in range(1000):
        sample.save(src / f"img_{i:04d}.jpg", format="JPEG", quality=75)

    logo_path = tmp_path / "logo.png"
    Image.new("RGBA", (32, 16), (255, 255, 255, 200)).save(logo_path)

    zip_out = tmp_path / "many_wm.zip"
    wm = WatermarkConfig(mode="logo", logo=logo_path, scale=0.25, scale_basis="longest")
    out = OutputConfig(format="jpg", quality=80)

    tracemalloc.start()
    try:
        res = process_batch([str(src)], wm, out, zip_path=zip_out, summary_only=True)
        _, peak_bytes = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert res.total == 1000
    assert res.ok == 1000
    assert res.error == 0
    assert res.items == []
    assert peak_bytes < 60 * 1024 * 1024

    with zipfile.ZipFile(zip_out) as zf:
        assert len(zf.namelist()) == 1000


def test_scale_50mp_photo_single_and_tiled(tmp_path):
    # 8000 x 6250 = 50,000,000 pixels (~50 MP)
    src = tmp_path / "huge_50mp.jpg"
    Image.new("RGB", (8000, 6250), (80, 100, 120)).save(src, format="JPEG", quality=80)

    logo_path = tmp_path / "sig.png"
    Image.new("RGBA", (120, 40), (255, 255, 255, 220)).save(logo_path)

    out_single = tmp_path / "huge_single.jpg"
    res_single = process_batch(
        [str(src)],
        WatermarkConfig(mode="logo", logo=logo_path, scale=0.12, scale_basis="longest"),
        OutputConfig(quality=90),
        output_file=out_single,
    )
    assert res_single.ok == 1
    with Image.open(out_single) as img_single:
        assert img_single.size == (8000, 6250)

    out_tiled = tmp_path / "huge_tiled.jpg"
    res_tiled = process_batch(
        [str(src)],
        WatermarkConfig(
            mode="text",
            text="PROOF",
            tile=True,
            tile_angle=30.0,
            tile_spacing=1.5,
            text_scale=0.08,
            opacity=80,
        ),
        OutputConfig(quality=85),
        output_file=out_tiled,
    )
    assert res_tiled.ok == 1
    with Image.open(out_tiled) as img_tiled:
        assert img_tiled.size == (8000, 6250)
