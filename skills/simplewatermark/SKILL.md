---
name: simplewatermark
description: Watermark photos locally, one file or thousands — brand product photos with a logo for online stores, mark photographer proofs with diagonal tiled text, sign final deliveries while keeping camera EXIF and copyright (with GPS stripped), label AI-generated images, or protect ID documents. Use when the user asks to watermark, brand, sign, stamp, or protect images.
---

# SimpleWatermark Skill

Local, deterministic photo watermarking via `simplewatermark` (or `simplewatermark-cli`). No uploads, constant memory for large batches, and structured JSON output.

## Setup

Check availability first:

```bash
simplewatermark --version
```

If `simplewatermark` is not installed:
- Run directly without permanent install: `uvx simplewatermark ...`
- Or install globally: `pipx install simplewatermark`
- If the user has iPhone `.heic`/`.heif` photos: `pipx install "simplewatermark[heic]"` (or `uvx --with pillow-heif simplewatermark ...`)

## Rules

1. **Always pass `--json`** (or `--json-summary-only` for hundreds/thousands of images) and parse `summary` and `items[].status`.
2. **Never overwrite originals.** Keep the default `_wm` suffix, use `--output-dir`, or write to `--zip`.
3. **Dry-run batches over 10 images:** run once with `--dry-run --json` first to verify matched files, output paths, and counts.
4. **Reuse project presets:** if `.watermark.json` exists in the workspace, pass `--preset .watermark.json` (explicit CLI flags override preset values).
5. **Respect metadata defaults:** EXIF and GPS are stripped by default (safe for online stores and public sharing). For photographer final deliveries, pass `--metadata keep --copyright "..."` (GPS remains stripped unless `--keep-gps` is explicitly requested).
6. **Report clearly:** tell the user how many succeeded, skipped, or failed, where outputs were saved, and why any failed.

## Recipes

### Online store product photos (brand logo, resize, WebP, strip GPS/EXIF)
```bash
# Save a brand preset once (optional)
simplewatermark preset init .watermark.json \
  --logo logo.png --position bottom-right --scale 0.18 --scale-basis longest \
  --format webp --max-side 1600

# Preview, then process
simplewatermark products/ --preset .watermark.json --output-dir products_wm/ --dry-run --json
simplewatermark products/ --preset .watermark.json --output-dir products_wm/ --json
```

### Photographer client proofs (diagonal tiled text + ZIP)
```bash
simplewatermark wedding/ --text "PROOF" --tile --tile-angle 30 --text-scale 0.08 \
  --opacity-pct 25 --max-side 2048 --zip wedding_proofs.zip --json
```

### Photographer final delivery (small signature, full quality, keep EXIF + copyright, strip GPS)
```bash
simplewatermark wedding/final/ --logo signature.png --position bottom-right \
  --scale 0.12 --scale-basis longest --opacity-pct 80 --quality 95 \
  --metadata keep --copyright "© 2026 Studio Name" --output-dir delivery/ --json
```

### Label AI-generated images
```bash
simplewatermark out/hero.png --text "Made with AI" --position bottom-left \
  --text-scale 0.025 --opacity-pct 70 --json
```

### Protect ID documents (diagonal tiled text with automatic date)
```bash
simplewatermark id.jpg --text "Only for rental at Acme Realty – {date}" \
  --tile --tile-angle 30 --opacity-pct 35 --text-scale 0.05 --json
```

Template variables supported in `--text`: `{date}`, `{datetime}`, `{filename}`, `{index}`.

## Exit Codes & Error Handling

- `0`: all images succeeded (or were skipped per `--on-exists skip`)
- `1`: batch ran, but one or more images failed (`items[].status == "error"`)
- `2`: fatal argument/configuration/preset/logo/font error (`error.code`)
- `3`: no supported images found (`no_inputs`)

| `error.code` | Action |
|---|---|
| `logo_not_found` | Ask the user for the correct logo path. |
| `font_not_found` | Ask for a valid `.ttf`/`.otf` path or omit `--font` to use the bundled font. |
| `invalid_preset` | Run `simplewatermark preset show <path>` or fix invalid keys in the JSON preset. |
| `invalid_template` | Use only `{date}`, `{datetime}`, `{filename}`, `{index}` (escape literal braces with `{{`/`}}`). |
| `invalid_color` | Use `#RRGGBB` or `r,g,b` (0–255). |
| `output_exists` | Re-run with `--on-exists skip` or `--on-exists overwrite`, or choose another `--output-dir`. |
| `image_too_large` | Retry with a higher `--max-pixels` if the user confirms it is a legitimate high-res photo. |
| `cannot_open_image` | Report the unreadable/corrupt file to the user (other images in a batch still proceed). |
| `no_inputs` | Check folder path or pass `--recursive` if images are in subfolders. |
