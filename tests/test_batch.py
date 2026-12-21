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


def test_process_batch_blocks_cross_item_and_logo_overwrites(tmp_path):
    # Case 1: a.jpg + a_wm.jpg in-place with --on-exists overwrite
    src = tmp_path / "inplace"
    a_jpg = _make_img(src / "a.jpg", color="red")
    a_wm_jpg = _make_img(src / "a_wm.jpg", color="green")
    orig_bytes = a_wm_jpg.read_bytes()

    res = process_batch(
        [str(src)],
        WatermarkConfig(mode="text", text="Mark"),
        OutputConfig(on_exists="overwrite"),
    )
    by_name = {Path(item.input).name: item for item in res.items}
    assert by_name["a.jpg"].status == "error"
    assert by_name["a.jpg"].code == ErrorCode.WOULD_OVERWRITE_INPUT.value
    assert by_name["a_wm.jpg"].status == "ok"
    assert a_wm_jpg.read_bytes() == orig_bytes
    assert a_jpg.exists()

    # Case 2: logo file itself cannot be overwritten as output
    logo_dir = tmp_path / "logo_case"
    photo = _make_img(logo_dir / "pic.png", color="blue")
    logo = _make_img(logo_dir / "pic_wm.png", size=(30, 30), color="white")
    logo_bytes = logo.read_bytes()

    res_logo = process_batch(
        [str(photo)],
        WatermarkConfig(mode="logo", logo=logo),
        OutputConfig(on_exists="overwrite"),
    )
    assert res_logo.error == 1
    assert res_logo.items[0].code == ErrorCode.WOULD_OVERWRITE_INPUT.value
    assert logo.read_bytes() == logo_bytes

    # Case 3: symlinked -o pointing to an input is blocked
    link_out = tmp_path / "link_to_pic.png"
    link_out.symlink_to(photo)
    res_link = process_batch(
        [str(photo)],
        WatermarkConfig(mode="text", text="Mark"),
        OutputConfig(on_exists="overwrite"),
        output_file=link_out,
    )
    assert res_link.error == 1
    assert res_link.items[0].code == ErrorCode.WOULD_OVERWRITE_INPUT.value


def test_discover_inputs_literal_brackets_and_unreadable_dir(tmp_path, monkeypatch):
    # Literal file and directory containing '[' and ']' must not be treated as globs
    bracket_file = _make_img(tmp_path / "photo_[1].jpg")
    bracket_dir = tmp_path / "album[2026]"
    _make_img(bracket_dir / "shot_[2].png")

    found_file = discover_inputs([str(bracket_file)])
    assert [d.path for d in found_file] == [bracket_file]

    found_dir = discover_inputs([str(bracket_dir)])
    assert [d.path.name for d in found_dir] == ["shot_[2].png"]

    # Unreadable directory OSError is wrapped cleanly in WatermarkError
    unreadable = tmp_path / "locked"
    unreadable.mkdir()

    def _raise_perm(self):
        raise PermissionError("Permission denied")

    monkeypatch.setattr(Path, "iterdir", _raise_perm)
    with pytest.raises(WatermarkError) as exc:
        discover_inputs([str(unreadable)])
    assert exc.value.code == ErrorCode.CANNOT_OPEN_IMAGE.value


def test_process_batch_empty_zip_does_not_clobber_existing(tmp_path):
    bad = tmp_path / "broken.jpg"
    bad.write_bytes(b"not an image")

    # Existing precious ZIP must stay intact when all batch items fail
    precious = tmp_path / "precious.zip"
    with zipfile.ZipFile(precious, "w") as zf:
        zf.writestr("important.txt", "keep me")

    res = process_batch(
        [str(bad)],
        WatermarkConfig(mode="text", text="Mark"),
        OutputConfig(on_exists="overwrite"),
        zip_path=precious,
    )
    assert res.ok == 0
    assert res.error == 1
    assert res.zip_path is None
    with zipfile.ZipFile(precious) as zf:
        assert zf.namelist() == ["important.txt"]
        assert zf.read("important.txt") == b"keep me"

    # Fresh ZIP path must not leave behind an empty 22-byte ZIP
    fresh = tmp_path / "fresh.zip"
    res_fresh = process_batch(
        [str(bad)],
        WatermarkConfig(mode="text", text="Mark"),
        OutputConfig(),
        zip_path=fresh,
    )
    assert res_fresh.ok == 0
    assert res_fresh.zip_path is None
    assert not fresh.exists()


