"""Reusable widgets for the background remover UI."""
from __future__ import annotations

from typing import Optional

import numpy as np
from PIL import Image
from PIL.ImageQt import ImageQt
from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QPainter, QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.config import MAX_ZOOM, MIN_ZOOM, ZOOM_STEP_FACTOR


def _checkerboard_pixmap(width: int, height: int, tile: int = 12) -> QPixmap:
    """Build a checkerboard pattern pixmap used to visualize transparent areas."""
    pixmap = QPixmap(max(width, 1), max(height, 1))
    painter = QPainter(pixmap)
    light = QColor(230, 230, 230)
    dark = QColor(200, 200, 200)
    for y in range(0, height, tile):
        for x in range(0, width, tile):
            color = light if ((x // tile) + (y // tile)) % 2 == 0 else dark
            painter.fillRect(x, y, tile, tile, color)
    painter.end()
    return pixmap


class _ImageCanvas(QLabel):
    """QLabel that reports click position/modifier state and drag-to-pan deltas.

    A press only becomes a "click" (for wand selection) if the mouse never
    moves past a small threshold before release; past that threshold it's
    treated as a pan drag instead, so the two gestures share the same button
    without conflicting.
    """

    clicked = Signal(QPoint, bool)  # local position, shift_held
    dragged = Signal(QPoint)  # movement delta since the previous drag event

    _DRAG_THRESHOLD_PX = 4

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._press_pos: Optional[QPoint] = None
        self._last_drag_pos: Optional[QPoint] = None
        self._is_dragging = False
        self._idle_cursor = QCursor(Qt.OpenHandCursor)
        self.setCursor(self._idle_cursor)

    def set_idle_cursor(self, cursor: QCursor) -> None:
        """Cursor shown whenever the canvas isn't actively being dragged."""
        self._idle_cursor = cursor
        if not self._is_dragging:
            self.setCursor(cursor)

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override signature
        if event.button() == Qt.LeftButton:
            self._press_pos = event.pos()
            self._last_drag_pos = event.pos()
            self._is_dragging = False
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt override signature
        if event.buttons() & Qt.LeftButton and self._press_pos is not None:
            if not self._is_dragging:
                moved = (event.pos() - self._press_pos).manhattanLength()
                if moved > self._DRAG_THRESHOLD_PX:
                    self._is_dragging = True
                    self.setCursor(QCursor(Qt.ClosedHandCursor))
            if self._is_dragging:
                self.dragged.emit(event.pos() - self._last_drag_pos)
                self._last_drag_pos = event.pos()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt override signature
        if event.button() == Qt.LeftButton:
            if not self._is_dragging and self._press_pos is not None:
                shift_held = bool(event.modifiers() & Qt.ShiftModifier)
                self.clicked.emit(event.pos(), shift_held)
            self.setCursor(self._idle_cursor)
            self._press_pos = None
            self._last_drag_pos = None
            self._is_dragging = False
        super().mouseReleaseEvent(event)


class _ZoomableScrollArea(QScrollArea):
    """QScrollArea that turns the mouse wheel into a zoom request.

    Plain wheel scroll zooms in/out (no modifier needed); panning is done by
    left-click-dragging the image itself (see `_ImageCanvas`). Optionally
    also accepts a dropped image file, emitting `file_dropped` with its path.
    """

    zoom_requested = Signal(int)  # positive = zoom in, negative = zoom out
    file_dropped = Signal(str)  # local filesystem path of a dropped file

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt override signature
        if event.angleDelta().y() != 0:
            self.zoom_requested.emit(1 if event.angleDelta().y() > 0 else -1)
            event.accept()
        else:
            super().wheelEvent(event)

    def dragEnterEvent(self, event) -> None:  # noqa: N802 - Qt override signature
        if self.acceptDrops() and event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event) -> None:  # noqa: N802 - Qt override signature
        if self.acceptDrops() and event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event) -> None:  # noqa: N802 - Qt override signature
        urls = event.mimeData().urls() if self.acceptDrops() else []
        local_paths = [url.toLocalFile() for url in urls if url.isLocalFile()]
        if local_paths:
            self.file_dropped.emit(local_paths[0])
            event.acceptProposedAction()
        else:
            super().dropEvent(event)


