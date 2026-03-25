from __future__ import annotations

import io
import sys
import zipfile
from pathlib import Path

from PIL import Image, ImageOps, ImageDraw, ImageFont
from PIL.ImageQt import ImageQt

from .core import (
    add_logo_watermark,
    add_logo_watermark_prepared,
    add_text_watermark,
    prepare_logo_for_image,
    calculate_position,
)
from .pdf_core import (
    add_text_watermark_pdf,
    add_logo_watermark_pdf,
    _open_pdf_safe,
    calculate_pdf_position,
    ProtectedPDFError,
)

import fitz  # PyMuPDF

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap, QColor, QImage
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QProgressBar,
    QSlider,
    QSpinBox,
    QDoubleSpinBox,
    QSplitter,
    QSplitterHandle,
    QVBoxLayout,
    QWidget,
    QSizePolicy,
    QTabWidget,
    QRadioButton,
    QColorDialog,
)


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
        "form_text_color": "Text color:",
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
        "tab_images": "Images",
        "tab_pdf": "PDF",
        "btn_choose_pdfs": "Choose PDFs…",
        "hint_no_pdfs": "Drag PDF files here\n(or use the 'Choose PDFs…' button)",
        "form_pdf_mode": "Watermark type:",
        "form_pdf_text": "Text:",
        "form_pdf_logo": "Logo:",
        "form_pdf_position": "Position:",
        "form_pdf_angle": "Rotation (deg):",
        "form_pdf_page": "Page preview:",
        "form_pdf_opacity": "Opacity (%):",
        "form_pdf_margin": "Margin (pt):",
        "form_pdf_font_size": "Text size (pt):",
        "form_pdf_logo_scale": "Logo scale:",
        "chk_pdf_mosaic": "Mosaic (all positions)",
        "pdf_mode_text": "Text",
        "pdf_mode_logo": "Logo",
        "pdf_mode_overlay": "Overlay (front)",
        "pdf_mode_underlay": "Underlay (behind)",
        "btn_apply_pdf": "Apply watermark…",
        "warn_missing_pdf_title": "Missing PDF",
        "warn_missing_pdf_body": "Choose an input PDF first.",
        "warn_missing_pdfs_title": "Missing PDFs",
        "warn_missing_pdfs_body": "Add one or more PDF files first.",
        "dlg_choose_pdfs_title": "Choose PDFs",
        "dlg_choose_pdfs_filter": "PDF files (*.pdf);;All files (*)",
        "dlg_save_pdf_title": "Save PDF",
        "dlg_save_pdf_filter": "PDF files (*.pdf);;All files (*)",
        "error_pdf_title": "PDF error",
        "error_pdf_body": "Could not process the PDF:\n{error}",
        "info_pdf_saved_title": "Saved",
        "info_pdf_saved_body": "PDF saved to:\n{path}",
        "warn_pdf_encrypted_title": "Protected PDF",
        "warn_pdf_encrypted_body": "The PDF is encrypted or password-protected and cannot be processed.",
        "hint_pdf_underlay": "Underlay may be invisible on pages with opaque backgrounds.",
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
        "form_text_color": "Color de texto:",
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
        "dlg_choose_images_filter": "Imágenes (*.jpg *.jpeg *.png *.webp *.bmp);;Todos los archivos (*)",
        "dlg_choose_logo_title": "Elegir logo",
        "dlg_choose_logo_filter": "Imágenes (*.png *.jpg *.jpeg *.webp *.bmp);;Todos los archivos (*)",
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
        "tab_images": "Imágenes",
        "tab_pdf": "PDF",
        "btn_choose_pdfs": "Elegir PDFs…",
        "hint_no_pdfs": "Arrastrá archivos PDF acá\n(o usá el botón 'Elegir PDFs…')",
        "form_pdf_mode": "Tipo de marca:",
        "form_pdf_text": "Texto:",
        "form_pdf_logo": "Logo:",
        "form_pdf_position": "Posición:",
        "form_pdf_angle": "Rotación (°):",
        "form_pdf_page": "Vista página:",
        "form_pdf_opacity": "Opacidad (%):",
        "form_pdf_margin": "Margen (pt):",
        "form_pdf_font_size": "Tamaño texto (pt):",
        "form_pdf_logo_scale": "Escala logo:",
        "chk_pdf_mosaic": "Mosaico (9 posiciones)",
        "pdf_mode_text": "Texto",
        "pdf_mode_logo": "Logo",
        "pdf_mode_overlay": "Encima (overlay)",
        "pdf_mode_underlay": "Debajo (underlay)",
        "btn_apply_pdf": "Aplicar marca…",
        "warn_missing_pdf_title": "Falta PDF",
        "warn_missing_pdf_body": "Elegí primero un PDF de entrada.",
        "warn_missing_pdfs_title": "Faltan PDFs",
        "warn_missing_pdfs_body": "Agregá primero uno o más archivos PDF.",
        "dlg_choose_pdfs_title": "Elegir PDFs",
        "dlg_choose_pdfs_filter": "Archivos PDF (*.pdf);;Todos los archivos (*)",
        "dlg_save_pdf_title": "Guardar PDF",
        "dlg_save_pdf_filter": "Archivos PDF (*.pdf);;Todos los archivos (*)",
        "error_pdf_title": "Error de PDF",
        "error_pdf_body": "No se pudo procesar el PDF:\n{error}",
        "info_pdf_saved_title": "Guardado",
        "info_pdf_saved_body": "PDF guardado en:\n{path}",
        "warn_pdf_encrypted_title": "PDF protegido",
        "warn_pdf_encrypted_body": "El PDF está encriptado o protegido con contraseña y no se puede procesar.",
        "hint_pdf_underlay": "El underlay puede no verse en páginas con fondos opacos.",
    },
}


def translate(lang: str, key: str) -> str:
    return TRANSLATIONS.get(lang, TRANSLATIONS["en"]).get(key, key)