def test_process_batch_dry_run_parity_rotate_max_side_and_max_pixels(tmp_path, monkeypatch):
    # Odd max_side rounding: 200x101 -> max_side 100 => 100x51 (not 100x50)
    odd_img = _make_img(tmp_path / "odd.jpg", size=(200, 101))
    out_odd = tmp_path / "odd_out.jpg"
    wm_none = WatermarkConfig(mode="text", text="Hi")
    cfg_odd = OutputConfig(max_side=100)

    dry_odd = process_batch([str(odd_img)], wm_none, cfg_odd, output_file=out_odd, dry_run=True)
    real_odd = process_batch([str(odd_img)], wm_none, cfg_odd, output_file=out_odd, dry_run=False)
    assert dry_odd.ok == 1 and real_odd.ok == 1
    assert (dry_odd.items[0].width, dry_odd.items[0].height) == (100, 51)
    assert (dry_odd.items[0].width, dry_odd.items[0].height) == (
        real_odd.items[0].width,
        real_odd.items[0].height,
    )

    # Non-90 degree rotation: 200x100 with rotate=45 and 1920x1080 with max_side=1000 & rotate=45
    rot_img = _make_img(tmp_path / "rot.jpg", size=(1920, 1080))
    out_rot = tmp_path / "rot_out.jpg"
    wm_rot = WatermarkConfig(mode="text", text="Hi", rotate=45)
    cfg_rot = OutputConfig(max_side=1000)

    dry_rot = process_batch([str(rot_img)], wm_rot, cfg_rot, output_file=out_rot, dry_run=True)
    real_rot = process_batch([str(rot_img)], wm_rot, cfg_rot, output_file=out_rot, dry_run=False)
    assert dry_rot.ok == 1 and real_rot.ok == 1
    assert (dry_rot.items[0].width, dry_rot.items[0].height) == (
        real_rot.items[0].width,
        real_rot.items[0].height,
    )

    # Raised max_pixels above Image.MAX_IMAGE_PIXELS succeeds in both dry-run and real run
    big = _make_img(tmp_path / "big.jpg", size=(120, 80))  # 9,600 px
    out_big = tmp_path / "big_out.jpg"
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 4000)
    dry_big = process_batch(
        [str(big)],
        wm_none,
        OutputConfig(max_pixels=20000),
        output_file=out_big,
        dry_run=True,
    )
    real_big = process_batch(
        [str(big)],
        wm_none,
        OutputConfig(max_pixels=20000),
        output_file=out_big,
        dry_run=False,
    )
    assert dry_big.ok == 1 and real_big.ok == 1
    assert (dry_big.items[0].width, dry_big.items[0].height) == (120, 80)


def test_process_batch_intra_batch_output_collisions_dry_and_real(tmp_path):
    d1 = tmp_path / "c1"
    d2 = tmp_path / "c2"
    _make_img(d1 / "dup.jpg", color="red")
    _make_img(d2 / "dup.jpg", color="blue")
    wm = WatermarkConfig(mode="text", text="Hi")

    # Default (error) and overwrite both flag intra-batch collision in dry-run and real run
    for policy in ("error", "overwrite"):
        out_dir = tmp_path / f"out_{policy}"
        dry = process_batch(
            [str(d1), str(d2)],
            wm,
            OutputConfig(on_exists=policy),
            output_dir=out_dir,
            dry_run=True,
        )
        assert dry.ok == 1
        assert dry.error == 1
        assert dry.items[1].code == ErrorCode.OUTPUT_EXISTS.value
        assert not out_dir.exists()

        real = process_batch(
            [str(d1), str(d2)],
            wm,
            OutputConfig(on_exists=policy),
            output_dir=out_dir,
            dry_run=False,
        )
        assert real.ok == 1
        assert real.error == 1
        assert real.items[1].code == ErrorCode.OUTPUT_EXISTS.value

    # Skip policy skips the colliding second item in both dry-run and real run
    out_skip = tmp_path / "out_skip"
    dry_skip = process_batch(
        [str(d1), str(d2)],
        wm,
        OutputConfig(on_exists="skip"),
        output_dir=out_skip,
        dry_run=True,
    )
    real_skip = process_batch(
        [str(d1), str(d2)],
        wm,
        OutputConfig(on_exists="skip"),
        output_dir=out_skip,
        dry_run=False,
    )
    assert (dry_skip.ok, dry_skip.skipped, dry_skip.error) == (1, 1, 0)
    assert (real_skip.ok, real_skip.skipped, real_skip.error) == (1, 1, 0)


