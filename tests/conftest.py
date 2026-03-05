"""Shared pytest fixtures for simplewatermark tests."""

import pytest
from PIL import Image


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