MAX_PREVIEW_SIDE = 1600


class ImageListWidget(QListWidget):
    files_dropped = Signal(list)

    def __init__(self, hint_text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(True)
        # Hint UX cuando no hay imágenes: label flotante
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
        from PySide6.QtGui import QPainter, QColor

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


class PositionGrid(QWidget):
    """Selector gráfico de posición (3x3) para la marca de agua.

    Internamente trabaja con las posiciones soportadas por core.py:
    top-left, top-right, bottom-left, bottom-right, center.
    """

    positionChanged = Signal(str)

    def __init__(self, initial: str = "bottom-right", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(80, 80)
        # Celdas que correspondan a posiciones válidas (3x3 completo)
        self._cell_mapping: dict[tuple[int, int], str] = {
            (0, 0): "top-left",
            (0, 1): "top-center",
            (0, 2): "top-right",
            (1, 0): "middle-left",
            (1, 1): "center",
            (1, 2): "middle-right",
            (2, 0): "bottom-left",
            (2, 1): "bottom-center",
            (2, 2): "bottom-right",
        }
        # Invertido para búsquedas rápidas
        self._pos_to_cell = {v: k for k, v in self._cell_mapping.items()}
        self._selected_cell: tuple[int, int] = self._pos_to_cell.get(initial, (2, 2))

        # Cursor de mano para indicar que es clickeable
        self.setCursor(Qt.PointingHandCursor)

    def position(self) -> str:
        return self._cell_mapping.get(self._selected_cell, "bottom-right")

    def set_position(self, pos: str) -> None:
        if pos in self._pos_to_cell:
            self._selected_cell = self._pos_to_cell[pos]
            self.update()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        from PySide6.QtGui import QPainter, QPen, QBrush

        painter = QPainter(self)
        w = self.width()
        h = self.height()
        cell_w = w / 3.0
        cell_h = h / 3.0

        # Fondo
        painter.fillRect(self.rect(), self.palette().base())

        # Borde externo más marcado
        outer_pen = QPen(QColor("#90a4ae"))
        outer_pen.setWidth(2)
        painter.setPen(outer_pen)
        painter.drawRect(0, 0, w - 1, h - 1)

        # Líneas internas de la grilla
        grid_pen = QPen(QColor("#cfd8dc"))
        grid_pen.setWidth(1)
        painter.setPen(grid_pen)
        for i in range(1, 3):
            x = int(i * cell_w)
            y = int(i * cell_h)
            painter.drawLine(x, 0, x, h)
            painter.drawLine(0, y, w, y)

        # Celda seleccionada (fondo suave)
        row, col = self._selected_cell
        sel_rect_x = int(col * cell_w)
        sel_rect_y = int(row * cell_h)
        sel_rect_w = int(cell_w)
        sel_rect_h = int(cell_h)
        painter.fillRect(sel_rect_x, sel_rect_y, sel_rect_w, sel_rect_h, QBrush(QColor("#cce4ff")))

        # Punto en el centro de la celda (azul intenso)
        cx = sel_rect_x + sel_rect_w // 2
        cy = sel_rect_y + sel_rect_h // 2
        radius = max(3, min(sel_rect_w, sel_rect_h) // 6)
        painter.setBrush(QBrush(QColor("#1565c0")))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(cx - radius, cy - radius, radius * 2, radius * 2)

        painter.end()

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() != Qt.LeftButton:
            return
        w = self.width()
        h = self.height()
        cell_w = w / 3.0
        cell_h = h / 3.0

        col = int(event.pos().x() // cell_w)
        row = int(event.pos().y() // cell_h)
        col = max(0, min(2, col))
        row = max(0, min(2, row))

        clicked = (row, col)
        # Solo reaccionar si la celda corresponde a una posición válida.
        if clicked in self._cell_mapping and clicked != self._selected_cell:
            self._selected_cell = clicked
            self.update()
            self.positionChanged.emit(self.position())
class PDFWatermarkTab(QWidget):
    """Pestaña para aplicar marcas de agua a PDFs usando pdf_core."""

    def __init__(self, parent: WatermarkWindow) -> None:
        super().__init__(parent)
        self.parent_window = parent
        self.current_lang = parent.current_lang
        self.input_paths: list[Path] = []
        self.logo_path: Path | None = None
        self.last_dir: Path = parent.last_dir
        self.pdf_text_color: str = "#FFFFFF"
        self.current_pdf: Path | None = None
        self.current_page_index: int = 0
        self.page_count: int = 0
        self._last_output_path: Path | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        splitter = CenterSplitter(Qt.Horizontal)
        splitter.setHandleWidth(6)
        layout.addWidget(splitter, 1)

        # Panel izquierdo: preview de PDF
        left = QWidget()
        left_layout = QVBoxLayout(left)
        self.preview_label = QLabel()
        self.preview_label.setAlignment(Qt.AlignCenter)
        self.preview_label.setStyleSheet("background-color: #333333;")
        self.preview_label.setMinimumSize(0, 0)
        self.preview_label.setSizePolicy(
            QSizePolicy.Ignored, QSizePolicy.Ignored
        )
        left_layout.addWidget(self.preview_label, 1)
        splitter.addWidget(left)

        # Panel derecho: lista de PDFs y controles
        right = QWidget()
        right_layout = QVBoxLayout(right)

        # Selector de PDFs
        pdf_row = QHBoxLayout()
        self.btn_add_pdfs = QPushButton(
            translate(self.current_lang, "btn_choose_pdfs")
        )
        self.btn_add_pdfs.clicked.connect(self.add_pdfs)
        pdf_row.addWidget(self.btn_add_pdfs)
        right_layout.addLayout(pdf_row)

        self.list_pdfs = ImageListWidget(
            translate(self.current_lang, "hint_no_pdfs")
        )
        self.list_pdfs.currentRowChanged.connect(self._on_pdf_selected)
        self.list_pdfs.files_dropped.connect(self._on_pdfs_dropped)
        right_layout.addWidget(self.list_pdfs, 1)

        form = QFormLayout()

        # Tipo de marca: texto o logo
        self.pdf_mode_combo = QComboBox()
        self.pdf_mode_combo.addItem(
            translate(self.current_lang, "pdf_mode_text"), "text"
        )
        self.pdf_mode_combo.addItem(
            translate(self.current_lang, "pdf_mode_logo"), "logo"
        )
        self.pdf_mode_combo.currentIndexChanged.connect(self._update_mode_ui)
        self.pdf_mode_combo.currentIndexChanged.connect(
            lambda _i: self._refresh_preview()
        )
        form.addRow(translate(self.current_lang, "form_pdf_mode"), self.pdf_mode_combo)

        # Texto
        self.pdf_text_edit = QLineEdit()
        form.addRow(translate(self.current_lang, "form_pdf_text"), self.pdf_text_edit)
        self.pdf_text_edit.textChanged.connect(lambda _t: self._refresh_preview())

        # Logo
        logo_row = QHBoxLayout()
        self.pdf_logo_label = QLabel(translate(self.current_lang, "no_file"))
        self.pdf_btn_logo = QPushButton(
            translate(self.current_lang, "btn_choose_logo")
        )
        self.pdf_btn_logo.clicked.connect(self.select_logo)
        logo_row.addWidget(self.pdf_logo_label, 1)
        logo_row.addWidget(self.pdf_btn_logo)
        form.addRow(translate(self.current_lang, "form_pdf_logo"), logo_row)

        # Posición
        self.pdf_position_combo = QComboBox()
        self.pdf_position_combo.addItem("Top-left", "top-left")
        self.pdf_position_combo.addItem("Top-center", "top-center")
        self.pdf_position_combo.addItem("Top-right", "top-right")
        self.pdf_position_combo.addItem("Middle-left", "middle-left")
        self.pdf_position_combo.addItem("Center", "center")
        self.pdf_position_combo.addItem("Middle-right", "middle-right")
        self.pdf_position_combo.addItem("Bottom-left", "bottom-left")
        self.pdf_position_combo.addItem("Bottom-center", "bottom-center")
        self.pdf_position_combo.addItem("Bottom-right", "bottom-right")
        self.pdf_position_grid = PositionGrid(initial="bottom-right")
        self.pdf_position_grid.positionChanged.connect(self._on_pdf_grid_position_changed)
        pdf_pos_row = QHBoxLayout()
        pdf_pos_row.addWidget(self.pdf_position_grid)
        pdf_pos_row.addWidget(self.pdf_position_combo)
        self.pdf_position_combo.hide()
        form.addRow(
            translate(self.current_lang, "form_pdf_position"),
            pdf_pos_row,
        )

        # Mosaico (9 posiciones)
        self.pdf_mosaic_check = QCheckBox(
            translate(self.current_lang, "chk_pdf_mosaic")
        )
        self.pdf_mosaic_check.stateChanged.connect(lambda _v: self._refresh_preview())
        form.addRow("", self.pdf_mosaic_check)

        # Página de preview
        self.pdf_page_spin = QSpinBox()
        self.pdf_page_spin.setRange(1, 1)
        self.pdf_page_spin.setValue(1)
        self.pdf_page_spin.valueChanged.connect(self._on_pdf_page_changed)
        form.addRow(
            translate(self.current_lang, "form_pdf_page"),
            self.pdf_page_spin,
        )

        # Rotación del watermark (grados)
        self.pdf_rotation_value = 0
        angle_row = QHBoxLayout()
        self.pdf_btn_rot_left = QPushButton("↺")
        self.pdf_btn_rot_left.setFixedWidth(28)
        self.pdf_btn_rot_left.clicked.connect(lambda: self._step_pdf_rotation(-45))
        self.pdf_btn_rot_right = QPushButton("↻")
        self.pdf_btn_rot_right.setFixedWidth(28)
        self.pdf_btn_rot_right.clicked.connect(lambda: self._step_pdf_rotation(45))
        self.pdf_angle_label = QLabel("0°")
        self.pdf_angle_label.setAlignment(Qt.AlignCenter)
        self.pdf_angle_label.setFixedWidth(40)
        angle_row.addWidget(self.pdf_btn_rot_left)
        angle_row.addWidget(self.pdf_angle_label)
        angle_row.addWidget(self.pdf_btn_rot_right)
        form.addRow(
            translate(self.current_lang, "form_pdf_angle"),
            angle_row,
        )

        # Opacidad (%)
        self.pdf_opacity_slider = QSlider(Qt.Horizontal)
        self.pdf_opacity_slider.setRange(0, 100)
        self.pdf_opacity_slider.setValue(60)
        opacity_row = QHBoxLayout()
        opacity_row.addWidget(self.pdf_opacity_slider, 1)
        self.pdf_opacity_label = QLabel("60%")
        self.pdf_opacity_label.setFixedWidth(40)
        self.pdf_opacity_label.setAlignment(Qt.AlignCenter)
        opacity_row.addWidget(self.pdf_opacity_label)
        self.pdf_opacity_slider.valueChanged.connect(self._on_opacity_slider_change)
        form.addRow(
            translate(self.current_lang, "form_pdf_opacity"),
            opacity_row,
        )

        # Margen (pt)
        self.pdf_margin_spin = QSpinBox()
        self.pdf_margin_spin.setRange(0, 200)
        self.pdf_margin_spin.setValue(20)
        self.pdf_margin_spin.valueChanged.connect(lambda _: self._refresh_preview())
        form.addRow(
            translate(self.current_lang, "form_pdf_margin"), self.pdf_margin_spin
        )

        # Tamaño texto (pt)
        self.pdf_font_spin = QSpinBox()
        self.pdf_font_spin.setRange(6, 350)
        self.pdf_font_spin.setValue(32)
        self.pdf_font_slider = QSlider(Qt.Horizontal)
        self.pdf_font_slider.setRange(6, 350)
        self.pdf_font_slider.setValue(32)
        font_row = QHBoxLayout()
        font_row.addWidget(self.pdf_font_slider, 1)
        font_row.addWidget(self.pdf_font_spin)
        form.addRow(
            translate(self.current_lang, "form_pdf_font_size"), font_row
        )
        # Sincronizar slider <-> spin y refrescar preview
        self.pdf_font_slider.valueChanged.connect(
            lambda v: (
                self.pdf_font_spin.setValue(v)
                if self.pdf_font_spin.value() != v
                else None
            )
        )
        self.pdf_font_spin.valueChanged.connect(
            lambda v: (
                self.pdf_font_slider.setValue(v)
                if self.pdf_font_slider.value() != v
                else None
            )
        )
        self.pdf_font_spin.valueChanged.connect(
            lambda _v: self._refresh_preview()
        )

        # Color texto PDF
        self.pdf_text_color_button = QPushButton(self.pdf_text_color)
        self.pdf_text_color_button.clicked.connect(self._choose_pdf_text_color)
        form.addRow(
            translate(self.current_lang, "form_text_color"),
            self.pdf_text_color_button,
        )

        # Escala logo
        self.pdf_scale_spin = QDoubleSpinBox()
        self.pdf_scale_spin.setRange(0.05, 1.5)
        self.pdf_scale_spin.setSingleStep(0.05)
        self.pdf_scale_spin.setValue(0.25)
        self.pdf_scale_slider = QSlider(Qt.Horizontal)
        self.pdf_scale_slider.setRange(5, 150)  # representamos 0.05–1.50 como 5–150
        self.pdf_scale_slider.setSingleStep(1)
        self.pdf_scale_slider.setValue(int(self.pdf_scale_spin.value() * 100))
        scale_row = QHBoxLayout()
        scale_row.addWidget(self.pdf_scale_slider, 1)
        scale_row.addWidget(self.pdf_scale_spin)
        form.addRow(
            translate(self.current_lang, "form_pdf_logo_scale"),
            scale_row,
        )
        # Sincronizar slider <-> spin y refrescar preview
        def _on_scale_slider_changed(v: int) -> None:
            val = max(5, min(150, v)) / 100.0
            if abs(self.pdf_scale_spin.value() - val) > 1e-6:
                self.pdf_scale_spin.setValue(val)
            self._refresh_preview()

        def _on_scale_spin_changed(val: float) -> None:
            iv = int(round(val * 100))
            if self.pdf_scale_slider.value() != iv:
                self.pdf_scale_slider.setValue(iv)
            self._refresh_preview()

        self.pdf_scale_slider.valueChanged.connect(_on_scale_slider_changed)
        self.pdf_scale_spin.valueChanged.connect(_on_scale_spin_changed)

        # Overlay vs underlay
        mode_row = QHBoxLayout()
        self.pdf_radio_overlay = QRadioButton(
            translate(self.current_lang, "pdf_mode_overlay")
        )
        self.pdf_radio_underlay = QRadioButton(
            translate(self.current_lang, "pdf_mode_underlay")
        )
        self.pdf_radio_overlay.setChecked(True)
        self.pdf_radio_overlay.toggled.connect(lambda _: self._refresh_preview())
        self.pdf_radio_underlay.toggled.connect(lambda _: self._refresh_preview())
        mode_row.addWidget(self.pdf_radio_overlay)
        mode_row.addWidget(self.pdf_radio_underlay)
        form.addRow("", mode_row)

        right_layout.addLayout(form)

        # Botón aplicar y progreso
        btn_row = QHBoxLayout()
        self.btn_apply_pdf = QPushButton(
            translate(self.current_lang, "btn_apply_pdf")
        )
        self.btn_apply_pdf.clicked.connect(self.apply_pdf_watermark)
        btn_row.addWidget(self.btn_apply_pdf)
        right_layout.addLayout(btn_row)

        self.pdf_progress = QProgressBar()
        self.pdf_progress.setRange(0, 100)
        self.pdf_progress.setValue(0)
        right_layout.addWidget(self.pdf_progress)

        # Hint sobre underlay
        hint_label = QLabel(translate(self.current_lang, "hint_pdf_underlay"))
        hint_label.setWordWrap(True)
        hint_label.setStyleSheet("color: gray; font-size: 11px;")
        right_layout.addWidget(hint_label)

        splitter.addWidget(right)
        splitter.setStretchFactor(0, 4)
        splitter.setStretchFactor(1, 3)
        # Dar más espacio inicial al preview del PDF
        splitter.setSizes([900, 400])

        self._update_mode_ui()

    # Traducción dinámica desde la ventana principal
    def retranslate_ui(self) -> None:
        self.current_lang = self.parent_window.current_lang
        self.btn_add_pdfs.setText(translate(self.current_lang, "btn_choose_pdfs"))
        self.list_pdfs.set_hint_text(
            translate(self.current_lang, "hint_no_pdfs")
        )
        self.pdf_mode_combo.setItemText(
            0, translate(self.current_lang, "pdf_mode_text")
        )
        self.pdf_mode_combo.setItemText(
            1, translate(self.current_lang, "pdf_mode_logo")
        )
        self.pdf_logo_label.setText(
            self.logo_path.name
            if self.logo_path is not None
            else translate(self.current_lang, "no_file")
        )
        self.pdf_btn_logo.setText(translate(self.current_lang, "btn_choose_logo"))
        # Orden consistente con la inicialización
        self.pdf_position_combo.setItemText(0, "Top-left")
        self.pdf_position_combo.setItemText(1, "Top-center")
        self.pdf_position_combo.setItemText(2, "Top-right")
        self.pdf_position_combo.setItemText(3, "Middle-left")
        self.pdf_position_combo.setItemText(4, "Center")
        self.pdf_position_combo.setItemText(5, "Middle-right")
        self.pdf_position_combo.setItemText(6, "Bottom-left")
        self.pdf_position_combo.setItemText(7, "Bottom-center")
        self.pdf_position_combo.setItemText(8, "Bottom-right")
        self.pdf_mosaic_check.setText(
            translate(self.current_lang, "chk_pdf_mosaic")
        )
        self.pdf_page_spin.setPrefix("")
        self.btn_apply_pdf.setText(translate(self.current_lang, "btn_apply_pdf"))
        self.pdf_text_color_button.setText(self.pdf_text_color)

    # Helpers ---------------------------------------------------------
    def _update_mode_ui(self) -> None:
        is_text = self.pdf_mode_combo.currentData() == "text"
        self.pdf_text_edit.setEnabled(is_text)
        self.pdf_font_spin.setEnabled(is_text)
        self.pdf_font_slider.setEnabled(is_text)
        self.pdf_logo_label.setEnabled(not is_text)
        self.pdf_btn_logo.setEnabled(not is_text)
        self.pdf_scale_spin.setEnabled(not is_text)
        self.pdf_scale_slider.setEnabled(not is_text)
        self._refresh_preview()

    def _choose_pdf_text_color(self) -> None:
        color = QColorDialog.getColor(QColor(self.pdf_text_color), self)
        if color.isValid():
            self.pdf_text_color = color.name()
            self.pdf_text_color_button.setText(self.pdf_text_color)
            self._refresh_preview()

    def _step_pdf_rotation(self, delta: int) -> None:
        """Ajusta la rotación en pasos de 45° dentro de [-270, 270]."""
        new_val = self.pdf_rotation_value + delta
        if new_val > 270:
            new_val = -270
        elif new_val < -270:
            new_val = 270
        self.pdf_rotation_value = new_val
        self.pdf_angle_label.setText(f"{self.pdf_rotation_value}°")
        self._refresh_preview()

    def _on_pdf_grid_position_changed(self, pos: str) -> None:
        for i in range(self.pdf_position_combo.count()):
            if self.pdf_position_combo.itemData(i) == pos:
                self.pdf_position_combo.setCurrentIndex(i)
                break
        self._refresh_preview()

    def _on_pdf_selected(self, row: int) -> None:
        if row < 0 or row >= len(self.input_paths):
            return
        self.current_pdf = self.input_paths[row]
        self._last_output_path = None
        try:
            doc = fitz.open(self.current_pdf)
            self.page_count = len(doc)
            doc.close()
        except Exception:
            self.page_count = 0

        if self.page_count <= 0:
            self.pdf_page_spin.setRange(1, 1)
            self.pdf_page_spin.setValue(1)
            return

        self.pdf_page_spin.setRange(1, self.page_count)
        self.current_page_index = 0
        self.pdf_page_spin.setValue(1)
        self._render_page_preview(use_output=False)

    def _on_pdf_page_changed(self, value: int) -> None:
        if self.page_count <= 0:
            return
        self.current_page_index = max(0, min(self.page_count - 1, value - 1))
        self._render_page_preview(use_output=False)

    def _refresh_preview(self) -> None:
        if self.current_pdf is None or self.page_count <= 0:
            return
        # Siempre usamos el PDF original para el preview en vivo
        self._render_page_preview(use_output=False)

    def _render_page_preview(self, use_output: bool = True) -> None:
        if self.current_pdf is None:
            return

        if use_output and self._last_output_path:
            # Mostrar el PDF de salida guardado tal cual
            base_img = self._fitz_render_page(self._last_output_path, self.current_page_index)
        else:
            # Preview en vivo: aplicar watermark en memoria vía PyMuPDF (overlay/underlay real)
            base_img = self._render_page_with_watermark_via_fitz()
            if base_img is None:
                # Fallback: mostrar la página sin watermark
                base_img = self._fitz_render_page(self.current_pdf, self.current_page_index)

        if base_img is None:
            return

        preview = base_img.copy()
        preview.thumbnail((MAX_PREVIEW_SIDE, MAX_PREVIEW_SIDE), Image.LANCZOS)
        qimg = ImageQt(preview)
        qp = QPixmap.fromImage(qimg)
        self._show_preview_pixmap(qp)

    def _fitz_render_page(self, path, page_index: int) -> Image.Image | None:
        """Renderiza una página de PDF a imagen PIL sin modificaciones."""
        try:
            doc = fitz.open(path)
        except Exception:
            return None
        if doc.page_count <= 0:
            doc.close()
            return None
        idx = max(0, min(doc.page_count - 1, page_index))
        page = doc.load_page(idx)
        pix = page.get_pixmap(dpi=150)
        doc.close()
        mode = "RGBA" if pix.alpha else "RGB"
        return Image.frombytes(mode, (pix.width, pix.height), pix.samples)

    def _render_page_with_watermark_via_fitz(self) -> Image.Image | None:
        """Preview preciso: aplica el watermark en el documento en memoria vía PyMuPDF.

        Modifica la página directamente con insert_text/insert_image usando el mismo
        flag overlay/underlay que el guardado final, y renderiza sin guardar a disco.
        Esto garantiza que overlay y underlay se vean exactamente igual al resultado real.
        """
        if self.current_pdf is None:
            return None

        params = self._get_common_params()
        is_overlay = self._current_mode() == "overlay"
        angle = float(self.pdf_rotation_value)
        margin = float(self.pdf_margin_spin.value())
        all_positions = [
            "top-left", "top-center", "top-right",
            "middle-left", "center", "middle-right",
            "bottom-left", "bottom-center", "bottom-right",
        ]
        positions = all_positions if params["mosaic"] else [params["position"]]

        try:
            doc = _open_pdf_safe(self.current_pdf)
        except Exception:
            return None

        try:
            if doc.page_count <= 0:
                return None

            page_index = max(0, min(doc.page_count - 1, self.current_page_index))
            page = doc.load_page(page_index)
            rect = page.rect
            page_w = float(rect.width)
            page_h = float(rect.height)

            if self.pdf_mode_combo.currentData() == "text":
                text = self.pdf_text_edit.text().strip()
                if not text:
                    pix = page.get_pixmap(dpi=150)
                    mode = "RGBA" if pix.alpha else "RGB"
                    return Image.frombytes(mode, (pix.width, pix.height), pix.samples)

                opacity = max(0.0, min(1.0, params["opacity"]))
                font_size = float(self.pdf_font_spin.value())

                color_hex = self.pdf_text_color.lstrip("#")
                try:
                    rf = int(color_hex[0:2], 16) / 255.0
                    gf = int(color_hex[2:4], 16) / 255.0
                    bf = int(color_hex[4:6], 16) / 255.0
                except Exception:
                    rf, gf, bf = 1.0, 1.0, 1.0

                try:
                    if hasattr(fitz, "get_text_length"):
                        text_w = float(fitz.get_text_length(text, fontsize=font_size))
                    else:
                        text_w = float(len(text) * font_size * 0.6)
                except Exception:
                    text_w = float(len(text) * font_size * 0.6)
                text_h = float(font_size * 1.2)

                for pos in positions:
                    x, y = calculate_pdf_position(
                        page_w, page_h, text_w, text_h, pos, margin
                    )
                    page.insert_text(
                        (x, y), text,
                        fontsize=font_size,
                        color=(rf, gf, bf),
                        overlay=is_overlay,
                        fill_opacity=opacity,
                        rotate=angle,
                    )

            elif self.pdf_mode_combo.currentData() == "logo":
                if self.logo_path is None:
                    pix = page.get_pixmap(dpi=150)
                    mode = "RGBA" if pix.alpha else "RGB"
                    return Image.frombytes(mode, (pix.width, pix.height), pix.samples)

                opacity_int = int(round(params["opacity"] * 255))
                page_w_int = int(page_w)
                page_h_int = int(page_h)

                base_logo = Image.open(self.logo_path).convert("RGBA")
                prepared = prepare_logo_for_image(
                    logo=base_logo,
                    image_size=(page_w_int, page_h_int),
                    scale=float(self.pdf_scale_spin.value()),
                    scale_basis="width",
                    opacity=opacity_int,
                    sharpen=False,
                )
                if angle:
                    prepared = prepared.rotate(-angle, expand=True)

                buf = io.BytesIO()
                prepared.save(buf, format="PNG")
                logo_bytes = buf.getvalue()

                ow = float(prepared.width)
                oh = float(prepared.height)

                for pos in positions:
                    x, y = calculate_pdf_position(
                        float(page_w_int), float(page_h_int), ow, oh, pos, margin
                    )
                    img_rect = fitz.Rect(x, y, x + ow, y + oh)
                    page.insert_image(img_rect, stream=logo_bytes, overlay=is_overlay)

            # Renderizar la página modificada en memoria (sin guardar el doc)
            pix = page.get_pixmap(dpi=150)
            pil_mode = "RGBA" if pix.alpha else "RGB"
            return Image.frombytes(pil_mode, (pix.width, pix.height), pix.samples)

        except Exception:
            return None
        finally:
            doc.close()  # cierra sin guardar → el PDF original no se toca

    def _show_preview_pixmap(self, pix: QPixmap) -> None:
        if pix.isNull():
            return
        label_size = self.preview_label.size()
        if label_size.width() > 0 and label_size.height() > 0:
            pix = pix.scaled(
                label_size, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
        self.preview_label.setPixmap(pix)

    def _on_opacity_slider_change(self, value: int) -> None:
        self.pdf_opacity_label.setText(f"{value}%")
        self._refresh_preview()

    def add_pdfs(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            translate(self.current_lang, "dlg_choose_pdfs_title"),
            str(self.last_dir),
            translate(self.current_lang, "dlg_choose_pdfs_filter"),
        )
        if not files:
            return
        self._add_pdf_files(files)

    def _on_pdfs_dropped(self, files: list[str]) -> None:
        if not files:
            return
        self._add_pdf_files(files)

    def _add_pdf_files(self, files: list[str]) -> None:
        valid_exts = {".pdf"}
        first_parent: Path | None = None
        for f in files:
            p = Path(f)
            if not p.is_file() or p.suffix.lower() not in valid_exts:
                continue
            # Validar de entrada si el PDF está protegido por contraseña.
            try:
                doc = _open_pdf_safe(p)
                doc.close()
            except ProtectedPDFError:
                QMessageBox.warning(
                    self,
                    translate(self.current_lang, "warn_pdf_encrypted_title"),
                    translate(self.current_lang, "warn_pdf_encrypted_body"),
                )
                continue
            except Exception as exc:  # noqa: BLE001
                QMessageBox.critical(
                    self,
                    translate(self.current_lang, "error_pdf_title"),
                    translate(self.current_lang, "error_pdf_body").format(error=exc),
                )
                continue
            if p not in self.input_paths:
                self.input_paths.append(p)
                self.list_pdfs.addItem(QListWidgetItem(p.name))
            if first_parent is None:
                first_parent = p.parent
        if first_parent is not None:
            self.last_dir = first_parent
        self.list_pdfs._update_hint_visibility()
        if self.input_paths and self.list_pdfs.currentRow() < 0:
            self.list_pdfs.setCurrentRow(0)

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
        self.pdf_logo_label.setText(self.logo_path.name)
        self.last_dir = self.logo_path.parent

    def _get_common_params(self) -> dict:
        opacity_pct = self.pdf_opacity_slider.value()
        opacity = max(0.0, min(1.0, opacity_pct / 100.0))
        return {
            "position": self.pdf_position_combo.currentData()
            or self.pdf_position_combo.currentText(),
            "opacity": opacity,
            "margin": float(self.pdf_margin_spin.value()),
            "mosaic": self.pdf_mosaic_check.isChecked(),
        }

    def _current_mode(self) -> str:
        return "overlay" if self.pdf_radio_overlay.isChecked() else "underlay"

    def apply_pdf_watermark(self) -> None:
        if not self.input_paths:
            QMessageBox.warning(
                self,
                translate(self.current_lang, "warn_missing_pdfs_title"),
                translate(self.current_lang, "warn_missing_pdfs_body"),
            )
            return

        current_row = self.list_pdfs.currentRow()
        if current_row < 0 or current_row >= len(self.input_paths):
            QMessageBox.warning(
                self,
                translate(self.current_lang, "warn_missing_pdf_title"),
                translate(self.current_lang, "warn_missing_pdf_body"),
            )
            return

        src = self.input_paths[current_row]
        out_file, _ = QFileDialog.getSaveFileName(
            self,
            translate(self.current_lang, "dlg_save_pdf_title"),
            str(self.last_dir / f"{src.stem}_wm"),
            translate(self.current_lang, "dlg_save_pdf_filter"),
        )
        if not out_file:
            return

        out_path = Path(out_file).with_suffix(".pdf")
        self.last_dir = out_path.parent

        params = self._get_common_params()
        mode = self._current_mode()
        angle = float(self.pdf_rotation_value)

        try:
            if self.pdf_mode_combo.currentData() == "text":
                text = self.pdf_text_edit.text().strip()
                if not text:
                    QMessageBox.warning(
                        self,
                        translate(self.current_lang, "warn_missing_text_title"),
                        translate(self.current_lang, "warn_missing_text_body"),
                    )
                    return
                add_text_watermark_pdf(
                    input_path=src,
                    output_path=out_path,
                    text=text,
                    position=params["position"],
                    opacity=params["opacity"],
                    margin=params["margin"],
                    font_size=float(self.pdf_font_spin.value()),
                    color=self.pdf_text_color,
                    mode=mode,
                    rotation=angle,
                    mosaic=params["mosaic"],
                )
            else:
                if self.logo_path is None:
                    QMessageBox.warning(
                        self,
                        translate(self.current_lang, "warn_missing_logo_title"),
                        translate(self.current_lang, "warn_missing_logo_body"),
                    )
                    return
                add_logo_watermark_pdf(
                    input_path=src,
                    output_path=out_path,
                    logo_path=self.logo_path,
                    position=params["position"],
                    opacity=params["opacity"],
                    margin=params["margin"],
                    scale=float(self.pdf_scale_spin.value()),
                    scale_basis="width",
                    mode=mode,
                    rotation=angle,
                    mosaic=params["mosaic"],
                )

            QMessageBox.information(
                self,
                translate(self.current_lang, "info_pdf_saved_title"),
                translate(self.current_lang, "info_pdf_saved_body").format(
                    path=out_path
                ),
            )
            # Actualizar preview usando el PDF de salida
            self._last_output_path = out_path
            self._render_page_preview(use_output=True)
        except ProtectedPDFError:
            # PDF realmente protegido con contraseña
            QMessageBox.warning(
                self,
                translate(self.current_lang, "warn_pdf_encrypted_title"),
                translate(self.current_lang, "warn_pdf_encrypted_body"),
            )
        except ValueError as exc:
            # Otros ValueError (logo faltante, input/output iguales, etc.)
            QMessageBox.critical(
                self,
                translate(self.current_lang, "error_pdf_title"),
                translate(self.current_lang, "error_pdf_body").format(error=exc),
            )
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(
                self,
                translate(self.current_lang, "error_pdf_title"),
                translate(self.current_lang, "error_pdf_body").format(error=exc),
            )

class WatermarkWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.current_lang: str = "en"
        self.setWindowTitle(translate(self.current_lang, "app_title"))
        self.resize(1100, 700)

        self.input_paths: list[Path] = []
        self.logo_path: Path | None = None
        self.current_image: Image.Image | None = None
        # Imagen que corresponde lógicamente a lo que se muestra (full-res)
        self.current_result_full: Image.Image | None = None
        # Versión downscaleada para mostrar en el preview
        self.current_result_preview: Image.Image | None = None
        self.last_dir: Path = Path.home()

        # Color de texto por defecto (para marcas de agua de texto)
        self.text_color: str = "#FFFFFF"

        self._build_ui()

    # UI -----------------------------------------------------------------
    def _build_ui(self) -> None:
        splitter = CenterSplitter(Qt.Horizontal)
        splitter.setHandleWidth(6)

        # Preview panel
        left = QWidget()
        left_layout = QVBoxLayout(left)
        self.preview_label = QLabel()
        self.preview_label.setAlignment(Qt.AlignCenter)
        self.preview_label.setStyleSheet("background-color: #333333;")
        # Permitir que el preview no fije un tamaño mínimo gigante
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

        # Tipo
        self.mode_combo = QComboBox()
        self.mode_combo.addItem(translate(self.current_lang, "mode_text"), "text")
        self.mode_combo.addItem(translate(self.current_lang, "mode_logo"), "logo")
        self.mode_combo.currentIndexChanged.connect(self._update_mode_ui)
        form.addRow(translate(self.current_lang, "form_type"), self.mode_combo)

        # Texto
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

        # Posición
        self.position_combo = QComboBox()
        # Orden: fila por fila (top, middle, bottom)
        self.position_combo.addItem("Top-left", "top-left")
        self.position_combo.addItem("Top-center", "top-center")
        self.position_combo.addItem("Top-right", "top-right")
        self.position_combo.addItem("Middle-left", "middle-left")
        self.position_combo.addItem("Center", "center")
        self.position_combo.addItem("Middle-right", "middle-right")
        self.position_combo.addItem("Bottom-left", "bottom-left")
        self.position_combo.addItem("Bottom-center", "bottom-center")
        self.position_combo.addItem("Bottom-right", "bottom-right")
        self.position_grid = PositionGrid(initial="bottom-right")
        self.position_grid.positionChanged.connect(self._on_grid_position_changed)
        pos_row = QHBoxLayout()
        pos_row.addWidget(self.position_grid)
        pos_row.addWidget(self.position_combo)
        self.position_combo.hide()
        form.addRow(translate(self.current_lang, "form_position"), pos_row)

        # Rotación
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

        # Opacidad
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

        # Margen
        self.margin_spin = QSpinBox()
        self.margin_spin.setRange(0, 200)
        self.margin_spin.setValue(20)
        form.addRow(translate(self.current_lang, "form_margin"), self.margin_spin)

        # Tamaño texto
        self.font_spin = QSpinBox()
        self.font_spin.setRange(8, 128)
        self.font_spin.setValue(32)
        form.addRow(translate(self.current_lang, "form_font_size"), self.font_spin)

        # Color de texto
        self.text_color_button = QPushButton(self.text_color)
        self.text_color_button.clicked.connect(self._choose_text_color)
        form.addRow(translate(self.current_lang, "form_text_color"), self.text_color_button)

        # Escala logo
        self.scale_spin = QDoubleSpinBox()
        self.scale_spin.setRange(0.05, 1.5)
        self.scale_spin.setSingleStep(0.05)
        self.scale_spin.setValue(0.25)
        form.addRow(translate(self.current_lang, "form_logo_scale"), self.scale_spin)

        # Auto tamaño lado largo
        self.auto_logo_check = QCheckBox(
            translate(self.current_lang, "chk_auto_logo")
        )
        self.auto_logo_check.setChecked(True)
        form.addRow("", self.auto_logo_check)

        # Opciones extra
        self.strong_shadow_check = QCheckBox(
            translate(self.current_lang, "chk_strong_shadow")
        )
        form.addRow("", self.strong_shadow_check)

        self.logo_sharpen_check = QCheckBox(
            translate(self.current_lang, "chk_logo_sharpen")
        )
        form.addRow("", self.logo_sharpen_check)

        # Formato salida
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
        # Dar más espacio inicial al preview, se puede ajustar con el splitter
        splitter.setStretchFactor(0, 4)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([800, 400])

        # Tabs: imágenes (existente) + PDF (nuevo)
        self.tab_widget = QTabWidget()
        self.tab_widget.addTab(splitter, "Images")
        self.pdf_tab = PDFWatermarkTab(self)
        self.tab_widget.addTab(self.pdf_tab, "PDF")
        self.setCentralWidget(self.tab_widget)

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
        self.position_combo.setItemText(0, "Top-left")
        self.position_combo.setItemText(1, "Top-center")
        self.position_combo.setItemText(2, "Top-right")
        self.position_combo.setItemText(3, "Middle-left")
        self.position_combo.setItemText(4, "Center")
        self.position_combo.setItemText(5, "Middle-right")
        self.position_combo.setItemText(6, "Bottom-left")
        self.position_combo.setItemText(7, "Bottom-center")
        self.position_combo.setItemText(8, "Bottom-right")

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

        # Texto: color button label se mantiene con el valor actual
        self.text_color_button.setText(self.text_color)

        self.btn_preview.setText(translate(self.current_lang, "btn_preview"))
        self.btn_save.setText(translate(self.current_lang, "btn_save_image"))
        self.btn_zip.setText(translate(self.current_lang, "btn_batch_zip"))

        # Tabs
        if hasattr(self, "tab_widget"):
            images_index = self.tab_widget.indexOf(self.tab_widget.widget(0))
            pdf_index = self.tab_widget.indexOf(self.tab_widget.widget(1))
            if images_index != -1:
                self.tab_widget.setTabText(
                    images_index, translate(self.current_lang, "tab_images")
                )
            if pdf_index != -1:
                self.tab_widget.setTabText(
                    pdf_index, translate(self.current_lang, "tab_pdf")
                )

        # Propagar traducción a la pestaña PDF
        if hasattr(self, "pdf_tab"):
            self.pdf_tab.retranslate_ui()

    # Helpers -------------------------------------------------------------
    def add_images(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Elegir imágenes",
            str(self.last_dir),
            "Imágenes (*.jpg *.jpeg *.png *.webp *.bmp);;Todos los archivos (*)",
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
            QMessageBox.critical(self, "Error", f"No se pudo abrir la imagen:\n{exc}")
            return
        self.current_image = img
        self.show_image(img)

    def _update_result_images(self, img: Image.Image) -> None:
        """Actualiza la imagen full-res y su versión para preview."""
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
        # Ajustar al tamaño del label manteniendo proporciones
        label_size = self.preview_label.size()
        if label_size.width() > 0 and label_size.height() > 0:
            pix = pix.scaled(
                label_size, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
        self.preview_label.setPixmap(pix)

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        # Reusar siempre la versión preview ya calculada
        if self.current_result_preview is not None:
            self.show_image()

    def select_logo(self) -> None:
        file, _ = QFileDialog.getOpenFileName(
            self,
            "Elegir logo",
            str(self.last_dir),
            "Imágenes (*.png *.jpg *.jpeg *.webp *.bmp);;Todos los archivos (*)",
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

    def _on_grid_position_changed(self, pos: str) -> None:
        # Sincronizar combo oculto para reutilizar la lógica existente
        for i in range(self.position_combo.count()):
            if self.position_combo.itemData(i) == pos:
                self.position_combo.setCurrentIndex(i)
                break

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
            # Actualizar solo la vista base rotada, sin watermark
            img = self.current_image.rotate(-self.rotation_value, expand=True)
            self.show_image(img)

    def _choose_text_color(self) -> None:
        color = QColorDialog.getColor(QColor(self.text_color), self)
        if color.isValid():
            self.text_color = color.name()
            self.text_color_button.setText(self.text_color)

    def _apply_watermark_to_image(self, base_img: Image.Image) -> Image.Image | None:
        params = self._get_common_params()

        # Rotación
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
                color=self.text_color,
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
    app = QApplication(sys.argv)
    win = WatermarkWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
