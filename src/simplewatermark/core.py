from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageFilter


def _parse_color(color: str) -> tuple[int, int, int]:
    c = color.strip()
    if not c:
        raise ValueError("Color vacío")

    if c.startswith("#"):
        hex_part = c[1:]
        if len(hex_part) != 6:
            raise ValueError("Color hex inválido (usar #RRGGBB)")
        r = int(hex_part[0:2], 16)
        g = int(hex_part[2:4], 16)
        b = int(hex_part[4:6], 16)
        return r, g, b

    # Formato "r,g,b"
    parts = [p.strip() for p in c.split(",")]
    if len(parts) != 3:
        raise ValueError("Color inválido (usar #RRGGBB o r,g,b)")
    r, g, b = (int(parts[0]), int(parts[1]), int(parts[2]))
    for v in (r, g, b):
        if v < 0 or v > 255:
            raise ValueError("RGB fuera de rango (0-255)")
    return r, g, b


def _luminance(rgb: tuple[int, int, int]) -> float:
    r, g, b = rgb
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def add_text_watermark(
    image: Image.Image,
    text: str,
    position: str = "bottom-right",
    opacity: int = 150,
    margin: int = 20,
    font_size: int = 32,
    color: str = "#FFFFFF",
    strong_shadow: bool = False,
) -> Image.Image:
    if image.mode != "RGBA":
        image = image.convert("RGBA")

    txt_layer = Image.new("RGBA", image.size, (255, 255, 255, 0))
    draw = ImageDraw.Draw(txt_layer)

    # Usar una fuente por defecto; Pillow elegirá una razonable
    try:
        font = ImageFont.truetype("arial.ttf", font_size)
    except OSError:
        font = ImageFont.load_default()

    text_bbox = draw.textbbox((0, 0), text, font=font)
    text_width = text_bbox[2] - text_bbox[0]
    text_height = text_bbox[3] - text_bbox[1]

    x, y = calculate_position(
        image.size, (text_width, text_height), position=position, margin=margin
    )

    rgb = _parse_color(color)
    shadow_rgb = (0, 0, 0) if _luminance(rgb) > 140 else (255, 255, 255)

    # Sombra + texto (ambos con alpha)
    base_shadow_alpha = max(0, opacity // 2)
    draw.text(
        (x + 1, y + 1),
        text,
        font=font,
        fill=(shadow_rgb[0], shadow_rgb[1], shadow_rgb[2], base_shadow_alpha),
    )

    if strong_shadow:
        extra_alpha = max(0, int(opacity * 0.4))
        for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            draw.text(
                (x + dx, y + dy),
                text,
                font=font,
                fill=(
                    shadow_rgb[0],
                    shadow_rgb[1],
                    shadow_rgb[2],
                    extra_alpha,
                ),
            )
    draw.text((x, y), text, font=font, fill=(rgb[0], rgb[1], rgb[2], opacity))

    return Image.alpha_composite(image, txt_layer)


def add_logo_watermark(
    image: Image.Image,
    logo_path: Path,
    position: str = "bottom-right",
    opacity: int = 150,
    margin: int = 20,
    scale: float = 0.25,
    scale_basis: str = "width",
    sharpen: bool = False,
) -> Image.Image:
    if image.mode != "RGBA":
        image = image.convert("RGBA")

    base_logo = Image.open(logo_path).convert("RGBA")
    prepared_logo = prepare_logo_for_image(
        logo=base_logo,
        image_size=image.size,
        scale=scale,
        scale_basis=scale_basis,
        opacity=opacity,
        sharpen=sharpen,
    )
    return add_logo_watermark_prepared(
        image=image,
        prepared_logo=prepared_logo,
        position=position,
        margin=margin,
    )


def prepare_logo_for_image(
    logo: Image.Image,
    image_size: tuple[int, int],
    scale: float,
    scale_basis: str,
    opacity: int,
    sharpen: bool,
) -> Image.Image:
    if scale <= 0:
        scale = 0.01

    img_w, img_h = image_size
    if scale_basis == "longest":
        basis = max(img_w, img_h)
    else:
        basis = img_w

    target_width = max(1, int(basis * scale))
    ratio = target_width / logo.width
    logo_resized = logo
    if ratio != 1:
        logo_resized = logo_resized.resize(
            (target_width, int(logo_resized.height * ratio)), resample=Image.LANCZOS
        )

    if sharpen:
        logo_resized = logo_resized.filter(ImageFilter.SHARPEN)

    # Aplicar opacidad
    if opacity < 255:
        alpha = logo_resized.split()[3]
        alpha = alpha.point(lambda p: p * (opacity / 255))
        logo_resized.putalpha(alpha)

    return logo_resized


def add_logo_watermark_prepared(
    image: Image.Image,
    prepared_logo: Image.Image,
    position: str = "bottom-right",
    margin: int = 20,
) -> Image.Image:
    if image.mode != "RGBA":
        image = image.convert("RGBA")

    x, y = calculate_position(
        image.size,
        (prepared_logo.width, prepared_logo.height),
        position=position,
        margin=margin,
    )

    result = image.copy()
    result.alpha_composite(prepared_logo, dest=(x, y))
    return result


def calculate_position(
    base_size: tuple[int, int],
    overlay_size: tuple[int, int],
    position: str = "bottom-right",
    margin: int = 20,
) -> tuple[int, int]:
    base_w, base_h = base_size
    over_w, over_h = overlay_size

    # Coordenadas en función de filas/columnas lógicas
    # filas: top / middle / bottom
    # columnas: left / center / right
    if position in {"top-left", "top-center", "top-right"}:
        y = margin
    elif position in {"middle-left", "center", "middle-right"}:
        y = (base_h - over_h) // 2
    else:  # bottom-*
        y = base_h - over_h - margin

    if position in {"top-left", "middle-left", "bottom-left"}:
        x = margin
    elif position in {"top-center", "center", "bottom-center"}:
        x = (base_w - over_w) // 2
    else:  # *-right
        x = base_w - over_w - margin

    return x, y


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Aplicar marca de agua (texto o logo) a una imagen."
    )
    parser.add_argument("input", help="Ruta de la imagen de entrada")
    parser.add_argument(
        "-o",
        "--output",
        help="Ruta de salida (por defecto: mismo nombre con _wm)",
    )

    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--text", help="Texto para la marca de agua")
    group.add_argument("--logo", help="Ruta de imagen para usar como logo")

    parser.add_argument(
        "--position",
        choices=["top-left", "top-right", "bottom-left", "bottom-right", "center"],
        default="bottom-right",
        help="Posición de la marca de agua",
    )
    parser.add_argument(
        "--opacity",
        type=int,
        default=150,
        help="Opacidad de la marca de agua (0-255)",
    )
    parser.add_argument(
        "--opacity-pct",
        type=int,
        help="Opacidad en porcentaje (0-100). Si se usa, reemplaza --opacity.",
    )
    parser.add_argument(
        "--margin",
        type=int,
        default=20,
        help="Margen al borde de la imagen en píxeles",
    )
    parser.add_argument(
        "--font-size",
        type=int,
        default=32,
        help="Tamaño de fuente para texto",
    )
    parser.add_argument(
        "--text-color",
        type=str,
        default="#FFFFFF",
        help="Color del texto (#RRGGBB o r,g,b). Solo aplica a --text.",
    )
    parser.add_argument(
        "--strong-shadow",
        action="store_true",
        help="Aplica un sombreado más fuerte alrededor del texto.",
    )
    parser.add_argument(
        "--rotate",
        type=int,
        default=0,
        help="Rotar la imagen base en grados (horario, múltiplos de 90 recomendados)",
    )
    parser.add_argument(
        "--scale",
        type=float,
        default=0.25,
        help="Proporción máxima del ancho de la imagen que ocupa el logo (0-1)",
    )
    parser.add_argument(
        "--logo-scale-basis",
        choices=["width", "longest"],
        default="width",
        help="Base para calcular el tamaño del logo: width (ancho) o longest (lado largo).",
    )
    parser.add_argument(
        "--logo-sharpen",
        action="store_true",
        help="Aplica un ajuste de nitidez suave al logo después de escalar.",
    )

    return parser.parse_args()


