# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.1.0] - 2025-03-04

### Added

- First packaged release.
- Package layout under `src/simplewatermark` with `pyproject.toml`.
- Entry points: `simplewatermark-gui` (Qt GUI) and `simplewatermark-cli` (command line).
- Text watermark and logo watermark support in both CLI and GUI.
- Optional dependencies for tests: `pip install -e ".[test]"` and `pytest`.
- GitHub Actions workflow to run tests on push and pull requests.