class ImageViewer(QWidget):
    """Displays a titled, zoomable image panel with optional click-to-select support.

    - Transparency is visualized with a checkerboard background.
    - A translucent selection overlay can be drawn on top (used by the magic wand)
      without mutating the underlying image data.
    - Zoom is manual (buttons or plain mouse-wheel scroll) with a "Fit" option;
      panning is done by left-click-dragging the image directly.
    - Optionally accepts a dropped image file (see `accept_drops`).
    """

    pixel_clicked = Signal(int, int, bool)  # image_x, image_y, shift_held
    file_dropped = Signal(str)  # local filesystem path of a dropped image file

    _OVERLAY_COLOR = (255, 140, 0, 110)  # translucent orange highlight

    def __init__(
        self,
        title: str,
        selectable: bool = False,
        accept_drops: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._selectable = selectable
        self._accept_drops = accept_drops

        self._base_image: Optional[Image.Image] = None  # unscaled RGBA
        self._selection_mask: Optional[np.ndarray] = None
        self._full_res_pixmap: Optional[QPixmap] = None
        self._zoom_factor: float = 1.0

        self._title_label = QLabel(title)
        self._title_label.setAlignment(Qt.AlignCenter)
        self._title_label.setStyleSheet("font-weight: bold; padding: 4px;")

        self._zoom_out_button = QPushButton("-")
        self._zoom_out_button.setFixedWidth(28)
        self._zoom_out_button.clicked.connect(lambda: self._step_zoom(-1))

        self._zoom_in_button = QPushButton("+")
        self._zoom_in_button.setFixedWidth(28)
        self._zoom_in_button.clicked.connect(lambda: self._step_zoom(1))

        self._zoom_fit_button = QPushButton("Fit")
        self._zoom_fit_button.setFixedWidth(40)
        self._zoom_fit_button.clicked.connect(self.zoom_to_fit)

        self._zoom_label = QLabel("100%")
        self._zoom_label.setFixedWidth(48)
        self._zoom_label.setAlignment(Qt.AlignCenter)

        zoom_row = QHBoxLayout()
        zoom_row.addStretch()
        zoom_row.addWidget(self._zoom_out_button)
        zoom_row.addWidget(self._zoom_label)
        zoom_row.addWidget(self._zoom_in_button)
        zoom_row.addWidget(self._zoom_fit_button)
        zoom_row.addStretch()

        self._image_label = _ImageCanvas("No image loaded")
        self._image_label.setAlignment(Qt.AlignCenter)
        self._image_label.setMinimumSize(200, 200)
        self._image_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        if self._selectable:
            self._image_label.clicked.connect(self._on_canvas_clicked)

        self._scroll_area = _ZoomableScrollArea()
        self._scroll_area.setWidget(self._image_label)
        self._scroll_area.setWidgetResizable(False)
        self._scroll_area.setAlignment(Qt.AlignCenter)
        self._scroll_area.zoom_requested.connect(self._step_zoom)
        self._image_label.dragged.connect(self._on_canvas_dragged)

        if self._accept_drops:
            self._scroll_area.setAcceptDrops(True)
            self._scroll_area.file_dropped.connect(self.file_dropped)

        self._empty_text = (
            "No image loaded\nDrag & drop an image here, or use Open Image..."
            if self._accept_drops
            else "No image loaded"
        )
        self._image_label.setText(self._empty_text)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self._title_label)
        layout.addLayout(zoom_row)
        layout.addWidget(self._scroll_area)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def set_image(self, image: Optional[Image.Image]) -> None:
        """Set the base image (or None to clear). Resets any active selection and zoom."""
        self._selection_mask = None
        if image is None:
            self._base_image = None
            self._full_res_pixmap = None
            self._image_label.setText(self._empty_text)
            self._image_label.setPixmap(QPixmap())
            self._image_label.resize(self._image_label.sizeHint())
            self._update_zoom_label()
            return

        self._base_image = image.convert("RGBA")
        self._rebuild_full_res_pixmap()
        self.zoom_to_fit()

    def set_selection_overlay(self, mask: Optional[np.ndarray]) -> None:
        """Highlight `mask` (H, W boolean array matching the base image) translucently."""
        self._selection_mask = mask
        self._rebuild_full_res_pixmap()
        self._render()

    def set_wand_cursor(self, active: bool) -> None:
        """Show a crosshair cursor when magic-wand click mode is active."""
        self._image_label.set_idle_cursor(QCursor(Qt.CrossCursor if active else Qt.OpenHandCursor))

    def clear(self) -> None:
        """Reset the viewer to its empty state."""
        self.set_image(None)

    def zoom_to_fit(self) -> None:
        """Scale the image to fit the current viewport, then render."""
        if self._base_image is None:
            return
        viewport_size = self._scroll_area.viewport().size()
        img_w, img_h = self._base_image.size
        if viewport_size.width() > 0 and viewport_size.height() > 0 and img_w > 0 and img_h > 0:
            factor = min(viewport_size.width() / img_w, viewport_size.height() / img_h)
            self._zoom_factor = max(MIN_ZOOM, min(MAX_ZOOM, factor))
        else:
            self._zoom_factor = 1.0
        self._render()

    def zoom_in(self) -> None:
        self._step_zoom(1)

    def zoom_out(self) -> None:
        self._step_zoom(-1)

    def get_image(self) -> Optional[Image.Image]:
        """Return the current unscaled base image, or None."""
        return self._base_image

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _step_zoom(self, direction: int) -> None:
        if self._base_image is None:
            return
        factor = ZOOM_STEP_FACTOR if direction > 0 else (1.0 / ZOOM_STEP_FACTOR)
        self._zoom_factor = max(MIN_ZOOM, min(MAX_ZOOM, self._zoom_factor * factor))
        self._render()

    def _rebuild_full_res_pixmap(self) -> None:
        """Recompute the (unscaled) composited pixmap: checkerboard + image + selection overlay."""
        if self._base_image is None:
            self._full_res_pixmap = None
            return

        # self._base_image is always normalized to RGBA in set_image(), so we always
        # draw the checkerboard first, then the image, then any selection overlay.
        checker = _checkerboard_pixmap(*self._base_image.size)
        base_qt = QPixmap.fromImage(ImageQt(self._base_image))

        combined = QPixmap(checker.size())
        painter = QPainter(combined)
        painter.drawPixmap(0, 0, checker)
        painter.drawPixmap(0, 0, base_qt)
        if self._selection_mask is not None:
            overlay_pixmap = self._build_overlay_pixmap(self._base_image.size)
            if overlay_pixmap is not None:
                painter.drawPixmap(0, 0, overlay_pixmap)
        painter.end()
        self._full_res_pixmap = combined

    def _build_overlay_pixmap(self, size) -> Optional[QPixmap]:
        if self._selection_mask is None:
            return None
        width, height = size
        overlay_array = np.zeros((height, width, 4), dtype=np.uint8)
        overlay_array[self._selection_mask] = self._OVERLAY_COLOR
        overlay_image = Image.fromarray(overlay_array, mode="RGBA")
        return QPixmap.fromImage(ImageQt(overlay_image))

    def _render(self) -> None:
        if self._full_res_pixmap is None:
            self._update_zoom_label()
            return

        target_width = max(1, round(self._full_res_pixmap.width() * self._zoom_factor))
        target_height = max(1, round(self._full_res_pixmap.height() * self._zoom_factor))
        scaled = self._full_res_pixmap.scaled(
            target_width, target_height, Qt.KeepAspectRatio, Qt.SmoothTransformation
        )
        self._image_label.setPixmap(scaled)
        self._image_label.resize(scaled.size())
        self._update_zoom_label()

    def _update_zoom_label(self) -> None:
        self._zoom_label.setText(f"{round(self._zoom_factor * 100)}%")

    def _on_canvas_clicked(self, local_pos: QPoint, shift_held: bool) -> None:
        if self._base_image is None or self._zoom_factor <= 0:
            return
        image_x = int(local_pos.x() / self._zoom_factor)
        image_y = int(local_pos.y() / self._zoom_factor)
        width, height = self._base_image.size
        if 0 <= image_x < width and 0 <= image_y < height:
            self.pixel_clicked.emit(image_x, image_y, shift_held)

    def _on_canvas_dragged(self, delta: QPoint) -> None:
        """Pan the scroll area by the same amount the mouse moved (dragged content follows the cursor)."""
        h_bar = self._scroll_area.horizontalScrollBar()
        v_bar = self._scroll_area.verticalScrollBar()
        h_bar.setValue(h_bar.value() - delta.x())
        v_bar.setValue(v_bar.value() - delta.y())
