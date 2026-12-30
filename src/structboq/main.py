"""Application entry point for StructBOQ Desktop App."""

from __future__ import annotations

import sys


def main() -> int:
    try:
        from PySide6.QtWidgets import QApplication  # type: ignore
    except ImportError:
        print(
            "ไม่พบไลบรารี PySide6 — กรุณาติดตั้งก่อนรันด้วยคำสั่ง:\n"
            "    pip install -r requirements.txt",
            file=sys.stderr,
        )
        return 1

    from .ui.main_window import MainWindow
    from .ui.theme import APP_STYLESHEET

    app = QApplication(sys.argv)
    app.setApplicationName("StructBOQ")
    app.setStyleSheet(APP_STYLESHEET)

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