def main() -> None:
    args = parse_args()

    input_path = Path(args.input)
    if not input_path.exists():
        raise SystemExit(f"No se encontró la imagen de entrada: {input_path}")

    image = Image.open(input_path)
    # Normalizar orientación EXIF y aplicar rotación si se indicó
    try:
        image = ImageOps.exif_transpose(image)
    except Exception:  # noqa: BLE001
        pass
    deg = int(args.rotate) % 360
    if deg:
        image = image.rotate(-deg, expand=True)

    opacity = args.opacity
    if args.opacity_pct is not None:
        pct = max(0, min(100, int(args.opacity_pct)))
        opacity = int(round((pct / 100) * 255))

    if args.text:
        result = add_text_watermark(
            image=image,
            text=args.text,
            position=args.position,
            opacity=opacity,
            margin=args.margin,
            font_size=args.font_size,
            color=args.text_color,
            strong_shadow=args.strong_shadow,
        )
    else:
        logo_path = Path(args.logo)
        if not logo_path.exists():
            raise SystemExit(f"No se encontró el logo: {logo_path}")
        result = add_logo_watermark(
            image=image,
            logo_path=logo_path,
            position=args.position,
            opacity=opacity,
            margin=args.margin,
            scale=args.scale,
            scale_basis=args.logo_scale_basis,
            sharpen=args.logo_sharpen,
        )

    output_path = (
        Path(args.output)
        if args.output
        else input_path.with_stem(input_path.stem + "_wm")
    )

    # Convertir a modo compatible antes de guardar
    if result.mode == "RGBA":
        background = Image.new("RGB", result.size, (255, 255, 255))
        background.paste(result, mask=result.split()[3])
        background.save(output_path)
    else:
        result.save(output_path)

    print(f"Imagen guardada en: {output_path}")


if __name__ == "__main__":
    main()
