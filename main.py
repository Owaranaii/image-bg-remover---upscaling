"""Entry point for the Anime Background Remover application (Windows 11)."""
import sys

from PySide6.QtWidgets import QApplication

from app.logger import setup_logging
from app.main_window import MainWindow


def main() -> int:
    setup_logging()
    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    window = MainWindow()
    window.showFullScreen()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
