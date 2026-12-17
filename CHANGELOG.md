# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.2.0] - 2026-12-17

### Added

- Agent-ready `simplewatermark` CLI entrypoint (alongside `simplewatermark-cli` and `python -m simplewatermark`).
- Streaming batch processing across files, directories (`--recursive`), and globs, writing to default `_wm` paths, `--output-dir`, or `--zip` with bounded memory for large photo sets.
- Machine-readable `--json` and `--json-summary-only` outputs, `--dry-run`, `--on-exists {error,skip,overwrite}`, input self-overwrite protection, and stable error codes (`errors.py`) with exit codes `0`/`1`/`2`/`3`.
- Diagonal brick-grid tiling (`--tile`, `--tile-angle`, `--tile-spacing`) for proofs and document protection.
- Relative text sizing (`--text-scale`, default `0.04`), custom font support (`--font`), and bundled `DejaVuSans.ttf` for consistent cross-platform rendering.
- Text template variables (`{date}`, `{datetime}`, `{filename}`, `{index}`) with validation and `--date-format`.
- Versioned JSON presets (`simplewatermark preset init` / `show` and `--preset`), resolving relative paths from the preset file location.
- Photo-focused output controls: `--max-side`, `--max-pixels`, `--format {same,jpg,png,webp}`, `--quality`, `--background`, `--preserve-alpha`, `--metadata {strip,keep}`, `--keep-gps`, `--copyright`, and automatic ICC color profile preservation.
- Optional `[heic]` extra (`pillow-heif`) for opening `.heic`/`.heif` photos.
- Agent Skill instructions in `skills/simplewatermark/SKILL.md`.
- GitHub Actions release workflow using PyPI Trusted Publishing (OIDC).

### Changed (Breaking)

- Minimum supported Python version raised from `3.8` to `3.10`.
- `PySide6` moved from required dependencies to the optional `[gui]` extra (`pip install "simplewatermark[gui]"`). Running `simplewatermark-gui` without PySide6 prints an install hint and exits with code `2`.
- CLI metadata handling now strips EXIF/GPS by default (`--metadata strip`) and preserves alpha for PNG/WEBP/TIFF outputs (`--preserve-alpha`).
- CLI arguments, help text, and error messages are now in English with stable error codes; `ValueError` validation errors inherit from `WatermarkError`.

### Fixed

- Clamped overlay coordinates when an overlay exceeds base image dimensions.
- Eliminated mutation of cached logo images during opacity adjustment.
- Wired remaining untranslated file dialog/error strings in `gui.py` through `translate()`.

## [0.1.0] - 2025-03-04

### Added

- First packaged release.
- Package layout under `src/simplewatermark` with `pyproject.toml`.
- Entry points: `simplewatermark-gui` (Qt GUI) and `simplewatermark-cli` (command line).
- Text watermark and logo watermark support in both CLI and GUI.
- Optional dependencies for tests: `pip install -e ".[test]"` and `pytest`.
- GitHub Actions workflow to run tests on push and pull requests.
