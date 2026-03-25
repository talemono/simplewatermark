import io
from pathlib import Path

import fitz  # PyMuPDF

from simplewatermark.pdf_core import (
    calculate_pdf_position,
    add_text_watermark_pdf,
    add_logo_watermark_pdf,
)


def test_calculate_pdf_position_variants():
    w, h = 200.0, 100.0
    ow, oh = 40.0, 20.0
    margin = 10.0

    assert calculate_pdf_position(w, h, ow, oh, "top-left", margin) == (margin, margin)
    assert calculate_pdf_position(w, h, ow, oh, "top-right", margin) == (
        w - ow - margin,
        margin,
    )
    assert calculate_pdf_position(w, h, ow, oh, "bottom-left", margin) == (
        margin,
        h - oh - margin,
    )
    # nuevos modos
    tx, ty = calculate_pdf_position(w, h, ow, oh, "top-center", margin)
    assert tx == (w - ow) / 2.0 and ty == margin
    mx, my = calculate_pdf_position(w, h, ow, oh, "middle-left", margin)
    assert mx == margin and my == (h - oh) / 2.0
    bx, by = calculate_pdf_position(w, h, ow, oh, "bottom-center", margin)
    assert bx == (w - ow) / 2.0 and by == (h - oh - margin)
    cx, cy = calculate_pdf_position(w, h, ow, oh, "center", margin)
    assert cx == (w - ow) / 2.0
    assert cy == (h - oh) / 2.0


def test_add_text_watermark_pdf_overlay_and_underlay(sample_pdf_path, tmp_path):
    src = sample_pdf_path
    out_overlay = tmp_path / "out_overlay.pdf"
    out_underlay = tmp_path / "out_underlay.pdf"

    add_text_watermark_pdf(
        input_path=src,
        output_path=out_overlay,
        text="WM",
        position="bottom-right",
        opacity=0.5,
        margin=10.0,
        font_size=16.0,
        color="#FF0000",
        mode="overlay",
    )
    add_text_watermark_pdf(
        input_path=src,
        output_path=out_underlay,
        text="WM",
        position="bottom-right",
        opacity=0.5,
        margin=10.0,
        font_size=16.0,
        color="#FF0000",
        mode="underlay",
    )

    assert out_overlay.is_file()
    assert out_underlay.is_file()

    # Ambos deben ser PDFs válidos con al menos 1 página
    doc_overlay = fitz.open(out_overlay)
    doc_underlay = fitz.open(out_underlay)
    assert len(doc_overlay) == 1
    assert len(doc_underlay) == 1
    # get_text no debe fallar
    assert doc_overlay[0].get_text()
    assert doc_underlay[0].get_text()
    doc_overlay.close()
    doc_underlay.close()


def test_add_logo_watermark_pdf_overlay_and_underlay(
    sample_pdf_path, logo_path, tmp_path
):
    src = sample_pdf_path
    out_overlay = tmp_path / "out_logo_overlay.pdf"
    out_underlay = tmp_path / "out_logo_underlay.pdf"

    add_logo_watermark_pdf(
        input_path=src,
        output_path=out_overlay,
        logo_path=logo_path,
        position="bottom-right",
        opacity=0.5,
        margin=10.0,
        scale=0.25,
        scale_basis="width",
        mode="overlay",
    )
    add_logo_watermark_pdf(
        input_path=src,
        output_path=out_underlay,
        logo_path=logo_path,
        position="bottom-right",
        opacity=0.5,
        margin=10.0,
        scale=0.25,
        scale_basis="width",
        mode="underlay",
    )

    assert out_overlay.is_file()
    assert out_underlay.is_file()

    doc_overlay = fitz.open(out_overlay)
    doc_underlay = fitz.open(out_underlay)
    assert len(doc_overlay) == 1
    assert len(doc_underlay) == 1
    doc_overlay.close()
    doc_underlay.close()


def test_add_text_watermark_pdf_multipage(sample_multipage_pdf_path, tmp_path):
    src = sample_multipage_pdf_path
    out_path = tmp_path / "multi_out.pdf"

    add_text_watermark_pdf(
        input_path=src,
        output_path=out_path,
        text="WM",
        mode="overlay",
    )

    assert out_path.is_file()
    orig_doc = fitz.open(src)
    out_doc = fitz.open(out_path)
    assert len(out_doc) == len(orig_doc)
    orig_doc.close()
    out_doc.close()


def test_encrypted_pdf_raises_value_error(encrypted_pdf_path, tmp_path):
    src = encrypted_pdf_path
    out_path = tmp_path / "enc_out.pdf"

    try:
        add_text_watermark_pdf(
            input_path=src,
            output_path=out_path,
            text="WM",
        )
    except ValueError:
        pass
    else:
        raise AssertionError("Expected ValueError for encrypted PDF")


def test_logo_with_alpha_pdf(sample_pdf_path, logo_path, tmp_path):
    """Logo con canal alpha no debe fallar y debe generar PDF válido."""
    src = sample_pdf_path
    out_path = tmp_path / "logo_alpha.pdf"

    add_logo_watermark_pdf(
        input_path=src,
        output_path=out_path,
        logo_path=logo_path,
        opacity=0.5,
    )

    assert out_path.is_file()
    doc = fitz.open(out_path)
    assert len(doc) >= 1
    # get_text no debe fallar
    assert doc[0].get_text()
    doc.close()

