"""SimpleWatermark: fast, local watermarking for photos (CLI, Python API, and optional GUI)."""

from __future__ import annotations

from .batch import BatchResult, ItemResult, process_batch
from .config import OutputConfig, Preset, WatermarkConfig, load_preset, save_preset
from .core import (
    add_logo_watermark,
    add_logo_watermark_prepared,
    add_text_watermark,
    calculate_position,
    prepare_logo_for_image,
)
from .errors import ErrorCode, WatermarkError, WatermarkValueError
from .render import apply_watermark

__version__ = "0.2.0"

__all__ = [
    "BatchResult",
    "ErrorCode",
    "ItemResult",
    "OutputConfig",
    "Preset",
    "WatermarkConfig",
    "WatermarkError",
    "WatermarkValueError",
    "__version__",
    "add_logo_watermark",
    "add_logo_watermark_prepared",
    "add_text_watermark",
    "apply_watermark",
    "calculate_position",
    "load_preset",
    "prepare_logo_for_image",
    "process_batch",
    "save_preset",
]
