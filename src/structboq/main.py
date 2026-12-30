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

    from PySide6.QtGui import QColor, QPalette  # type: ignore

    from .ui.main_window import MainWindow
    from .ui.theme import APP_STYLESHEET

    app = QApplication(sys.argv)
    app.setApplicationName("StructBOQ")
    # Force Fusion + explicit light palette so Windows 10/11 Dark Mode
    # never turns QCheckBox / QLabel / QComboBox text invisible (white-on-white).
    app.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor("#f1f5f9"))
    pal.setColor(QPalette.ColorRole.WindowText, QColor("#0f172a"))
    pal.setColor(QPalette.ColorRole.Base, QColor("#ffffff"))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor("#f8fafc"))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor("#ffffff"))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor("#0f172a"))
    pal.setColor(QPalette.ColorRole.Text, QColor("#0f172a"))
    pal.setColor(QPalette.ColorRole.Button, QColor("#e2e8f0"))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor("#0f172a"))
    pal.setColor(QPalette.ColorRole.BrightText, QColor("#ffffff"))
    pal.setColor(QPalette.ColorRole.Highlight, QColor("#1e3a5f"))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor("#64748b"))
    app.setPalette(pal)
    app.setStyleSheet(APP_STYLESHEET)

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
