"""Main application window for the Anime Background Remover."""
from __future__ import annotations

from pathlib import Path
from typing import List, Optional

import numpy as np
from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from app.config import (
    APP_NAME,
    AVAILABLE_MODELS,
    DEFAULT_MODEL_LABEL,
    DEFAULT_WAND_TOLERANCE,
    MAX_WAND_TOLERANCE,
    SUPPORTED_EXTENSIONS,
    UNDO_STACK_LIMIT,
)
from app.logger import get_logger
from app.processing import BackgroundRemover, RemovalOptions, start_removal_thread
from app.selection import apply_keep_only_selected, apply_remove_selected, flood_select
from app.widgets import ImageViewer

logger = get_logger()


class MainWindow(QMainWindow):
    """Application main window: menu bar, control panel, and dual image viewers."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1200, 800)

        self._remover = BackgroundRemover()
        self._original_image: Optional[Image.Image] = None
        self._result_image: Optional[Image.Image] = None
        self._current_file_path: Optional[Path] = None
        self._bg_color: Optional[QColor] = None

        # Magic wand state: current selection mask (H, W bool, matches _result_image)
        # and a bounded undo stack of previous full-res result images.
        self._selection_mask: Optional[np.ndarray] = None
        self._undo_stack: List[Image.Image] = []

        # Keep references alive while the background thread runs.
        self._thread = None
        self._worker = None

        self._build_menu()
        self._build_central_widget()
        self.statusBar().showMessage("Ready")

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------
    def _build_menu(self) -> None:
        menu_bar = self.menuBar()

        file_menu = menu_bar.addMenu("&File")

        open_action = QAction("&Open Image...", self)
        open_action.setShortcut("Ctrl+O")
        open_action.triggered.connect(self._on_open_image)
        file_menu.addAction(open_action)

        save_action = QAction("&Save Result As...", self)
        save_action.setShortcut("Ctrl+S")
        save_action.triggered.connect(self._on_save_result)
        file_menu.addAction(save_action)

        file_menu.addSeparator()

        exit_action = QAction("E&xit", self)
        exit_action.setShortcut("Alt+F4")
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        help_menu = menu_bar.addMenu("&Help")
        about_action = QAction("&About", self)
        about_action.triggered.connect(self._on_about)
        help_menu.addAction(about_action)

    def _build_central_widget(self) -> None:
        splitter = QSplitter(Qt.Horizontal)

        control_panel = self._build_control_panel()

        image_panel = self._build_image_panel()

        splitter.addWidget(control_panel)
        splitter.addWidget(image_panel)
        splitter.setStretchFactor(0, 25)
        splitter.setStretchFactor(1, 75)
        splitter.setSizes([300, 900])

        self.setCentralWidget(splitter)

    def _build_control_panel(self) -> QWidget:
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setAlignment(Qt.AlignTop)

        # File selection
        self._open_button = QPushButton("Open Image...")
        self._open_button.clicked.connect(self._on_open_image)
        layout.addWidget(self._open_button)

        self._file_label = QLabel("No file selected")
        self._file_label.setWordWrap(True)
        self._file_label.setStyleSheet("color: gray;")
        layout.addWidget(self._file_label)

        # Model selection
        model_group = QGroupBox("Model")
        model_layout = QVBoxLayout(model_group)
        self._model_combo = QComboBox()
        self._model_combo.addItems(list(AVAILABLE_MODELS.keys()))
        self._model_combo.setCurrentText(DEFAULT_MODEL_LABEL)
        model_layout.addWidget(self._model_combo)
        layout.addWidget(model_group)

        # Alpha matting options
        alpha_group = QGroupBox("Alpha Matting")
        alpha_group.setCheckable(True)
        alpha_group.setChecked(False)
        self._alpha_matting_group = alpha_group
        alpha_form = QFormLayout(alpha_group)

        self._fg_threshold_spin = QSpinBox()
        self._fg_threshold_spin.setRange(0, 255)
        self._fg_threshold_spin.setValue(240)
        alpha_form.addRow("Foreground threshold:", self._fg_threshold_spin)

        self._bg_threshold_spin = QSpinBox()
        self._bg_threshold_spin.setRange(0, 255)
        self._bg_threshold_spin.setValue(10)
        alpha_form.addRow("Background threshold:", self._bg_threshold_spin)

        self._erode_size_spin = QSpinBox()
        self._erode_size_spin.setRange(0, 100)
        self._erode_size_spin.setValue(10)
        alpha_form.addRow("Erode size:", self._erode_size_spin)

        layout.addWidget(alpha_group)

        # Mask / post-process / background color options
        options_group = QGroupBox("Output Options")
        options_layout = QVBoxLayout(options_group)

        self._only_mask_check = QCheckBox("Output mask only (no color)")
        options_layout.addWidget(self._only_mask_check)

        self._post_process_check = QCheckBox("Post-process mask (smooth edges)")
        options_layout.addWidget(self._post_process_check)

        bg_color_row = QHBoxLayout()
        self._bg_color_check = QCheckBox("Fill background color:")
        self._bg_color_button = QPushButton("Choose...")
        self._bg_color_button.clicked.connect(self._on_choose_bg_color)
        self._bg_color_swatch = QLabel()
        self._bg_color_swatch.setFixedSize(20, 20)
        self._bg_color_swatch.setStyleSheet("background-color: transparent; border: 1px solid gray;")
        bg_color_row.addWidget(self._bg_color_check)
        bg_color_row.addWidget(self._bg_color_button)
        bg_color_row.addWidget(self._bg_color_swatch)
        options_layout.addLayout(bg_color_row)

        layout.addWidget(options_group)

        # Magic wand selection tools
        wand_group = QGroupBox("Magic Wand")
        wand_layout = QVBoxLayout(wand_group)

        self._wand_enable_check = QCheckBox("Enable Magic Wand (click result image to select)")
        self._wand_enable_check.toggled.connect(self._on_wand_toggled)
        wand_layout.addWidget(self._wand_enable_check)

        wand_form = QFormLayout()
        self._wand_tolerance_spin = QSpinBox()
        self._wand_tolerance_spin.setRange(0, MAX_WAND_TOLERANCE)
        self._wand_tolerance_spin.setValue(DEFAULT_WAND_TOLERANCE)
        wand_form.addRow("Tolerance:", self._wand_tolerance_spin)
        wand_layout.addLayout(wand_form)

        wand_hint = QLabel("Click: new selection    Shift+Click: add to selection")
        wand_hint.setWordWrap(True)
        wand_hint.setStyleSheet("color: gray; font-size: 11px;")
        wand_layout.addWidget(wand_hint)

        self._remove_selected_button = QPushButton("Remove Selected")
        self._remove_selected_button.setEnabled(False)
        self._remove_selected_button.clicked.connect(self._on_remove_selected)
        wand_layout.addWidget(self._remove_selected_button)

        self._keep_selected_button = QPushButton("Keep Only Selected")
        self._keep_selected_button.setEnabled(False)
        self._keep_selected_button.clicked.connect(self._on_keep_only_selected)
        wand_layout.addWidget(self._keep_selected_button)

        wand_buttons_row = QHBoxLayout()
        self._clear_selection_button = QPushButton("Clear Selection")
        self._clear_selection_button.setEnabled(False)
        self._clear_selection_button.clicked.connect(self._on_clear_selection)
        wand_buttons_row.addWidget(self._clear_selection_button)

        self._undo_button = QPushButton("Undo Last Edit")
        self._undo_button.setEnabled(False)
        self._undo_button.clicked.connect(self._on_undo_last_edit)
        wand_buttons_row.addWidget(self._undo_button)
        wand_layout.addLayout(wand_buttons_row)

        layout.addWidget(wand_group)

        # Action buttons
        self._remove_bg_button = QPushButton("Remove Background")
        self._remove_bg_button.setEnabled(False)
        self._remove_bg_button.clicked.connect(self._on_remove_background)
        layout.addWidget(self._remove_bg_button)

        self._save_button = QPushButton("Save Result...")
        self._save_button.setEnabled(False)
        self._save_button.clicked.connect(self._on_save_result)
        layout.addWidget(self._save_button)

        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 0)  # indeterminate
        self._progress_bar.setVisible(False)
        layout.addWidget(self._progress_bar)

        layout.addStretch()

        # Wrap in a scroll area so the panel remains usable on smaller screens.
        scroll_area = QScrollArea()
        scroll_area.setWidget(content)
        scroll_area.setWidgetResizable(True)
        scroll_area.setMinimumWidth(300)
        scroll_area.setMaximumWidth(420)
        return scroll_area

    def _build_image_panel(self) -> QWidget:
        panel = QWidget()
        layout = QHBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)

        self._original_viewer = ImageViewer("Original")
        self._result_viewer = ImageViewer("Background Removed", selectable=True)
        self._result_viewer.pixel_clicked.connect(self._on_wand_click)

        layout.addWidget(self._original_viewer)
        layout.addWidget(self._result_viewer)
        return panel

    # ------------------------------------------------------------------
    # Event handlers
    # ------------------------------------------------------------------
    def _on_open_image(self) -> None:
        extensions_filter = " ".join(f"*{ext}" for ext in SUPPORTED_EXTENSIONS)
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select an image",
            str(Path.home()),
            f"Images ({extensions_filter})",
        )
        if not file_path:
            return

        path = Path(file_path)
        try:
            image = Image.open(path)
            image.load()
        except Exception as exc:  # noqa: BLE001 - any failure to open must be surfaced
            logger.exception("Failed to open image: %s", path)
            QMessageBox.critical(self, "Error", f"Could not open image:\n{exc}")
            return

        self._current_file_path = path
        self._original_image = image
        self._result_image = None

        self._file_label.setText(str(path))
        self._original_viewer.set_image(image)
        self._result_viewer.clear()
        self._reset_selection_and_undo()

        self._remove_bg_button.setEnabled(True)
        self._save_button.setEnabled(False)
        self.statusBar().showMessage(f"Loaded: {path.name}")

    def _on_choose_bg_color(self) -> None:
        initial = self._bg_color or QColor(255, 255, 255)
        color = QColorDialog.getColor(
            initial, self, "Choose background color", QColorDialog.ShowAlphaChannel
        )
        if color.isValid():
            self._bg_color = color
            self._bg_color_swatch.setStyleSheet(
                f"background-color: rgba({color.red()}, {color.green()}, {color.blue()}, {color.alpha()});"
                " border: 1px solid gray;"
            )
            self._bg_color_check.setChecked(True)

    def _on_remove_background(self) -> None:
        if self._original_image is None:
            return

        model_label = self._model_combo.currentText()
        model_name = AVAILABLE_MODELS[model_label]

        background_color = None
        if self._bg_color_check.isChecked() and self._bg_color is not None:
            background_color = (
                self._bg_color.red(),
                self._bg_color.green(),
                self._bg_color.blue(),
                self._bg_color.alpha(),
            )

        options = RemovalOptions(
            model_name=model_name,
            alpha_matting=self._alpha_matting_group.isChecked(),
            alpha_matting_foreground_threshold=self._fg_threshold_spin.value(),
            alpha_matting_background_threshold=self._bg_threshold_spin.value(),
            alpha_matting_erode_size=self._erode_size_spin.value(),
            only_mask=self._only_mask_check.isChecked(),
            post_process_mask=self._post_process_check.isChecked(),
            background_color=background_color,
        )

        self._set_busy(True, "Removing background...")

        self._thread, self._worker = start_removal_thread(self._remover, self._original_image, options)
        self._worker.finished.connect(self._on_removal_finished)
        self._worker.error.connect(self._on_removal_error)
        self._thread.start()

    def _on_removal_finished(self, result_image: Image.Image) -> None:
        self._result_image = result_image.convert("RGBA")
        self._result_viewer.set_image(self._result_image)
        self._reset_selection_and_undo()
        self._save_button.setEnabled(True)
        self._set_busy(False, "Background removed successfully.")

    def _on_removal_error(self, message: str) -> None:
        QMessageBox.critical(self, "Background Removal Failed", message)
        self._set_busy(False, "Background removal failed.")

    def _on_wand_toggled(self, enabled: bool) -> None:
        self._result_viewer.set_wand_cursor(enabled)

    def _on_wand_click(self, image_x: int, image_y: int, shift_held: bool) -> None:
        if not self._wand_enable_check.isChecked() or self._result_image is None:
            return

        rgba_array = np.array(self._result_image)
        tolerance = self._wand_tolerance_spin.value()
        new_region = flood_select(rgba_array, image_x, image_y, tolerance)

        if shift_held and self._selection_mask is not None:
            self._selection_mask = self._selection_mask | new_region
        else:
            self._selection_mask = new_region

        self._result_viewer.set_selection_overlay(self._selection_mask)
        self._update_wand_button_states()

        selected_pixels = int(self._selection_mask.sum())
        self.statusBar().showMessage(f"Selection: {selected_pixels:,} pixel(s)")

    def _on_remove_selected(self) -> None:
        self._apply_selection_edit(apply_remove_selected, "Removed selected area.")

    def _on_keep_only_selected(self) -> None:
        self._apply_selection_edit(apply_keep_only_selected, "Kept only the selected area.")

    def _apply_selection_edit(self, operation, status_message: str) -> None:
        if self._result_image is None or self._selection_mask is None or not self._selection_mask.any():
            QMessageBox.information(self, "No Selection", "Use the Magic Wand to select an area first.")
            return

        self._push_undo_snapshot()

        rgba_array = np.array(self._result_image)
        edited_array = operation(rgba_array, self._selection_mask)
        self._result_image = Image.fromarray(edited_array, mode="RGBA")

        self._selection_mask = None
        self._result_viewer.set_image(self._result_image)
        self._update_wand_button_states()
        self.statusBar().showMessage(status_message)

    def _on_clear_selection(self) -> None:
        self._selection_mask = None
        self._result_viewer.set_selection_overlay(None)
        self._update_wand_button_states()
        self.statusBar().showMessage("Selection cleared.")

    def _on_undo_last_edit(self) -> None:
        if not self._undo_stack:
            return
        self._result_image = self._undo_stack.pop()
        self._selection_mask = None
        self._result_viewer.set_image(self._result_image)
        self._update_wand_button_states()
        self.statusBar().showMessage("Reverted last edit.")

    def _on_save_result(self) -> None:
        if self._result_image is None:
            QMessageBox.warning(self, "Nothing to Save", "Remove the background from an image first.")
            return

        default_name = "output.png"
        if self._current_file_path is not None:
            default_name = f"{self._current_file_path.stem}_nobg.png"

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save result as",
            str(Path.home() / default_name),
            "PNG Image (*.png)",
        )
        if not file_path:
            return

        try:
            self._result_image.save(file_path, format="PNG")
        except Exception as exc:  # noqa: BLE001 - any failure to save must be surfaced
            logger.exception("Failed to save result image")
            QMessageBox.critical(self, "Error", f"Could not save image:\n{exc}")
            return

        self.statusBar().showMessage(f"Saved: {file_path}")

    def _on_about(self) -> None:
        QMessageBox.information(
            self,
            f"About {APP_NAME}",
            f"{APP_NAME}\n\nA background remover UI powered by rembg, optimized for anime artwork.",
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _set_busy(self, busy: bool, status_message: str) -> None:
        self._progress_bar.setVisible(busy)
        self._remove_bg_button.setEnabled(not busy and self._original_image is not None)
        self._open_button.setEnabled(not busy)
        self.statusBar().showMessage(status_message)

    def _push_undo_snapshot(self) -> None:
        """Save the current result image so it can be restored via 'Undo Last Edit'."""
        if self._result_image is None:
            return
        self._undo_stack.append(self._result_image.copy())
        if len(self._undo_stack) > UNDO_STACK_LIMIT:
            self._undo_stack.pop(0)
        self._undo_button.setEnabled(True)

    def _reset_selection_and_undo(self) -> None:
        """Clear any active wand selection and undo history (used on new file/new removal)."""
        self._selection_mask = None
        self._undo_stack.clear()
        self._update_wand_button_states()

    def _update_wand_button_states(self) -> None:
        has_selection = self._selection_mask is not None and bool(self._selection_mask.any())
        self._remove_selected_button.setEnabled(has_selection)
        self._keep_selected_button.setEnabled(has_selection)
        self._clear_selection_button.setEnabled(has_selection)
        self._undo_button.setEnabled(bool(self._undo_stack))

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt override signature
        if self._thread is not None and self._thread.isRunning():
            self._thread.quit()
            self._thread.wait(2000)
        event.accept()
