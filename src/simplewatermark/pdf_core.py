from __future__ import annotations

from pathlib import Path
import io
from typing import Tuple

import fitz  # PyMuPDF
from PIL import Image

from .core import _parse_color, prepare_logo_for_image


class ProtectedPDFError(ValueError):
    """Señala que el PDF está encriptado o requiere contraseña."""


def _parse_color_to_rgb_float(color: str) -> tuple[float, float, float]:
    """Parsea un color como en core._parse_color pero normalizando a 0.0-1.0."""
    r, g, b = _parse_color(color)
    return r / 255.0, g / 255.0, b / 255.0


def calculate_pdf_position(
    page_width: float,
    page_height: float,
    overlay_width: float,
    overlay_height: float,
    position: str = "bottom-right",
    margin: float = 20.0,
) -> tuple[float, float]:
    """Calcula la posición (x, y) en coordenadas de página PDF.

    Usa la misma semántica que calculate_position() de core.py,
    pero trabajando con puntos PDF (float).
    """
    # filas: top / middle / bottom
    # columnas: left / center / right
    if position in {"top-left", "top-center", "top-right"}:
        y = margin
    elif position in {"middle-left", "center", "middle-right"}:
        y = (page_height - overlay_height) / 2.0
    else:  # bottom-*
        y = page_height - overlay_height - margin

    if position in {"top-left", "middle-left", "bottom-left"}:
        x = margin
    elif position in {"top-center", "center", "bottom-center"}:
        x = (page_width - overlay_width) / 2.0
    else:  # *-right
        x = page_width - overlay_width - margin

    return x, y


def _open_pdf_safe(path: Path | str) -> fitz.Document:
    """Abre un PDF y valida que no esté protegido por contraseña."""
    doc = fitz.open(path)
    # En PyMuPDF moderno, needs_pass indica que requiere contraseña.
    if getattr(doc, "needs_pass", False):
        doc.close()
        raise ProtectedPDFError("PDF está encriptado o requiere contraseña")
    return doc


def add_text_watermark_pdf(
    input_path: Path | str,
    output_path: Path | str,
    text: str,
    position: str = "bottom-right",
    opacity: float = 0.6,
    margin: float = 20.0,
    font_size: float = 32.0,
    color: str = "#FFFFFF",
    mode: str = "overlay",
    rotation: float = 0.0,
    mosaic: bool = False,
) -> None:
    """Agrega una marca de agua de texto a todas las páginas de un PDF.

    opacity se interpreta en el rango 0.0-1.0.
    mode puede ser "overlay" (encima del contenido) o "underlay" (debajo).
    """
    in_path = Path(input_path)
    out_path = Path(output_path)
    if in_path.resolve() == out_path.resolve():
        raise ValueError("input_path y output_path no pueden ser el mismo archivo")

    mode_normalized = mode.lower()
    if mode_normalized not in {"overlay", "underlay"}:
        raise ValueError('mode debe ser "overlay" o "underlay"')
    overlay_flag = mode_normalized == "overlay"

    opacity_clamped = max(0.0, min(1.0, float(opacity)))
    r_f, g_f, b_f = _parse_color_to_rgb_float(color)

    doc = _open_pdf_safe(in_path)
    try:
        all_positions = [
            "top-left",
            "top-center",
            "top-right",
            "middle-left",
            "center",
            "middle-right",
            "bottom-left",
            "bottom-center",
            "bottom-right",
        ]
        for page in doc:
            rect = page.rect
            page_width = float(rect.width)
            page_height = float(rect.height)

            # Ancho aproximado del texto en puntos; altura aproximada = 1.2 * font_size
            # page.get_text_length no existe en todas las versiones de PyMuPDF,
            # así que probamos alternativas y, si no están, usamos una heurística simple.
            try:
                get_len = getattr(page, "get_text_length", None)
                if get_len is not None:
                    text_width = float(get_len(text, fontsize=font_size))
                elif hasattr(fitz, "get_text_length"):
                    text_width = float(fitz.get_text_length(text, fontsize=font_size))
                else:
                    # Heurística: ~0.6 * font_size por carácter
                    text_width = float(len(text) * font_size * 0.6)
            except Exception:
                text_width = float(len(text) * font_size * 0.6)
            text_height = float(font_size * 1.2)

            positions = all_positions if mosaic else [position]
            for pos in positions:
                x, y = calculate_pdf_position(
                    page_width=page_width,
                    page_height=page_height,
                    overlay_width=text_width,
                    overlay_height=text_height,
                    position=pos,
                    margin=margin,
                )

                page.insert_text(
                    (x, y),
                    text,
                    fontsize=font_size,
                    color=(r_f, g_f, b_f),
                    overlay=overlay_flag,
                    fill_opacity=opacity_clamped,
                    rotate=rotation,
                )

        doc.save(out_path)
    finally:
        doc.close()


