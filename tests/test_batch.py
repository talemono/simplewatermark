"""Tests for streaming batch discovery, output naming, ZIP deduplication, and safety."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest
from PIL import Image

from simplewatermark.batch import discover_inputs, process_batch
from simplewatermark.config import OutputConfig, WatermarkConfig
from simplewatermark.errors import ErrorCode, WatermarkError


def _make_img(path: Path, size: tuple[int, int] = (100, 80), color: str = "blue") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path)
    return path


def test_discover_inputs_dirs_recursive_hidden_and_globs(tmp_path):
    _make_img(tmp_path / "a.jpg")
    _make_img(tmp_path / ".hidden.jpg")
    _make_img(tmp_path / "sub" / "b.png")
    _make_img(tmp_path / ".hidden_dir" / "c.jpg")
    (tmp_path / "readme.txt").write_text("ignore", encoding="utf-8")

    non_rec = discover_inputs([str(tmp_path)], recursive=False)
    assert [d.path.name for d in non_rec] == ["a.jpg"]

    rec = discover_inputs([str(tmp_path)], recursive=True)
    assert [d.path.name for d in rec] == ["a.jpg", "b.png"]

    globbed = discover_inputs([str(tmp_path / "*.jpg")])
    assert [d.path.name for d in globbed] == ["a.jpg"]


def test_process_batch_no_inputs_raises(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(WatermarkError) as exc:
        process_batch(
            [str(empty)],
            WatermarkConfig(mode="text", text="Hi"),
            OutputConfig(),
        )
    assert exc.value.code == ErrorCode.NO_INPUTS.value


def test_process_batch_output_dir_preserves_subdirs(tmp_path):
    src = tmp_path / "photos"
    _make_img(src / "one.jpg")
    _make_img(src / "nested" / "two.png")
    out_dir = tmp_path / "out"

    res = process_batch(
        [str(src)],
        WatermarkConfig(mode="text", text="Brand"),
        OutputConfig(),
        output_dir=out_dir,
        recursive=True,
    )
    assert res.total == 2
    assert res.ok == 2
    assert (out_dir / "one_wm.jpg").is_file()
    assert (out_dir / "nested" / "two_wm.png").is_file()


def test_process_batch_zip_deduplicates_collisions(tmp_path):
    d1 = tmp_path / "d1"
    d2 = tmp_path / "d2"
    _make_img(d1 / "photo.jpg", color="red")
    _make_img(d2 / "photo.jpg", color="green")
    zip_out = tmp_path / "bundle.zip"

    res = process_batch(
        [str(d1), str(d2)],
        WatermarkConfig(mode="text", text="#{index}"),
        OutputConfig(),
        zip_path=zip_out,
    )
    assert res.ok == 2
    assert zip_out.is_file()
    with zipfile.ZipFile(zip_out) as zf:
        names = zf.namelist()
    assert names == ["photo_wm.jpg", "photo_wm-1.jpg"]


def test_process_batch_on_exists_policies(tmp_path):
    img = _make_img(tmp_path / "item.jpg")
    wm = WatermarkConfig(mode="text", text="Test")

    # First run creates item_wm.jpg
    res1 = process_batch([str(img)], wm, OutputConfig())
    assert res1.ok == 1
    out_file = tmp_path / "item_wm.jpg"
    assert out_file.is_file()

    # Default error
    res_err = process_batch([str(img)], wm, OutputConfig(on_exists="error"))
    assert res_err.error == 1
    assert res_err.items[0].code == ErrorCode.OUTPUT_EXISTS.value

    # Skip
    res_skip = process_batch([str(img)], wm, OutputConfig(on_exists="skip"))
    assert res_skip.skipped == 1
    assert res_skip.items[0].status == "skipped"

    # Overwrite
    res_ov = process_batch([str(img)], wm, OutputConfig(on_exists="overwrite"))
    assert res_ov.ok == 1


def test_process_batch_refuses_to_overwrite_input(tmp_path):
    img = _make_img(tmp_path / "photo.jpg")
    wm = WatermarkConfig(mode="text", text="Test")

    res1 = process_batch(
        [str(img)],
        wm,
        OutputConfig(on_exists="overwrite"),
        output_file=img,
    )
    assert res1.error == 1
    assert res1.items[0].code == ErrorCode.WOULD_OVERWRITE_INPUT.value

    res2 = process_batch(
        [str(img)],
        wm,
        OutputConfig(suffix="", on_exists="overwrite"),
    )
    assert res2.error == 1
    assert res2.items[0].code == ErrorCode.WOULD_OVERWRITE_INPUT.value


def test_process_batch_broken_image_does_not_abort_batch(tmp_path):
    src = tmp_path / "mix"
    _make_img(src / "01_good.jpg")
    (src / "02_broken.jpg").write_bytes(b"corrupt")
    _make_img(src / "03_good.png")
    out_dir = tmp_path / "out"

    res = process_batch(
        [str(src)],
        WatermarkConfig(mode="text", text="Mark"),
        OutputConfig(),
        output_dir=out_dir,
    )
    assert res.total == 3
    assert res.ok == 2
    assert res.error == 1
    statuses = {Path(item.input).name: item for item in res.items}
    assert statuses["01_good.jpg"].status == "ok"
    assert statuses["02_broken.jpg"].status == "error"
    assert statuses["02_broken.jpg"].code == ErrorCode.CANNOT_OPEN_IMAGE.value
    assert statuses["03_good.png"].status == "ok"


def test_process_batch_dry_run_writes_nothing(tmp_path):
    src = tmp_path / "photos"
    _make_img(src / "a.jpg", size=(200, 100))
    (src / "bad.jpg").write_bytes(b"not valid")
    out_dir = tmp_path / "planned_out"

    res = process_batch(
        [str(src)],
        WatermarkConfig(mode="text", text="Mark", rotate=90),
        OutputConfig(max_side=100),
        output_dir=out_dir,
        dry_run=True,
    )
    assert res.dry_run is True
    assert res.ok == 1
    assert res.error == 1
    assert not out_dir.exists()
    ok_item = next(i for i in res.items if i.status == "ok")
    # 200x100 -> max_side 100 => 100x50 -> rotate 90 => 50x100
    assert (ok_item.width, ok_item.height) == (50, 100)
