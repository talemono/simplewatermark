"""Shared pytest fixtures for simplewatermark tests."""

from pathlib import Path

import pytest
from PIL import Image
import fitz  # PyMuPDF


@pytest.fixture
def sample_image():
    """A small RGB image for watermark tests (200x100, white)."""
    return Image.new("RGB", (200, 100), "white")


@pytest.fixture
def logo_path(tmp_path):
    """A small PNG logo file on disk for logo watermark tests."""
    logo = Image.new("RGBA", (20, 20), (255, 255, 255, 200))
    path = tmp_path / "logo.png"
    logo.save(path)
    return path


@pytest.fixture
def sample_pdf_path(tmp_path: Path) -> Path:
    """Single-page PDF with visible text."""
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)  # A4
    page.insert_text((72, 72), "Sample PDF content", fontsize=24)
    path = tmp_path / "sample.pdf"
    doc.save(path)
    doc.close()
    return path


@pytest.fixture
def sample_multipage_pdf_path(tmp_path: Path) -> Path:
    """Three-page PDF with simple text on each page."""
    doc = fitz.open()
    for i in range(3):
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 72), f"Page {i + 1}", fontsize=24)
    path = tmp_path / "multi.pdf"
    doc.save(path)
    doc.close()
    return path


@pytest.fixture
def encrypted_pdf_path(tmp_path: Path) -> Path:
    """Password-protected PDF for error handling tests."""
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 72), "Secret", fontsize=24)
    path = tmp_path / "encrypted.pdf"
    # set a simple password; requires password to open later
    doc.save(path, encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw="owner", user_pw="user")
    doc.close()
    return path
