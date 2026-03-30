from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from app.ui.main_window import MainWindow
from app.utils.logger import setup_logging


def main() -> int:
    base_dir = Path(__file__).resolve().parent
    setup_logging(base_dir)

    app = QApplication(sys.argv)
    app.setApplicationName("Video Tool")

    window = MainWindow(base_dir=base_dir)
    window.show()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
