"""Tests for optional GUI module import safety and translations."""

from __future__ import annotations

import pytest

from simplewatermark import gui


def test_gui_translations_preserved():
    assert gui.translate("en", "app_title") == "SimpleWatermark"
    assert gui.translate("en", "dlg_choose_images_title") == "Choose images"
    assert gui.translate("es", "mode_text") == "Texto"
    assert gui.translate("es", "dlg_choose_images_title") == "Elegir imágenes"


def test_gui_translations_en_es_key_parity_and_fallback():
    en_keys = set(gui.TRANSLATIONS["en"].keys())
    es_keys = set(gui.TRANSLATIONS["es"].keys())
    assert en_keys == es_keys
    assert len(en_keys) > 0
    assert gui.translate("fr", "app_title") == "SimpleWatermark"
    assert gui.translate("en", "nonexistent_key_xyz") == "nonexistent_key_xyz"


def test_gui_main_missing_pyside6_exits_2(monkeypatch, capsys):
    monkeypatch.setattr(gui, "_PYSIDE6_AVAILABLE", False)
    with pytest.raises(SystemExit) as exc:
        gui.main()
    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert "simplewatermark[gui]" in err
