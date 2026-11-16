"""Launch LyricSync."""

from __future__ import annotations

import sys

from PyQt6.QtWidgets import QApplication

from lyricsync import __app_name__
from lyricsync.ui.icon import app_icon
from lyricsync.ui.main_window import MainWindow


def main() -> int:
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("LyricSync.Desktop.1")
        except Exception:
            pass

    app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    app.setApplicationDisplayName(__app_name__)
    app.setOrganizationName(__app_name__)
    app.setStyle("Fusion")
    app.setWindowIcon(app_icon())

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
