# SimpleWatermark

[![Tests](https://github.com/talemono/simplewatermark/actions/workflows/test.yml/badge.svg)](https://github.com/talemono/simplewatermark/actions/workflows/test.yml) ![Python](https://img.shields.io/badge/python-3.8%2B-blue.svg) ![License](https://img.shields.io/badge/license-MIT-green.svg) ![UI](https://img.shields.io/badge/interface-CLI_%2B_Qt_GUI-purple.svg)

Tiny tool to add a watermark (text or logo) to images, either from the command line or using a small graphical interface.

**Language support**: the Qt GUI can be used in **English** or **Spanish**, and the CLI examples are provided in both languages.

## Installation

From the project root:

```bash
pip install -e .
```

This installs the package in editable mode and creates the commands `simplewatermark-gui` and `simplewatermark-cli`. Any code change is reflected immediately without reinstalling.

Requires **Python 3.8+**. Dependencies (Pillow, PySide6) are installed automatically.

## Graphical interface (recommended)

More comfortable for daily use, no need to use the terminal.

The GUI is built with **PySide6 / Qt**:

```bash
simplewatermark-gui
```

### Screenshots

| Initial view | Text watermark & batch list | Logo watermark |
| :---: | :---: | :---: |
| ![Initial GUI](docs/screenshots/gui_initial.png) | ![Text watermark GUI](docs/screenshots/gui_text_watermark.png) | ![Logo watermark GUI](docs/screenshots/gui_logo_watermark.png) |

Basic steps (single image):

- Choose the input image.
- Choose whether you want **text** or **logo** watermark.
- Adjust position, rotation, opacity, margin and size/scale.
- You can **preview** and then **save** wherever you want.

Extra options:

- **Rotation**: rotate the base image in 90° steps (`↺` / `↻`).
- **Output format**: same as original, JPG or PNG (applies to both single save and ZIP).
- **Preserve transparency**: when enabled and the format supports alpha (PNG/WEBP), the alpha channel is kept.
- **Extra shadow** (text): improves legibility without having to increase opacity too much.
- **Sharpen logo**: applies a light sharpen filter to the logo after scaling.

Language options in the GUI:

- Default language: **English**.
- Alternative language: **Spanish / Español** (switchable from within the app).

### Process many images and download as ZIP (Qt)

- You can **drag multiple images** into the list on the right, or use the **"Choose images…"** button (multi‑select supported).
- Configure the watermark once (text/logo, position, opacity, etc.).
- Click **"Batch process (ZIP)"** and choose where to save `watermarked.zip`.
- Inside the ZIP you'll get all files with `_wm` appended to the name.

## Command‑line usage (`simplewatermark-cli`)

### Text watermark

```bash
simplewatermark-cli input.jpg --text "My watermark"
```

This generates `input_wm.jpg` in the same folder.

Optional (color + opacity in %):

```bash
simplewatermark-cli input.jpg --text "My watermark" --text-color "#FFCC00" --opacity-pct 60
```

### Logo watermark

```bash
simplewatermark-cli input.jpg --logo logo.png
```

### Useful options

- `-o`, `--output`: output file path (defaults to `<input_name>_wm.<ext>`)
- `--position`: `top-left`, `top-right`, `bottom-left`, `bottom-right` (default), `center`
- `--rotate`: rotate the base image clockwise in degrees (multiples of 90 recommended)
- `--opacity`: integer from 0 to 255 (default `150`)
- `--opacity-pct`: percentage 0 to 100 (if used, overrides `--opacity`)
- `--margin`: margin to the image border in pixels (default `20`)
- `--font-size`: font size for text (default `32`)
- `--text-color`: text color `#RRGGBB` or `r,g,b` (text only)
- `--strong-shadow`: stronger shadow around the text (text only)
- `--scale`: proportion of the image width occupied by the logo (default `0.25`)
- `--logo-scale-basis`: `width` (default) or `longest` (helps keep logo size consistent between portrait/landscape)
- `--logo-sharpen`: apply a light sharpen filter to the logo after scaling

### Examples

```bash
# Text in the center, more transparent
simplewatermark-cli photo.png --text "demo" --position center --opacity 100

# Smaller logo in the top‑right corner
simplewatermark-cli photo.png --logo logo.png --position top-right --scale 0.15
```

## Uso por línea de comandos (`simplewatermark-cli`)

### Marca de agua de texto

```bash
simplewatermark-cli input.jpg --text "Mi marca"
```

Esto genera `input_wm.jpg` en la misma carpeta.

Opcional (color + opacidad en %):

```bash
simplewatermark-cli input.jpg --text "Mi marca" --text-color "#FFCC00" --opacity-pct 60
```

### Marca de agua con logo

```bash
simplewatermark-cli input.jpg --logo logo.png
```

### Opciones útiles

- `-o`, `--output`: ruta de salida (por defecto: `<nombre>_wm.<ext>`)
- `--position`: `top-left`, `top-right`, `bottom-left`, `bottom-right` (default), `center`
- `--rotate`: rota la imagen base en sentido horario en grados (se recomiendan múltiplos de 90)
- `--opacity`: número de 0 a 255 (default `150`)
- `--opacity-pct`: porcentaje 0 a 100 (si se usa, reemplaza `--opacity`)
- `--margin`: margen al borde en píxeles (default `20`)
- `--font-size`: tamaño de fuente para texto (default `32`)
- `--text-color`: color del texto `#RRGGBB` o `r,g,b` (solo texto)
- `--strong-shadow`: sombreado más fuerte alrededor del texto (solo texto)
- `--scale`: proporción del ancho de la imagen ocupada por el logo (default `0.25`)
- `--logo-scale-basis`: `width` (default) o `longest` (auto para que el logo quede consistente entre vertical/horizontal)
- `--logo-sharpen`: aplica nitidez suave al logo después de escalar

Ejemplos:

```bash
# Texto en el centro, más transparente
simplewatermark-cli foto.png --text "demo" --position center --opacity 100

# Logo en la esquina superior derecha, más chico
simplewatermark-cli foto.png --logo logo.png --position top-right --scale 0.15
```

## Development & Tests

Install the package with test dependencies and run `pytest`:

```bash
pip install -e ".[test]"
pytest -v
```

## Changelog & License

- See [CHANGELOG.md](CHANGELOG.md) for release history.
- Licensed under the [MIT License](LICENSE).