def test_process_batch_zip_recursive_subdirs_dry_run_and_policies(tmp_path):
    src = tmp_path / "wedding"
    _make_img(src / "ceremony" / "001.jpg", color="red")
    _make_img(src / "reception" / "001.jpg", color="green")
    zip_out = tmp_path / "album.zip"
    wm = WatermarkConfig(mode="text", text="PROOF")

    # Dry-run with --zip --recursive writes nothing and reports POSIX arcnames
    dry = process_batch(
        [str(src)],
        wm,
        OutputConfig(),
        zip_path=zip_out,
        recursive=True,
        dry_run=True,
    )
    assert dry.ok == 2
    assert not zip_out.exists()
    assert [i.output for i in dry.items] == [
        "ceremony/001_wm.jpg",
        "reception/001_wm.jpg",
    ]

    # Real run preserves subdirectories inside ZIP
    real = process_batch(
        [str(src)],
        wm,
        OutputConfig(),
        zip_path=zip_out,
        recursive=True,
    )
    assert real.ok == 2
    with zipfile.ZipFile(zip_out) as zf:
        assert zf.namelist() == ["ceremony/001_wm.jpg", "reception/001_wm.jpg"]

    # Existing ZIP with on_exists="error" raises OUTPUT_EXISTS
    with pytest.raises(WatermarkError) as exc:
        process_batch(
            [str(src)],
            wm,
            OutputConfig(on_exists="error"),
            zip_path=zip_out,
            recursive=True,
        )
    assert exc.value.code == ErrorCode.OUTPUT_EXISTS.value

    # Existing ZIP with on_exists="skip" skips all items and reports arcname
    skipped = process_batch(
        [str(src)],
        wm,
        OutputConfig(on_exists="skip"),
        zip_path=zip_out,
        recursive=True,
    )
    assert skipped.skipped == 2
    assert [i.output for i in skipped.items] == [
        "ceremony/001_wm.jpg",
        "reception/001_wm.jpg",
    ]

    # Existing ZIP with on_exists="overwrite" replaces the archive
    overwritten = process_batch(
        [str(src)],
        wm,
        OutputConfig(on_exists="overwrite"),
        zip_path=zip_out,
        recursive=True,
    )
    assert overwritten.ok == 2

    # Failed item must not burn an arcname for a subsequent colliding valid item
    d_bad = tmp_path / "bad_dir"
    d_good = tmp_path / "good_dir"
    d_bad.mkdir()
    (d_bad / "same.jpg").write_bytes(b"corrupt")
    _make_img(d_good / "same.jpg")
    zip_noburn = tmp_path / "noburn.zip"
    res_noburn = process_batch(
        [str(d_bad), str(d_good)],
        wm,
        OutputConfig(),
        zip_path=zip_noburn,
    )
    assert res_noburn.ok == 1
    assert res_noburn.error == 1
    with zipfile.ZipFile(zip_noburn) as zf:
        assert zf.namelist() == ["same_wm.jpg"]


def test_process_batch_preflight_path_types_and_oversized_logo(tmp_path, monkeypatch):
    img = _make_img(tmp_path / "a.jpg")
    existing_dir = tmp_path / "some_dir"
    existing_dir.mkdir()
    existing_file = tmp_path / "some_file"
    existing_file.write_text("hi", encoding="utf-8")

    with pytest.raises(WatermarkError) as exc_dir:
        process_batch(
            [str(img)],
            WatermarkConfig(mode="text", text="Hi"),
            OutputConfig(on_exists="overwrite"),
            output_file=existing_dir,
            dry_run=True,
        )
    assert exc_dir.value.code == ErrorCode.WRITE_FAILED.value

    with pytest.raises(WatermarkError) as exc_file:
        process_batch(
            [str(img)],
            WatermarkConfig(mode="text", text="Hi"),
            OutputConfig(),
            output_dir=existing_file,
        )
    assert exc_file.value.code == ErrorCode.WRITE_FAILED.value

    # Oversized logo triggers clean IMAGE_TOO_LARGE instead of uncaught DecompressionBombError
    logo = _make_img(tmp_path / "huge_logo.png", size=(100, 100))  # 10,000 px
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 2000)
    with pytest.raises(WatermarkError) as exc_logo:
        process_batch(
            [str(img)],
            WatermarkConfig(mode="logo", logo=logo),
            OutputConfig(),
        )
    assert exc_logo.value.code == ErrorCode.IMAGE_TOO_LARGE.value


def test_process_batch_per_item_oserror_does_not_report_zip_none(tmp_path):
    img = _make_img(tmp_path / "a.jpg")
    res = process_batch(
        [str(img)],
        WatermarkConfig(mode="text", text="Hi"),
        OutputConfig(suffix="x" * 300),
    )
    assert res.error == 1
    assert res.items[0].code == ErrorCode.WRITE_FAILED.value
    assert "ZIP" not in (res.items[0].message or "")
