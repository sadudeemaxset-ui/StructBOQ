"""Clean modern engineering stylesheet for StructBOQ (Windows Dark-Mode safe & Thai typography friendly)."""

APP_STYLESHEET = """
QWidget {
    color: #0f172a;
    font-family: "Segoe UI", "Tahoma", "Sarabun", "Loma", sans-serif;
    font-size: 10pt;
}

QMainWindow, QDialog {
    background-color: #f1f5f9;
    color: #0f172a;
}

QMenuBar {
    background-color: #0f2544;
    color: #ffffff;
    padding: 2px 6px;
}

QMenuBar::item {
    background-color: transparent;
    color: #ffffff;
    padding: 5px 10px;
    border-radius: 4px;
}

QMenuBar::item:selected {
    background-color: #1e3a5f;
}

QMenu {
    background-color: #ffffff;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    padding: 4px;
}

QMenu::item {
    padding: 6px 24px 6px 14px;
    color: #0f172a;
    border-radius: 4px;
}

QMenu::item:selected {
    background-color: #dbeafe;
    color: #1e3a5f;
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
    border-radius: 6px;
    padding: 6px 11px;
    font-weight: bold;
}

QToolBar QToolButton:hover {
    background-color: #2b5080;
    border: 1px solid #60a5fa;
}

QToolBar QToolButton:pressed {
    background-color: #172e4c;
}

QStatusBar {
    background-color: #e2e8f0;
    color: #1e293b;
    border-top: 1px solid #cbd5e1;
}

QLabel {
    color: #0f172a;
    background-color: transparent;
}

QCheckBox, QRadioButton {
    color: #0f172a;
    background-color: transparent;
    spacing: 8px;
    padding: 3px 2px;
    font-weight: 500;
}

QCheckBox:hover {
    color: #1e3a5f;
}

QTabWidget::pane {
    border: 1px solid #cbd5e1;
    background-color: #ffffff;
    border-radius: 8px;
    margin-top: -1px;
}

QTabBar::tab {
    background-color: #e2e8f0;
    color: #334155;
    padding: 9px 16px;
    margin-right: 4px;
    border-top-left-radius: 7px;
    border-top-right-radius: 7px;
    font-weight: bold;
}

QTabBar::tab:selected {
    background-color: #ffffff;
    color: #1e3a5f;
    border: 1px solid #cbd5e1;
    border-bottom: 3px solid #0f766e;
}

QTabBar::tab:hover:!selected {
    background-color: #cbd5e1;
    color: #0f172a;
}

QPushButton {
    background-color: #1e3a5f;
    color: #ffffff;
    border: none;
    border-radius: 6px;
    padding: 7px 14px;
    font-weight: bold;
}

QPushButton:hover {
    background-color: #274c7d;
}

QPushButton:pressed {
    background-color: #152b47;
}

QPushButton:disabled {
    background-color: #94a3b8;
    color: #f8fafc;
}

QPushButton[variant="secondary"] {
    background-color: #e2e8f0;
    color: #0f172a;
    border: 1px solid #cbd5e1;
}

QPushButton[variant="secondary"]:hover {
    background-color: #cbd5e1;
    color: #0f172a;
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
    color: #0f172a;
    gridline-color: #e2e8f0;
    selection-background-color: #dbeafe;
    selection-color: #0f172a;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
}

QTableWidget::item {
    color: #0f172a;
    padding: 4px 6px;
}

QHeaderView::section {
    background-color: #1e3a5f;
    color: #ffffff;
    padding: 7px 8px;
    border: 1px solid #2b4c76;
    font-weight: bold;
}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QTextEdit {
    background-color: #ffffff;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    border-radius: 5px;
    padding: 4px 8px;
    min-height: 24px;
}

QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QTextEdit:focus {
    border: 1.5px solid #0f766e;
}

QComboBox QAbstractItemView {
    background-color: #ffffff;
    color: #0f172a;
    selection-background-color: #dbeafe;
    selection-color: #1e3a5f;
    border: 1px solid #cbd5e1;
}

QGroupBox {
    background-color: #ffffff;
    font-weight: bold;
    color: #1e3a5f;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    margin-top: 12px;
    padding: 14px 10px 10px 10px;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
    background-color: #ffffff;
    color: #1e3a5f;
}

QProgressBar {
    background-color: #e2e8f0;
    border: 1px solid #cbd5e1;
    border-radius: 5px;
    text-align: center;
    color: #0f172a;
    font-weight: bold;
}

QProgressBar::chunk {
    background-color: #0f766e;
    border-radius: 4px;
}

QFrame[card="kpi"] {
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-top: 3px solid #0f766e;
    border-radius: 7px;
    padding: 8px 12px;
}

QLabel[role="kpi-title"] {
    color: #475569;
    font-size: 9pt;
}

QLabel[role="kpi-value"] {
    color: #0f766e;
    font-size: 13pt;
    font-weight: bold;
}

QLabel[role="summary-bar"] {
    background-color: #f1f5f9;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 7px 12px;
    color: #1e3a5f;
    font-weight: bold;
}
"""