def add_logo_watermark_pdf(
    input_path: Path | str,
    output_path: Path | str,
    logo_path: Path | str,
    position: str = "bottom-right",
    opacity: float = 0.6,
    margin: float = 20.0,
    scale: float = 0.25,
    scale_basis: str = "width",
    mode: str = "overlay",
    rotation: float = 0.0,
    mosaic: bool = False,
) -> None:
    """Agrega una marca de agua de logo/imagen a todas las páginas de un PDF.

    opacity se interpreta en el rango 0.0-1.0 y se aplica al logo usando Pillow.
    """
    in_path = Path(input_path)
    out_path = Path(output_path)
    logo_path = Path(logo_path)

    if in_path.resolve() == out_path.resolve():
        raise ValueError("input_path y output_path no pueden ser el mismo archivo")

    if not logo_path.is_file():
        raise ValueError(f"No se encontró el logo: {logo_path}")

    mode_normalized = mode.lower()
    if mode_normalized not in {"overlay", "underlay"}:
        raise ValueError('mode debe ser "overlay" o "underlay"')
    overlay_flag = mode_normalized == "overlay"

    opacity_clamped = max(0.0, min(1.0, float(opacity)))
    opacity_int = int(round(opacity_clamped * 255))

    base_logo = Image.open(logo_path).convert("RGBA")

    doc = _open_pdf_safe(in_path)
    try:
        # Cache de logos preparados por tamaño de página y rotación
        prepared_by_size: dict[Tuple[int, int, int], Image.Image] = {}

        all_positions = [
            "top-left",
            "top-center",
            "top-right",
            "middle-left",
            "center",
            "middle-right",
            "bottom-left",
            "bottom-center",
            "bottom-right",
        ]

        for page in doc:
            rect = page.rect
            page_width = int(rect.width)
            page_height = int(rect.height)
            # Clave de caché incluye rotación, pero el tamaño de imagen
            # para prepare_logo_for_image sigue siendo (ancho, alto).
            rotation_key = int(round(rotation)) if rotation else 0
            key = (page_width, page_height, rotation_key)

            if key not in prepared_by_size:
                base_prepared = prepare_logo_for_image(
                    logo=base_logo,
                    image_size=(page_width, page_height),
                    scale=scale,
                    scale_basis=scale_basis,
                    opacity=opacity_int,
                    sharpen=False,
                )
                if rotation:
                    prepared_by_size[key] = base_prepared.rotate(
                        -rotation, expand=True
                    )
                else:
                    prepared_by_size[key] = base_prepared

            prepared_logo = prepared_by_size[key]

            # Exportar el logo preparado a PNG en memoria
            buf = io.BytesIO()
            prepared_logo.save(buf, format="PNG")
            buf.seek(0)
            logo_bytes = buf.read()

            overlay_width = float(prepared_logo.width)
            overlay_height = float(prepared_logo.height)

            positions = all_positions if mosaic else [position]
            for pos in positions:
                x, y = calculate_pdf_position(
                    page_width=float(page_width),
                    page_height=float(page_height),
                    overlay_width=overlay_width,
                    overlay_height=overlay_height,
                    position=pos,
                    margin=margin,
                )

                img_rect = fitz.Rect(
                    x,
                    y,
                    x + overlay_width,
                    y + overlay_height,
                )

                # La opacidad ya fue aplicada al canal alpha del PNG vía
                # prepare_logo_for_image, por compatibilidad con versiones viejas de
                # PyMuPDF que no aceptan el parámetro "opacity" en insert_image.
                page.insert_image(
                    img_rect,
                    stream=logo_bytes,
                    overlay=overlay_flag,
                )

        doc.save(out_path)
    finally:
        doc.close()

