"""Reusable widgets for the background remover UI."""
from __future__ import annotations

from typing import Optional

from PIL import Image
from PIL.ImageQt import ImageQt
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QLabel, QScrollArea, QSizePolicy, QVBoxLayout, QWidget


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


class ImageViewer(QWidget):
    """Displays a titled image panel that scales the image to fit, preserving aspect ratio.

    Images with an alpha channel are composited over a checkerboard so
    transparency is visible to the user.
    """

    def __init__(self, title: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._original_pixmap: Optional[QPixmap] = None

        self._title_label = QLabel(title)
        self._title_label.setAlignment(Qt.AlignCenter)
        self._title_label.setStyleSheet("font-weight: bold; padding: 4px;")

        self._image_label = QLabel("No image loaded")
        self._image_label.setAlignment(Qt.AlignCenter)
        self._image_label.setMinimumSize(200, 200)
        self._image_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        self._scroll_area = QScrollArea()
        self._scroll_area.setWidget(self._image_label)
        self._scroll_area.setWidgetResizable(True)
        self._scroll_area.setAlignment(Qt.AlignCenter)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self._title_label)
        layout.addWidget(self._scroll_area)

    def set_image(self, image: Optional[Image.Image]) -> None:
        """Set the displayed image from a PIL Image (or None to clear)."""
        if image is None:
            self.clear()
            return

        qt_image = ImageQt(image.convert("RGBA"))
        pixmap = QPixmap.fromImage(qt_image)

        if image.mode == "RGBA":
            background = _checkerboard_pixmap(pixmap.width(), pixmap.height())
            painter = QPainter(background)
            painter.drawPixmap(0, 0, pixmap)
            painter.end()
            pixmap = background

        self._original_pixmap = pixmap
        self._update_scaled_pixmap()

    def clear(self) -> None:
        """Reset the viewer to its empty state."""
        self._original_pixmap = None
        self._image_label.setText("No image loaded")
        self._image_label.setPixmap(QPixmap())

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override signature
        super().resizeEvent(event)
        self._update_scaled_pixmap()

    def _update_scaled_pixmap(self) -> None:
        if self._original_pixmap is None:
            return
        scaled = self._original_pixmap.scaled(
            self._image_label.size(),
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation,
        )
        self._image_label.setPixmap(scaled)
