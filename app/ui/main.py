from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from app.ui.window import MainWindow


def run() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName("BA Assistant Dataverse App")

    window = MainWindow()
    window.show()

    sys.exit(app.exec())
