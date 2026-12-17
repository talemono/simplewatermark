from __future__ import annotations

import io
import sys
import zipfile
from pathlib import Path

from PIL import Image, ImageOps

from .core import (
    add_logo_watermark,
    add_logo_watermark_prepared,
    add_text_watermark,
    prepare_logo_for_image,
)

try:
    from PIL.ImageQt import ImageQt
    from PySide6.QtCore import Qt, Signal
    from PySide6.QtGui import QPixmap
    from PySide6.QtWidgets import (
        QApplication,
        QCheckBox,
        QComboBox,
        QDoubleSpinBox,
        QFileDialog,
        QFormLayout,
        QHBoxLayout,
        QLabel,
        QLineEdit,
        QListWidget,
        QListWidgetItem,
        QMainWindow,
        QMessageBox,
        QProgressBar,
        QPushButton,
        QSizePolicy,
        QSlider,
        QSpinBox,
        QSplitter,
        QSplitterHandle,
        QVBoxLayout,
        QWidget,
    )

    _PYSIDE6_AVAILABLE = True
except ImportError:
    _PYSIDE6_AVAILABLE = False


TRANSLATIONS: dict[str, dict[str, str]] = {
    "en": {
        "app_title": "SimpleWatermark",
        "hint_no_images": "Drag images here\n(or use the 'Choose images…' button)",
        "btn_choose_images": "Choose images…",
        "btn_choose_logo": "Choose logo…",
        "language_label": "Language:",
        "lang_en": "English",
        "lang_es": "Spanish",
        "form_type": "Type:",
        "mode_text": "Text",
        "mode_logo": "Logo",
        "form_text": "Text:",
        "form_logo": "Logo:",
        "form_position": "Position:",
        "form_rotation": "Rotation:",
        "form_opacity": "Opacity (%):",
        "form_margin": "Margin (px):",
        "form_font_size": "Text size:",
        "form_logo_scale": "Logo scale:",
        "chk_auto_logo": "Auto size (longest side)",
        "chk_strong_shadow": "Extra shadow (text)",
        "chk_logo_sharpen": "Adjust sharpness (logo)",
        "form_output_format": "Output format:",
        "format_same_as_input": "Same as original",
        "chk_preserve_alpha": "Preserve transparency (if applicable)",
        "btn_preview": "Preview",
        "btn_save_image": "Save image…",
        "btn_batch_zip": "Batch process (ZIP)…",
        "dlg_choose_images_title": "Choose images",
        "dlg_choose_images_filter": "Images (*.jpg *.jpeg *.png *.webp *.bmp);;All files (*)",
        "dlg_choose_logo_title": "Choose logo",
        "dlg_choose_logo_filter": "Images (*.png *.jpg *.jpeg *.webp *.bmp);;All files (*)",
        "error_open_image_title": "Error",
        "error_open_image_body": "Could not open the image:\n{error}",
        "warn_missing_text_title": "Missing text",
        "warn_missing_text_body": "Enter the text for the watermark.",
        "warn_missing_logo_title": "Missing logo",
        "warn_missing_logo_body": "Choose a logo file for the watermark.",
        "warn_missing_image_title": "Missing image",
        "warn_missing_image_body": "Choose an input image first.",
        "dlg_save_image_title": "Save image",
        "dlg_save_image_filter": "Images (*.jpg *.jpeg *.png *.webp);;All files (*)",
        "info_saved_title": "Saved",
        "info_saved_body": "Image saved to:\n{path}",
        "error_save_title": "Error",
        "error_save_body": "Could not save the image:\n{error}",
        "warn_missing_images_title": "Missing images",
        "warn_missing_images_body": "Add one or more images first.",
        "dlg_save_zip_title": "Save ZIP",
        "dlg_save_zip_filter": "ZIP (*.zip);;All files (*)",
        "error_logo_title": "Logo error",
        "error_logo_body": "Could not open the logo:\n{error}",
        "error_file_title": "File error",
        "error_file_body": "Could not open {name}:\n{error}\nThis file will be skipped.",
        "info_zip_created_title": "ZIP created",
        "info_zip_created_body": "Images processed and saved to:\n{path}",
        "error_zip_title": "Error",
        "error_zip_body": "Could not create the ZIP:\n{error}",
        "no_file": "No file",
    },
    "es": {
        "app_title": "SimpleWatermark",
        "hint_no_images": "Arrastrá imágenes acá\n(o usá el botón 'Elegir imágenes…')",
        "btn_choose_images": "Elegir imágenes…",
        "btn_choose_logo": "Elegir logo…",
        "language_label": "Idioma:",
        "lang_en": "Inglés",
        "lang_es": "Español",
        "form_type": "Tipo:",
        "mode_text": "Texto",
        "mode_logo": "Logo",
        "form_text": "Texto:",
        "form_logo": "Logo:",
        "form_position": "Posición:",
        "form_rotation": "Rotación:",
        "form_opacity": "Opacidad (%):",
        "form_margin": "Margen (px):",
        "form_font_size": "Tamaño texto:",
        "form_logo_scale": "Escala logo:",
        "chk_auto_logo": "Auto tamaño (lado largo)",
        "chk_strong_shadow": "Sombreado extra (texto)",
        "chk_logo_sharpen": "Ajustar nitidez (logo)",
        "form_output_format": "Formato salida:",
        "format_same_as_input": "Igual que original",
        "chk_preserve_alpha": "Conservar transparencia (si aplica)",
        "btn_preview": "Previsualizar",
        "btn_save_image": "Guardar imagen…",
        "btn_batch_zip": "Procesar lote (ZIP)…",
        "dlg_choose_images_title": "Elegir imágenes",
        "dlg_choose_images_filter": (
            "Imágenes (*.jpg *.jpeg *.png *.webp *.bmp);;Todos los archivos (*)"
        ),
        "dlg_choose_logo_title": "Elegir logo",
        "dlg_choose_logo_filter": (
            "Imágenes (*.png *.jpg *.jpeg *.webp *.bmp);;Todos los archivos (*)"
        ),
        "error_open_image_title": "Error",
        "error_open_image_body": "No se pudo abrir la imagen:\n{error}",
        "warn_missing_text_title": "Falta texto",
        "warn_missing_text_body": "Ingresá el texto para la marca de agua.",
        "warn_missing_logo_title": "Falta logo",
        "warn_missing_logo_body": "Elegí un archivo de logo para la marca de agua.",
        "warn_missing_image_title": "Falta imagen",
        "warn_missing_image_body": "Elegí primero una imagen de entrada.",
        "dlg_save_image_title": "Guardar imagen",
        "dlg_save_image_filter": "Imágenes (*.jpg *.jpeg *.png *.webp);;Todos los archivos (*)",
        "info_saved_title": "Guardado",
        "info_saved_body": "Imagen guardada en:\n{path}",
        "error_save_title": "Error",
        "error_save_body": "No se pudo guardar la imagen:\n{error}",
        "warn_missing_images_title": "Faltan imágenes",
        "warn_missing_images_body": "Agregá primero una o más imágenes.",
        "dlg_save_zip_title": "Guardar ZIP",
        "dlg_save_zip_filter": "ZIP (*.zip);;Todos los archivos (*)",
        "error_logo_title": "Error de logo",
        "error_logo_body": "No se pudo abrir el logo:\n{error}",
        "error_file_title": "Error en archivo",
        "error_file_body": "No se pudo abrir {name}:\n{error}\nSe omite este archivo.",
        "info_zip_created_title": "ZIP creado",
        "info_zip_created_body": "Imágenes procesadas y guardadas en:\n{path}",
        "error_zip_title": "Error",
        "error_zip_body": "No se pudo crear el ZIP:\n{error}",
        "no_file": "Ningún archivo",
    },
}


