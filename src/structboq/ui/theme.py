"""Clean modern engineering stylesheet for StructBOQ (Thai typography friendly)."""

APP_STYLESHEET = """
QMainWindow, QDialog {
    background-color: #f8fafc;
    color: #0f172a;
    font-family: "Tahoma", "Segoe UI", "Sarabun", "Loma", sans-serif;
    font-size: 10pt;
}

QToolBar {
    background-color: #1e3a5f;
    border: none;
    spacing: 6px;
    padding: 6px 10px;
}

QToolBar QToolButton {
    color: #ffffff;
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 5px;
    padding: 5px 10px;
    font-weight: bold;
}

QToolBar QToolButton:hover {
    background-color: #2b5080;
    border: 1px solid #60a5fa;
}

QToolBar QToolButton:pressed {
    background-color: #172e4c;
}

QTabWidget::pane {
    border: 1px solid #cbd5e1;
    background-color: #ffffff;
    border-radius: 6px;
    margin-top: -1px;
}

QTabBar::tab {
    background-color: #e2e8f0;
    color: #334155;
    padding: 8px 16px;
    margin-right: 3px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    font-weight: bold;
}

QTabBar::tab:selected {
    background-color: #ffffff;
    color: #1e3a5f;
    border: 1px solid #cbd5e1;
    border-bottom: 2px solid #0f766e;
}

QTabBar::tab:hover:!selected {
    background-color: #cbd5e1;
}

QPushButton {
    background-color: #1e3a5f;
    color: #ffffff;
    border: none;
    border-radius: 5px;
    padding: 6px 14px;
    font-weight: bold;
}

QPushButton:hover {
    background-color: #274c7d;
}

QPushButton:pressed {
    background-color: #152b47;
}

QPushButton[variant="secondary"] {
    background-color: #e2e8f0;
    color: #1e293b;
}

QPushButton[variant="secondary"]:hover {
    background-color: #cbd5e1;
}

QPushButton[variant="accent"] {
    background-color: #0f766e;
    color: #ffffff;
}

QPushButton[variant="accent"]:hover {
    background-color: #115e59;
}

QPushButton[variant="danger"] {
    background-color: #dc2626;
    color: #ffffff;
}

QPushButton[variant="danger"]:hover {
    background-color: #b91c1c;
}

QTableWidget {
    background-color: #ffffff;
    alternate-background-color: #f8fafc;
    gridline-color: #e2e8f0;
    selection-background-color: #dbeafe;
    selection-color: #0f172a;
    border: 1px solid #cbd5e1;
    border-radius: 4px;
}

QHeaderView::section {
    background-color: #1e3a5f;
    color: #ffffff;
    padding: 6px 8px;
    border: 1px solid #2b4c76;
    font-weight: bold;
}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QTextEdit {
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 4px;
    padding: 4px 8px;
    min-height: 24px;
}

QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {
    border: 1.5px solid #0f766e;
}

QGroupBox {
    font-weight: bold;
    color: #1e3a5f;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    margin-top: 10px;
    padding-top: 12px;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 6px;
}

QFrame[card="kpi"] {
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-top: 3px solid #0f766e;
    border-radius: 6px;
    padding: 8px 12px;
}

QLabel[role="kpi-title"] {
    color: #475569;
    font-size: 9pt;
}

QLabel[role="kpi-value"] {
    color: #0f766e;
    font-size: 14pt;
    font-weight: bold;
}

QLabel[role="summary-bar"] {
    background-color: #f1f5f9;
    border: 1px solid #cbd5e1;
    border-radius: 5px;
    padding: 7px 12px;
    color: #1e3a5f;
    font-weight: bold;
}
"""
