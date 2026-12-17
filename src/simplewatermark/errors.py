"""Stable error codes and exception types for SimpleWatermark."""

from __future__ import annotations

from enum import Enum


class ErrorCode(str, Enum):
    """Machine-readable error codes emitted in JSON output and exceptions."""

    INVALID_ARGUMENTS = "invalid_arguments"
    INVALID_COLOR = "invalid_color"
    INVALID_TEMPLATE = "invalid_template"
    INVALID_PRESET = "invalid_preset"
    FILE_NOT_FOUND = "file_not_found"
    LOGO_NOT_FOUND = "logo_not_found"
    FONT_NOT_FOUND = "font_not_found"
    CANNOT_OPEN_IMAGE = "cannot_open_image"
    UNSUPPORTED_FORMAT = "unsupported_format"
    IMAGE_TOO_LARGE = "image_too_large"
    OUTPUT_EXISTS = "output_exists"
    WOULD_OVERWRITE_INPUT = "would_overwrite_input"
    WRITE_FAILED = "write_failed"
    NO_INPUTS = "no_inputs"


class WatermarkError(Exception):
    """Base exception carrying a stable error code and human-readable message."""

    def __init__(self, code: ErrorCode | str, message: str) -> None:
        self.code: str = code.value if isinstance(code, ErrorCode) else str(code)
        self.message: str = message
        super().__init__(message)


class WatermarkValueError(WatermarkError, ValueError):
    """Validation error that is both a WatermarkError and a ValueError."""