def translate(lang: str, key: str) -> str:
    return TRANSLATIONS.get(lang, TRANSLATIONS["en"]).get(key, key)


MAX_PREVIEW_SIDE = 1600


if _PYSIDE6_AVAILABLE:
    class ImageListWidget(QListWidget):
        files_dropped = Signal(list)

        def __init__(self, hint_text: str, parent: QWidget | None = None) -> None:
            super().__init__(parent)
            self.setAcceptDrops(True)
            # Floating UX hint label when there are no images
            self._hint_label = QLabel(hint_text, self.viewport())
            self._hint_label.setAlignment(Qt.AlignCenter)
            self._hint_label.setStyleSheet("color: gray;")
            self._hint_label.setAttribute(Qt.WA_TransparentForMouseEvents)
            self._update_hint_visibility()

        def dragEnterEvent(self, event) -> None:  # type: ignore[override]
            if event.mimeData().hasUrls():
                event.acceptProposedAction()
            else:
                event.ignore()

        def dragMoveEvent(self, event) -> None:  # type: ignore[override]
            if event.mimeData().hasUrls():
                event.acceptProposedAction()
            else:
                event.ignore()

        def dropEvent(self, event) -> None:  # type: ignore[override]
            urls = event.mimeData().urls()
            files: list[str] = []
            for u in urls:
                local = u.toLocalFile()
                if local:
                    files.append(local)
            if files:
                self.files_dropped.emit(files)
            event.acceptProposedAction()

        def resizeEvent(self, event) -> None:  # type: ignore[override]
            super().resizeEvent(event)
            if self._hint_label is not None:
                self._hint_label.setGeometry(self.viewport().rect())

        def set_hint_text(self, text: str) -> None:
            if self._hint_label is not None:
                self._hint_label.setText(text)

        def _update_hint_visibility(self) -> None:
            if self.count() == 0:
                self._hint_label.show()
                self._hint_label.setGeometry(self.viewport().rect())
            else:
                self._hint_label.hide()


    class CenterHandle(QSplitterHandle):
        def __init__(self, orientation, parent) -> None:
            super().__init__(orientation, parent)

        def paintEvent(self, event) -> None:  # type: ignore[override]
            from PySide6.QtGui import QColor, QPainter

            painter = QPainter(self)
            painter.fillRect(event.rect(), self.palette().window())

            w = self.width()
            h = self.height()
            center_y = h // 2
            radius = 2
            spacing = 6
            color = QColor("#888888")
            painter.setBrush(color)
            painter.setPen(Qt.NoPen)

            for i in (-1, 0, 1):
                cy = center_y + i * spacing
                cx = w // 2
                painter.drawEllipse(cx - radius, cy - radius, radius * 2, radius * 2)

            painter.end()


    class CenterSplitter(QSplitter):
        def createHandle(self) -> QSplitterHandle:  # type: ignore[override]
            return CenterHandle(self.orientation(), self)


    class WatermarkWindow(QMainWindow):
        def __init__(self) -> None:
            super().__init__()
            self.current_lang: str = "en"
            self.setWindowTitle(translate(self.current_lang, "app_title"))
            self.resize(1100, 700)

            self.input_paths: list[Path] = []
            self.logo_path: Path | None = None
            self.current_image: Image.Image | None = None
            # Full-resolution image corresponding to what is displayed
            self.current_result_full: Image.Image | None = None
            # Downscaled version shown in the preview
            self.current_result_preview: Image.Image | None = None
            self.last_dir: Path = Path.home()

            self._build_ui()

        # UI -----------------------------------------------------------------
        def _build_ui(self) -> None:
            splitter = CenterSplitter(Qt.Horizontal)
            self.setCentralWidget(splitter)
            splitter.setHandleWidth(6)

            # Preview panel
            left = QWidget()
            left_layout = QVBoxLayout(left)
            self.preview_label = QLabel()
            self.preview_label.setAlignment(Qt.AlignCenter)
            self.preview_label.setStyleSheet("background-color: #333333;")
            # Allow the preview to shrink without forcing a large minimum size
            self.preview_label.setMinimumSize(0, 0)
            self.preview_label.setSizePolicy(
                QSizePolicy.Ignored, QSizePolicy.Ignored
            )
            left_layout.addWidget(self.preview_label, 1)

            splitter.addWidget(left)

            # Controls panel
            right = QWidget()
            right_layout = QVBoxLayout(right)

            # Language selector
            lang_row = QHBoxLayout()
            lang_label = QLabel(translate(self.current_lang, "language_label"))
            self.lang_combo = QComboBox()
            self.lang_combo.addItem(translate(self.current_lang, "lang_en"), "en")
            self.lang_combo.addItem(translate(self.current_lang, "lang_es"), "es")
            self.lang_combo.setCurrentIndex(0)
            self.lang_combo.currentIndexChanged.connect(self._on_language_changed)
            lang_row.addWidget(lang_label)
            lang_row.addWidget(self.lang_combo)
            right_layout.addLayout(lang_row)

            # Image list and buttons
            img_row = QHBoxLayout()
            self.btn_add_images = QPushButton(
                translate(self.current_lang, "btn_choose_images")
            )
            self.btn_add_images.clicked.connect(self.add_images)
            img_row.addWidget(self.btn_add_images)
            right_layout.addLayout(img_row)

            self.list_widget = ImageListWidget(
                translate(self.current_lang, "hint_no_images")
            )
            self.list_widget.currentRowChanged.connect(self.on_image_selected)
            self.list_widget.files_dropped.connect(self.on_files_dropped)
            right_layout.addWidget(self.list_widget, 1)

            # Controls form
            form = QFormLayout()

            # Type
            self.mode_combo = QComboBox()
            self.mode_combo.addItem(translate(self.current_lang, "mode_text"), "text")
            self.mode_combo.addItem(translate(self.current_lang, "mode_logo"), "logo")
            self.mode_combo.currentIndexChanged.connect(self._update_mode_ui)
            form.addRow(translate(self.current_lang, "form_type"), self.mode_combo)

            # Text
            self.text_edit = QLineEdit()
            form.addRow(translate(self.current_lang, "form_text"), self.text_edit)

            # Logo
            logo_row = QHBoxLayout()
            self.logo_label = QLabel(translate(self.current_lang, "no_file"))
            self.btn_logo = QPushButton(translate(self.current_lang, "btn_choose_logo"))
            self.btn_logo.clicked.connect(self.select_logo)
            logo_row.addWidget(self.logo_label, 1)
            logo_row.addWidget(self.btn_logo)
            form.addRow(translate(self.current_lang, "form_logo"), logo_row)

            # Position
            self.position_combo = QComboBox()
            self.position_combo.addItem("Bottom-right", "bottom-right")
            self.position_combo.addItem("Bottom-left", "bottom-left")
            self.position_combo.addItem("Top-right", "top-right")
            self.position_combo.addItem("Top-left", "top-left")
            self.position_combo.addItem("Center", "center")
            form.addRow(translate(self.current_lang, "form_position"), self.position_combo)

            # Rotation
            self.rotation_value = 0
            rotate_row = QHBoxLayout()
            btn_rot_left = QPushButton("↺")
            btn_rot_left.setFixedWidth(28)
            btn_rot_left.clicked.connect(lambda: self._step_rotation(-90))
            btn_rot_right = QPushButton("↻")
            btn_rot_right.setFixedWidth(28)
            btn_rot_right.clicked.connect(lambda: self._step_rotation(90))
            self.rotate_label = QLabel("0°")
            self.rotate_label.setAlignment(Qt.AlignCenter)
            self.rotate_label.setFixedWidth(40)
            rotate_row.addWidget(btn_rot_left)
            rotate_row.addWidget(self.rotate_label)
            rotate_row.addWidget(btn_rot_right)
            form.addRow(translate(self.current_lang, "form_rotation"), rotate_row)

            # Opacity
            self.opacity_slider = QSlider(Qt.Horizontal)
            self.opacity_slider.setRange(0, 100)
            self.opacity_slider.setValue(60)
            opacity_row = QHBoxLayout()
            opacity_row.addWidget(self.opacity_slider, 1)
            self.opacity_label = QLabel("60%")
            self.opacity_label.setFixedWidth(40)
            self.opacity_label.setAlignment(Qt.AlignCenter)
            opacity_row.addWidget(self.opacity_label)
            self.opacity_slider.valueChanged.connect(self._on_opacity_slider_change)
            form.addRow(translate(self.current_lang, "form_opacity"), opacity_row)

            # Margin
            self.margin_spin = QSpinBox()
            self.margin_spin.setRange(0, 200)
            self.margin_spin.setValue(20)
            form.addRow(translate(self.current_lang, "form_margin"), self.margin_spin)

            # Text size
            self.font_spin = QSpinBox()
            self.font_spin.setRange(8, 128)
            self.font_spin.setValue(32)
            form.addRow(translate(self.current_lang, "form_font_size"), self.font_spin)

            # Logo scale
            self.scale_spin = QDoubleSpinBox()
            self.scale_spin.setRange(0.05, 1.5)
            self.scale_spin.setSingleStep(0.05)
            self.scale_spin.setValue(0.25)
            form.addRow(translate(self.current_lang, "form_logo_scale"), self.scale_spin)

            # Auto scale on longest side
            self.auto_logo_check = QCheckBox(
                translate(self.current_lang, "chk_auto_logo")
            )
            self.auto_logo_check.setChecked(True)
            form.addRow("", self.auto_logo_check)

            # Extra options
            self.strong_shadow_check = QCheckBox(
                translate(self.current_lang, "chk_strong_shadow")
            )
            form.addRow("", self.strong_shadow_check)

            self.logo_sharpen_check = QCheckBox(
                translate(self.current_lang, "chk_logo_sharpen")
            )
            form.addRow("", self.logo_sharpen_check)

            # Output format
            self.format_combo = QComboBox()
            self.format_combo.addItem(
                translate(self.current_lang, "format_same_as_input")
            )
            self.format_combo.addItem("JPG")
            self.format_combo.addItem("PNG")
            form.addRow(
                translate(self.current_lang, "form_output_format"), self.format_combo
            )

            self.preserve_alpha_check = QCheckBox(
                translate(self.current_lang, "chk_preserve_alpha")
            )
            self.preserve_alpha_check.setChecked(True)
            form.addRow("", self.preserve_alpha_check)

            right_layout.addLayout(form)

            # Buttons
            btn_row = QHBoxLayout()
            self.btn_preview = QPushButton(translate(self.current_lang, "btn_preview"))
            self.btn_preview.clicked.connect(self.update_preview)
            self.btn_save = QPushButton(translate(self.current_lang, "btn_save_image"))
            self.btn_save.clicked.connect(self.save_single)
            self.btn_zip = QPushButton(translate(self.current_lang, "btn_batch_zip"))
            self.btn_zip.clicked.connect(self.save_batch_zip)
            btn_row.addWidget(self.btn_preview)
            btn_row.addWidget(self.btn_save)
            btn_row.addWidget(self.btn_zip)
            right_layout.addLayout(btn_row)

            # Progress
            self.progress = QProgressBar()
            self.progress.setRange(0, 100)
            self.progress.setValue(0)
            right_layout.addWidget(self.progress)

            splitter.addWidget(right)
            # Give more initial space to the preview; user can adjust via splitter
            splitter.setStretchFactor(0, 4)
            splitter.setStretchFactor(1, 1)
            splitter.setSizes([800, 400])

            self._update_mode_ui()

        def _on_language_changed(self, index: int) -> None:
            lang_code = self.lang_combo.itemData(index) or "en"
            self.current_lang = str(lang_code)
            self._retranslate_ui()

        def _retranslate_ui(self) -> None:
            self.setWindowTitle(translate(self.current_lang, "app_title"))
            self.btn_add_images.setText(
                translate(self.current_lang, "btn_choose_images")
            )
            self.list_widget.set_hint_text(
                translate(self.current_lang, "hint_no_images")
            )

            # Language combo labels
            # Order: en, es
            self.lang_combo.setItemText(
                0, translate(self.current_lang, "lang_en")
            )
            self.lang_combo.setItemText(
                1, translate(self.current_lang, "lang_es")
            )

            # Form labels and controls
            self.mode_combo.setItemText(
                0, translate(self.current_lang, "mode_text")
            )
            self.mode_combo.setItemText(
                1, translate(self.current_lang, "mode_logo")
            )

            self.logo_label.setText(
                self.logo_path.name
                if self.logo_path is not None
                else translate(self.current_lang, "no_file")
            )
            self.btn_logo.setText(translate(self.current_lang, "btn_choose_logo"))

            # Position combo visible texts (userData keeps the codes)
            self.position_combo.setItemText(0, "Bottom-right")
            self.position_combo.setItemText(1, "Bottom-left")
            self.position_combo.setItemText(2, "Top-right")
            self.position_combo.setItemText(3, "Top-left")
            self.position_combo.setItemText(4, "Center")

            self.auto_logo_check.setText(
                translate(self.current_lang, "chk_auto_logo")
            )
            self.strong_shadow_check.setText(
                translate(self.current_lang, "chk_strong_shadow")
            )
            self.logo_sharpen_check.setText(
                translate(self.current_lang, "chk_logo_sharpen")
            )
            self.preserve_alpha_check.setText(
                translate(self.current_lang, "chk_preserve_alpha")
            )

            self.btn_preview.setText(translate(self.current_lang, "btn_preview"))
            self.btn_save.setText(translate(self.current_lang, "btn_save_image"))
            self.btn_zip.setText(translate(self.current_lang, "btn_batch_zip"))

        # Helpers -------------------------------------------------------------
        def add_images(self) -> None:
            files, _ = QFileDialog.getOpenFileNames(
                self,
                translate(self.current_lang, "dlg_choose_images_title"),
                str(self.last_dir),
                translate(self.current_lang, "dlg_choose_images_filter"),
            )
            if not files:
                return
            self._add_files(files)

        def on_files_dropped(self, files: list[str]) -> None:
            self._add_files(files)

        def _add_files(self, files: list[str]) -> None:
            valid_exts = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
            first_parent: Path | None = None
            for f in files:
                p = Path(f)
                if not p.is_file() or p.suffix.lower() not in valid_exts:
                    continue
                if p not in self.input_paths:
                    self.input_paths.append(p)
                    self.list_widget.addItem(QListWidgetItem(p.name))
                if first_parent is None:
                    first_parent = p.parent
            if first_parent is not None:
                self.last_dir = first_parent
            self.list_widget._update_hint_visibility()
            if self.input_paths and self.list_widget.currentRow() < 0:
                self.list_widget.setCurrentRow(0)

        def on_image_selected(self, row: int) -> None:
            if row < 0 or row >= len(self.input_paths):
                return
            self.load_base_image(self.input_paths[row])

        def load_base_image(self, path: Path) -> None:
            try:
                img = Image.open(path)
                img = ImageOps.exif_transpose(img)
            except Exception as exc:  # noqa: BLE001
                QMessageBox.critical(
                    self,
                    translate(self.current_lang, "error_open_image_title"),
                    translate(self.current_lang, "error_open_image_body").format(error=exc),
                )
                return
            self.current_image = img
            self.show_image(img)

        def _update_result_images(self, img: Image.Image) -> None:
            """Update the full-resolution image and its preview copy."""
            self.current_result_full = img
            preview = img.copy()
            preview.thumbnail((MAX_PREVIEW_SIDE, MAX_PREVIEW_SIDE), Image.LANCZOS)
            self.current_result_preview = preview

        def show_image(self, img: Image.Image | None = None) -> None:
            if img is not None:
                self._update_result_images(img)

            if self.current_result_preview is None:
                return

            qim = ImageQt(self.current_result_preview)
            pix = QPixmap.fromImage(qim)
            if pix.isNull():
                return
            # Fit to label size while keeping aspect ratio
            label_size = self.preview_label.size()
            if label_size.width() > 0 and label_size.height() > 0:
                pix = pix.scaled(
                    label_size, Qt.KeepAspectRatio, Qt.SmoothTransformation
                )
            self.preview_label.setPixmap(pix)

        def resizeEvent(self, event) -> None:  # type: ignore[override]
            super().resizeEvent(event)
            # Always reuse the already-computed preview image
            if self.current_result_preview is not None:
                self.show_image()

        def select_logo(self) -> None:
            file, _ = QFileDialog.getOpenFileName(
                self,
                translate(self.current_lang, "dlg_choose_logo_title"),
                str(self.last_dir),
                translate(self.current_lang, "dlg_choose_logo_filter"),
            )
            if not file:
                return
            self.logo_path = Path(file)
            self.logo_label.setText(self.logo_path.name)
            self.last_dir = self.logo_path.parent

        def _update_mode_ui(self) -> None:
            is_text = (self.mode_combo.currentData() == "text")
            self.text_edit.setEnabled(is_text)
            self.strong_shadow_check.setEnabled(is_text)
            self.logo_label.setEnabled(not is_text)
            self.logo_sharpen_check.setEnabled(not is_text)

        def _get_common_params(self) -> dict:
            opacity_pct = self.opacity_slider.value()
            opacity = int(round((opacity_pct / 100) * 255))
            return {
                "position": self.position_combo.currentData() or self.position_combo.currentText(),
                "opacity": opacity,
                "margin": self.margin_spin.value(),
            }

        def _on_opacity_slider_change(self, value: int) -> None:
            self.opacity_label.setText(f"{value}%")

        def _step_rotation(self, delta: int) -> None:
            self.rotation_value = (self.rotation_value + delta) % 360
            self.rotate_label.setText(f"{self.rotation_value}°")
            if self.current_image is not None:
                # Update only the rotated base view without watermark
                img = self.current_image.rotate(-self.rotation_value, expand=True)
                self.show_image(img)

        def _apply_watermark_to_image(self, base_img: Image.Image) -> Image.Image | None:
            params = self._get_common_params()

            # Rotation
            deg = int(self.rotation_value) % 360
            if deg:
                base_img = base_img.rotate(-deg, expand=True)

            if self.mode_combo.currentData() == "text":
                text = self.text_edit.text().strip()
                if not text:
                    QMessageBox.warning(
                        self,
                        translate(self.current_lang, "warn_missing_text_title"),
                        translate(self.current_lang, "warn_missing_text_body"),
                    )
                    return None
                return add_text_watermark(
                    image=base_img,
                    text=text,
                    position=params["position"],
                    opacity=params["opacity"],
                    margin=params["margin"],
                    font_size=self.font_spin.value(),
                    color="#FFFFFF",
                    strong_shadow=self.strong_shadow_check.isChecked(),
                )

            if self.logo_path is None:
                QMessageBox.warning(
                    self,
                    translate(self.current_lang, "warn_missing_logo_title"),
                    translate(self.current_lang, "warn_missing_logo_body"),
                )
                return None

            scale_basis = "longest" if self.auto_logo_check.isChecked() else "width"

            return add_logo_watermark(
                image=base_img,
                logo_path=self.logo_path,
                position=params["position"],
                opacity=params["opacity"],
                margin=params["margin"],
                scale=float(self.scale_spin.value()),
                scale_basis=scale_basis,
                sharpen=self.logo_sharpen_check.isChecked(),
            )

        def update_preview(self) -> None:
            if not self.input_paths or self.list_widget.currentRow() < 0:
                QMessageBox.warning(
                    self,
                    translate(self.current_lang, "warn_missing_image_title"),
                    translate(self.current_lang, "warn_missing_image_body"),
                )
                return
            base = self.current_image
            if base is None:
                self.load_base_image(self.input_paths[self.list_widget.currentRow()])
                base = self.current_image
            if base is None:
                return
            result = self._apply_watermark_to_image(base.copy())
            if result is None:
                return
            self.show_image(result)

        def _decide_format(self, src_suffix: str) -> tuple[str, str]:
            choice = self.format_combo.currentText()
            if choice == "JPG":
                return ".jpg", "JPEG"
            if choice == "PNG":
                return ".png", "PNG"
            s = src_suffix.lower()
            if s in {".jpg", ".jpeg"}:
                return ".jpg", "JPEG"
            if s == ".png":
                return ".png", "PNG"
            if s == ".webp":
                return ".webp", "WEBP"
            return ".png", "PNG"

        def save_single(self) -> None:
            if not self.input_paths or self.list_widget.currentRow() < 0:
                QMessageBox.warning(
                    self,
                    translate(self.current_lang, "warn_missing_image_title"),
                    translate(self.current_lang, "warn_missing_image_body"),
                )
                return
            src = self.input_paths[self.list_widget.currentRow()]
            try:
                base = Image.open(src)
                base = ImageOps.exif_transpose(base)
            except Exception as exc:  # noqa: BLE001
                QMessageBox.critical(
                    self,
                    translate(self.current_lang, "error_open_image_title"),
                    translate(self.current_lang, "error_open_image_body").format(
                        error=exc
                    ),
                )
                return
            result = self._apply_watermark_to_image(base)
            if result is None:
                return

            ext, fmt = self._decide_format(src.suffix)
            preserve_alpha = self.preserve_alpha_check.isChecked() and fmt in {
                "PNG",
                "WEBP",
            }

            file, _ = QFileDialog.getSaveFileName(
                self,
                translate(self.current_lang, "dlg_save_image_title"),
                str(self.last_dir / f"{src.stem}_wm"),
                translate(self.current_lang, "dlg_save_image_filter"),
            )
            if not file:
                return
            out_path = Path(file).with_suffix(ext)
            self.last_dir = out_path.parent

            if result.mode == "RGBA" and not preserve_alpha:
                background = Image.new("RGB", result.size, (255, 255, 255))
                background.paste(result, mask=result.split()[3])
                save_img = background
            else:
                save_img = result

            try:
                save_img.save(out_path, format=fmt)
                QMessageBox.information(
                    self,
                    translate(self.current_lang, "info_saved_title"),
                    translate(self.current_lang, "info_saved_body").format(
                        path=out_path
                    ),
                )
            except Exception as exc:  # noqa: BLE001
                QMessageBox.critical(
                    self,
                    translate(self.current_lang, "error_save_title"),
                    translate(self.current_lang, "error_save_body").format(
                        error=exc
                    ),
                )

        def save_batch_zip(self) -> None:
            if not self.input_paths:
                QMessageBox.warning(
                    self,
                    translate(self.current_lang, "warn_missing_images_title"),
                    translate(self.current_lang, "warn_missing_images_body"),
                )
                return

            is_logo_mode = (self.mode_combo.currentData() == "logo")
            if is_logo_mode and self.logo_path is None:
                QMessageBox.warning(
                    self,
                    translate(self.current_lang, "warn_missing_logo_title"),
                    translate(self.current_lang, "warn_missing_logo_body"),
                )
                return

            zip_file, _ = QFileDialog.getSaveFileName(
                self,
                translate(self.current_lang, "dlg_save_zip_title"),
                str(self.last_dir / "watermarked.zip"),
                translate(self.current_lang, "dlg_save_zip_filter"),
            )
            if not zip_file:
                return

            zip_path = Path(zip_file).with_suffix(".zip")
            self.last_dir = zip_path.parent
            total = len(self.input_paths)
            if total <= 0:
                return
            self.progress.setRange(0, total)
            self.progress.setValue(0)

            base_logo: Image.Image | None = None
            prepared_logos: dict[tuple[int, int], Image.Image] = {}

            if is_logo_mode:
                try:
                    base_logo = Image.open(self.logo_path)  # type: ignore[arg-type]
                    base_logo = base_logo.convert("RGBA")
                except Exception as exc:  # noqa: BLE001
                    QMessageBox.critical(
                        self,
                        translate(self.current_lang, "error_logo_title"),
                        translate(self.current_lang, "error_logo_body").format(
                            error=exc
                        ),
                    )
                    return

            try:
                with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                    processed = 0
                    for src in self.input_paths:
                        try:
                            base = Image.open(src)
                            base = ImageOps.exif_transpose(base)
                        except Exception as exc:  # noqa: BLE001
                            QMessageBox.warning(
                                self,
                                translate(self.current_lang, "error_file_title"),
                                translate(self.current_lang, "error_file_body").format(
                                    name=src.name,
                                    error=exc,
                                ),
                            )
                            continue

                        if not is_logo_mode:
                            result = self._apply_watermark_to_image(base)
                            if result is None:
                                return
                        else:
                            params = self._get_common_params()
                            deg = int(self.rotation_value) % 360
                            if deg:
                                base = base.rotate(-deg, expand=True)

                            scale_basis = (
                                "longest"
                                if self.auto_logo_check.isChecked()
                                else "width"
                            )
                            key = (base.width, base.height)
                            if key not in prepared_logos:
                                prepared_logos[key] = prepare_logo_for_image(
                                    logo=base_logo,  # type: ignore[arg-type]
                                    image_size=(base.width, base.height),
                                    scale=float(self.scale_spin.value()),
                                    scale_basis=scale_basis,
                                    opacity=params["opacity"],
                                    sharpen=self.logo_sharpen_check.isChecked(),
                                )
                            prepared_logo = prepared_logos[key]
                            result = add_logo_watermark_prepared(
                                image=base,
                                prepared_logo=prepared_logo,
                                position=params["position"],
                                margin=params["margin"],
                            )

                        ext, fmt = self._decide_format(src.suffix)
                        preserve_alpha = self.preserve_alpha_check.isChecked() and fmt in {
                            "PNG",
                            "WEBP",
                        }

                        if result.mode == "RGBA" and not preserve_alpha:
                            background = Image.new("RGB", result.size, (255, 255, 255))
                            background.paste(result, mask=result.split()[3])
                            save_img = background
                        else:
                            save_img = result

                        buf = io.BytesIO()
                        save_img.save(buf, format=fmt)
                        buf.seek(0)
                        out_name = f"{src.stem}_wm{ext}"
                        zf.writestr(out_name, buf.read())

                        processed += 1
                        self.progress.setValue(processed)
                        QApplication.processEvents()

                QMessageBox.information(
                    self,
                    translate(self.current_lang, "info_zip_created_title"),
                    translate(self.current_lang, "info_zip_created_body").format(
                        path=zip_path
                    ),
                )
            except Exception as exc:  # noqa: BLE001
                QMessageBox.critical(
                    self,
                    translate(self.current_lang, "error_zip_title"),
                    translate(self.current_lang, "error_zip_body").format(
                        error=exc
                    ),
                )


def main() -> None:
    if not _PYSIDE6_AVAILABLE:
        print(
            'The GUI requires PySide6. Install it with: pip install "simplewatermark[gui]"',
            file=sys.stderr,
        )
        sys.exit(2)
    app = QApplication(sys.argv)
    win = WatermarkWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
