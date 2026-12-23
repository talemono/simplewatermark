# SimpleWatermark

[![Tests](https://github.com/talemono/simplewatermark/actions/workflows/test.yml/badge.svg)](https://github.com/talemono/simplewatermark/actions/workflows/test.yml) ![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg) ![License](https://img.shields.io/badge/license-MIT-green.svg) ![Interface](https://img.shields.io/badge/interface-CLI_%2B_Agent_Skill_%2B_Optional_GUI-purple.svg)

Fast, local watermarking for photos — built for **online stores**, **photographers**, and **AI agents** (Claude Code, Codex, Antigravity).

- **Local & private:** everything runs on disk; photos are never uploaded anywhere.
- **Deterministic & scriptable:** consistent logo sizing across portrait/landscape photos, bundled cross-platform font, structured `--json` output, `--dry-run`, and stable error codes.
- **Privacy-safe defaults:** strips EXIF & GPS metadata by default, with `--metadata keep --copyright "..."` for photographers' final deliveries (GPS stays stripped unless `--keep-gps` is set).
- **No batch limit:** streams one image at a time with constant memory—works identically on 5 or 10,000+ photos.

---

## Use it with your AI agent

Instead of letting an agent improvise fragile one-off Pillow/ImageMagick scripts, install `simplewatermark` and give your agent the skill file so it runs the same repeatable pipeline every time.

### 1. Install the CLI

```bash
# Run zero-install with uvx
uvx simplewatermark --version

# Or install globally with pipx / pip
pipx install simplewatermark
# Optional: add HEIC/iPhone support
pipx install "simplewatermark[heic]"
```

### 2. Install the Agent Skill

Copy [`skills/simplewatermark/`](https://github.com/talemono/simplewatermark/blob/main/skills/simplewatermark/SKILL.md) to your agent's skills folder:

- **Claude Code:** `~/.claude/skills/simplewatermark/SKILL.md` (or `.claude/skills/simplewatermark/SKILL.md` per project)
- **Codex / shared agents:** `~/.codex/skills/simplewatermark/SKILL.md` or `.agents/skills/simplewatermark/SKILL.md`

Or add one line to your project's `AGENTS.md` / `CLAUDE.md`:

> Use `simplewatermark` with `--json` (and `--preset .watermark.json` if present) whenever asked to watermark, brand, stamp, or protect images.

### 3. Ask your agent in plain words

- *"Prepare the photos in `products/` for the store: resize to 1600px max, put `logo.png` in the bottom-right corner, convert to WebP, and strip GPS."*
- *"Put a diagonal `PROOF` watermark across all photos in `wedding-juan/` and pack them into `proofs.zip`."*
- *"Sign the final delivery photos in `final/` with `signature.png`, keep camera EXIF and add `© 2026 Ana Photo`, without GPS."*

---

## Use-case recipes

### Online store product photos

Create a reusable brand preset once, preview with `--dry-run`, then process:

```bash
simplewatermark preset init .watermark.json \
  --logo logo.png --position bottom-right --scale 0.18 --scale-basis longest \
  --format webp --max-side 1600

simplewatermark products/ --preset .watermark.json --output-dir products_wm/ --dry-run --json
simplewatermark products/ --preset .watermark.json --output-dir products_wm/ --json
```

### Photographer client proofs (diagonal tiled text + ZIP)

```bash
simplewatermark wedding-juan/ --text "PROOF" --tile --tile-angle 30 \
  --text-scale 0.08 --opacity-pct 25 --max-side 2048 \
  --zip wedding-juan_proofs.zip --json
```

### Photographer final delivery (signature + camera EXIF + copyright, no GPS)

```bash
simplewatermark wedding-juan/final/ --logo signature.png --position bottom-right \
  --scale 0.12 --scale-basis longest --opacity-pct 80 --quality 95 \
  --metadata keep --copyright "© 2026 Ana Photo" --output-dir delivery/ --json
```

### Label AI-generated images

```bash
simplewatermark out/hero.png --text "Made with AI" \
  --position bottom-left --text-scale 0.025 --opacity-pct 70 --json
```

### Protect ID documents

```bash
simplewatermark id.jpg --text "Only for rental at Pérez Realty – {date}" \
  --tile --tile-angle 30 --opacity-pct 35 --text-scale 0.05 --json
```

---

## CLI reference

`simplewatermark` and `simplewatermark-cli` point to the same CLI entrypoint (you can also run `python -m simplewatermark`).

```text
simplewatermark INPUTS... --text TEXT [--preset PATH] [options]
simplewatermark INPUTS... --logo PATH [--preset PATH] [options]
simplewatermark INPUTS... --preset PATH [options]
simplewatermark preset init PATH [watermark/output options]
simplewatermark preset show PATH
```

### Input & output

- `INPUTS`: one or more required files, folders, or glob patterns (`*.jpg`).
- `-o`, `--output`: output file path (single input image only).
- `--output-dir`: target directory (preserves subfolder structure under directory inputs).
- `--zip`: stream all outputs directly into a `.zip` archive (auto-deduplicates name collisions).
- `--recursive`: scan directories recursively.
- `--suffix`: filename suffix before extension (default: `_wm`).
- `--on-exists`: `error` (default), `skip`, or `overwrite` (inputs are never overwritten).

### Watermark, tiling & templates

- `--text`: watermark text. Supports `{date}`, `{datetime}`, `{filename}` (includes extension), and `{index}` (1-based); escape literal braces with `{{`/`}}`.
- `--date-format`: `strftime` format for `{date}` (default: `%Y-%m-%d`).
- `--text-scale`: text size relative to shortest image side (default: `0.04`; mutually exclusive with `--font-size` on the CLI).
- `--font-size`: fixed text size in pixels (overrides default/preset `text_scale`; mutually exclusive with `--text-scale` on the CLI).
- `--font`: path to a `.ttf` or `.otf` font file (defaults to bundled DejaVu Sans).
- `--text-color`: `#RRGGBB` or `r,g,b` (default: `#FFFFFF`).
- `--strong-shadow` / `--no-strong-shadow`: add extra contrast outline around text.
- `--logo`: path to logo image file.
- `--scale`: logo size relative to image basis (default: `0.25`).
- `--scale-basis` / `--logo-scale-basis`: `width` (default) or `longest` (keeps logo size consistent across portrait and landscape shots).
- `--logo-sharpen` / `--no-logo-sharpen`: apply light sharpening after scaling the logo.
- `--position`: `bottom-right` (default), `bottom-left`, `top-right`, `top-left`, `center`.
- `--margin` / `--margin-pct`: edge margin in pixels (default: `20`) or percentage of shortest side (`0–50`; mutually exclusive on the CLI).
- `--opacity` / `--opacity-pct`: `0–255` (default: `150`) or `0–100` (mutually exclusive on the CLI).
- `--tile` / `--no-tile`: repeat the watermark across the whole image in a diagonal brick grid.
- `--tile-angle`: rotation angle in degrees (default: `30`).
- `--tile-spacing`: spacing multiplier between tiles (default: `1.0`).
- `--rotate`: rotate the base image clockwise in degrees before watermarking.

### Format, resizing & metadata

- `--max-side`: downscale so the longest side is at most N pixels before watermarking (never upscales).
- `--max-pixels`: override Pillow's pixel safety limit for ultra-high-resolution cameras.
- `--format`: `same` (default; `.heic`/`.heif` inputs save as `.jpg`), `jpg`, `png`, or `webp`.
- `--quality`: JPEG/WEBP quality `1–100` (default: `90`).
- `--background`: fill color for any flattened output — JPEG, BMP, or PNG/WEBP/TIFF with `--no-preserve-alpha` (default: `#FFFFFF`).
- `--preserve-alpha` / `--no-preserve-alpha`: keep transparency for PNG/WEBP/TIFF (default: enabled).
- `--metadata`: `strip` (default — removes EXIF/GPS) or `keep` (preserves camera EXIF, resets `Orientation=1`, strips GPS).
- `--keep-gps` / `--no-keep-gps`: keep GPS coordinates when `--metadata keep` is set.
- `--copyright`: write EXIF `Copyright` and `Artist` tags (works with both `strip` and `keep`).
- ICC color profiles are always preserved on JPEG, PNG, WEBP, and TIFF outputs.

### Presets (`.watermark.json`)

```json
{
  "version": 1,
  "watermark": {
    "mode": "logo",
    "logo": "logo.png",
    "position": "bottom-right",
    "scale": 0.18,
    "scale_basis": "longest",
    "opacity": 180
  },
  "output": {
    "format": "webp",
    "max_side": 1600
  }
}
```

Relative `logo` and `font` paths inside a preset are resolved relative to the preset file itself. Precedence order: **defaults < preset < CLI flags** (`--preset` can be used alone or combined with `--text`/`--logo` and any override flags).

### Automation flags, JSON output & exit codes

- `--dry-run`: validate inputs and report planned output paths/dimensions without writing files.
- `--json`: emit a single structured JSON object to `stdout`.
- `--json-summary-only`: emit JSON summary counters and failed items only (ideal for thousands of files).
- `--quiet`: suppress human-readable `stdout` summary while keeping `stderr` error messages.

```json
{
  "schema_version": 1,
  "tool": "simplewatermark",
  "version": "0.2.0",
  "dry_run": false,
  "summary": { "total": 25, "ok": 24, "skipped": 0, "error": 1 },
  "output": { "dir": "products_wm", "zip": null },
  "items": [
    { "input": "products/a.jpg", "output": "products_wm/a_wm.webp", "status": "ok", "width": 1600, "height": 1200 },
    { "input": "products/broken.jpg", "output": null, "status": "error", "code": "cannot_open_image", "message": "Cannot open image ..." }
  ]
}
```

Exit codes:
- `0`: all items succeeded (or skipped via `--on-exists skip`).
- `1`: batch completed with one or more per-item failures.
- `2`: invalid arguments, preset, template, color, missing/unreadable logo or font, or fatal pre-flight/ZIP errors (nothing processed).
- `3`: no supported input images found (`no_inputs`).

---

## Optional Qt GUI

If you prefer a desktop interface for visual single-image previews or quick drag-and-drop ZIP batches, install the optional `gui` extra:

```bash
pip install "simplewatermark[gui]"
simplewatermark-gui
```

The GUI supports **English** and **Spanish** (`Language` selector inside the window).

| Initial view | Text watermark & batch list | Logo watermark |
| :---: | :---: | :---: |
| ![Initial GUI](https://raw.githubusercontent.com/talemono/simplewatermark/main/docs/screenshots/gui_initial.png) | ![Text watermark GUI](https://raw.githubusercontent.com/talemono/simplewatermark/main/docs/screenshots/gui_text_watermark.png) | ![Logo watermark GUI](https://raw.githubusercontent.com/talemono/simplewatermark/main/docs/screenshots/gui_logo_watermark.png) |

---

## Development & Tests

Requires **Python 3.10+**.

```bash
pip install -e ".[dev]"
ruff check src tests
pytest -v -m "not slow"
pytest -v -m slow
```

## Changelog & License

- See [CHANGELOG.md](https://github.com/talemono/simplewatermark/blob/main/CHANGELOG.md) for release history.
- Licensed under the [MIT License](https://github.com/talemono/simplewatermark/blob/main/LICENSE).
- Bundles `DejaVuSans.ttf` under the Bitstream Vera / DejaVu license ([assets/fonts/LICENSE](https://github.com/talemono/simplewatermark/blob/main/src/simplewatermark/assets/fonts/LICENSE)).
