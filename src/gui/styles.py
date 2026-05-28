DARK_THEME_QSS = """
/* Global Styles */
QWidget {
    background-color: #121214;
    color: #f3f4f6;
    font-family: 'Segoe UI', -apple-system, Roboto, Helvetica, sans-serif;
    font-size: 13px;
}

/* Tab Widget Styling */
QTabWidget::pane {
    border: 1px solid #2d2d34;
    background-color: #1a1a1e;
    border-radius: 6px;
    padding: 10px;
}

QTabBar::tab {
    background-color: #27272a;
    color: #9ca3af;
    padding: 6px 12px;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
    margin-right: 2px;
    font-weight: 500;
}

QTabBar::tab:selected {
    background-color: #1a1a1e;
    color: #ffffff;
    border-bottom: 2px solid #6366f1;
    font-weight: bold;
}

QTabBar::tab:hover {
    background-color: #3f3f46;
    color: #ffffff;
}

/* Sidebar Area */
QFrame#sidebar {
    background-color: #1a1a1e;
    border-right: 1px solid #2d2d34;
}

/* Scroll Area */
QScrollArea {
    border: none;
    background-color: transparent;
}

/* Buttons */
QPushButton {
    background-color: #27272a;
    color: #f3f4f6;
    border: 1px solid #3f3f46;
    border-radius: 6px;
    padding: 8px 16px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #3f3f46;
    border-color: #52525b;
}

QPushButton:pressed {
    background-color: #18181b;
}

/* Accent/Primary Button */
QPushButton#primaryBtn {
    background-color: #6366f1;
    color: #ffffff;
    border: 1px solid #4f46e5;
}

QPushButton#primaryBtn:hover {
    background-color: #4f46e5;
    border-color: #4338ca;
}

QPushButton#primaryBtn:pressed {
    background-color: #3730a3;
}

/* Danger Button */
QPushButton#dangerBtn {
    background-color: #ef4444;
    color: #ffffff;
    border: 1px solid #dc2626;
}

QPushButton#dangerBtn:hover {
    background-color: #dc2626;
    border-color: #b91c1c;
}

/* Labels */
QLabel {
    background-color: transparent;
}

QLabel#titleLabel {
    font-size: 18px;
    font-weight: 600;
    color: #ffffff;
    padding-bottom: 5px;
}

QLabel#sectionHeader {
    font-size: 11px;
    font-weight: 700;
    color: #818cf8;
    text-transform: uppercase;
    letter-spacing: 1px;
    margin-top: 15px;
    margin-bottom: 5px;
}

QLabel#pageIndicator {
    font-size: 14px;
    font-weight: 600;
    color: #e2e8f0;
}

/* Combo Box */
QComboBox {
    background-color: #27272a;
    border: 1px solid #3f3f46;
    border-radius: 6px;
    padding: 6px 12px;
    min-width: 120px;
    color: #f3f4f6;
}

QComboBox:hover {
    border-color: #6366f1;
}

QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 20px;
    border-left-width: 0px;
}

QComboBox QAbstractItemView {
    background-color: #1a1a1e;
    border: 1px solid #3f3f46;
    selection-background-color: #6366f1;
    selection-color: #ffffff;
    color: #f3f4f6;
}

/* List Widget (Files List) */
QListWidget {
    background-color: #18181b;
    border: 1px solid #27272a;
    border-radius: 8px;
    padding: 4px;
}

QListWidget::item {
    padding: 8px;
    border-radius: 4px;
    color: #d1d5db;
}

QListWidget::item:hover {
    background-color: #27272a;
    color: #ffffff;
}

QListWidget::item:selected {
    background-color: #312e81;
    color: #e0e7ff;
    border: 1px solid #4338ca;
}

/* Sliders */
QSlider::groove:horizontal {
    border: 1px solid #27272a;
    height: 6px;
    background: #18181b;
    border-radius: 3px;
}

QSlider::sub-page:horizontal {
    background: #6366f1;
    border-radius: 3px;
}

QSlider::handle:horizontal {
    background: #ffffff;
    border: 1px solid #6366f1;
    width: 14px;
    height: 14px;
    margin-top: -5px;
    border-radius: 7px;
}

QSlider::handle:horizontal:hover {
    background: #e0e7ff;
    border-color: #4f46e5;
}

/* Spinbox */
QSpinBox {
    background-color: #27272a;
    border: 1px solid #3f3f46;
    border-radius: 6px;
    padding: 6px;
    color: #f3f4f6;
}

QSpinBox:hover {
    border-color: #6366f1;
}

/* ScrollBars */
QScrollBar:vertical {
    border: none;
    background: #1a1a1e;
    width: 10px;
    margin: 0px;
}

QScrollBar::handle:vertical {
    background: #3f3f46;
    min-height: 20px;
    border-radius: 5px;
}

QScrollBar::handle:vertical:hover {
    background: #52525b;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QScrollBar:horizontal {
    border: none;
    background: #1a1a1e;
    height: 10px;
    margin: 0px;
}

QScrollBar::handle:horizontal {
    background: #3f3f46;
    min-width: 20px;
    border-radius: 5px;
}

QScrollBar::handle:horizontal:hover {
    background: #52525b;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}

/* Tooltips */
QToolTip {
    background-color: #1f2937;
    color: #f9fafb;
    border: 1px solid #374151;
    border-radius: 4px;
    padding: 4px;
}
"""

LIGHT_THEME_QSS = """
/* Global Styles */
QWidget {
    background-color: #f9fafb;
    color: #1f2937;
    font-family: 'Segoe UI', -apple-system, Roboto, Helvetica, sans-serif;
    font-size: 13px;
}

/* Tab Widget Styling */
QTabWidget::pane {
    border: 1px solid #e5e7eb;
    background-color: #ffffff;
    border-radius: 6px;
    padding: 10px;
}

QTabBar::tab {
    background-color: #e5e7eb;
    color: #4b5563;
    padding: 6px 12px;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
    margin-right: 2px;
    font-weight: 500;
}

QTabBar::tab:selected {
    background-color: #ffffff;
    color: #111827;
    border-bottom: 2px solid #6366f1;
    font-weight: bold;
}

QTabBar::tab:hover {
    background-color: #f3f4f6;
    color: #111827;
}

/* Sidebar Area */
QFrame#sidebar {
    background-color: #ffffff;
    border-right: 1px solid #e5e7eb;
}

/* Scroll Area */
QScrollArea {
    border: none;
    background-color: transparent;
}

/* Buttons */
QPushButton {
    background-color: #ffffff;
    color: #374151;
    border: 1px solid #d1d5db;
    border-radius: 6px;
    padding: 8px 16px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #f3f4f6;
    border-color: #9ca3af;
}

QPushButton:pressed {
    background-color: #e5e7eb;
}

/* Accent/Primary Button */
QPushButton#primaryBtn {
    background-color: #6366f1;
    color: #ffffff;
    border: 1px solid #4f46e5;
}

QPushButton#primaryBtn:hover {
    background-color: #4f46e5;
    border-color: #4338ca;
}

QPushButton#primaryBtn:pressed {
    background-color: #3730a3;
}

/* Danger Button */
QPushButton#dangerBtn {
    background-color: #ef4444;
    color: #ffffff;
    border: 1px solid #dc2626;
}

QPushButton#dangerBtn:hover {
    background-color: #dc2626;
    border-color: #b91c1c;
}

/* Labels */
QLabel {
    background-color: transparent;
}

QLabel#titleLabel {
    font-size: 18px;
    font-weight: 600;
    color: #111827;
    padding-bottom: 5px;
}

QLabel#sectionHeader {
    font-size: 11px;
    font-weight: 700;
    color: #4f46e5;
    text-transform: uppercase;
    letter-spacing: 1px;
    margin-top: 15px;
    margin-bottom: 5px;
}

QLabel#pageIndicator {
    font-size: 14px;
    font-weight: 600;
    color: #374151;
}

/* Combo Box */
QComboBox {
    background-color: #ffffff;
    border: 1px solid #d1d5db;
    border-radius: 6px;
    padding: 6px 12px;
    min-width: 120px;
    color: #374151;
}

QComboBox:hover {
    border-color: #6366f1;
}

QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 20px;
    border-left-width: 0px;
}

QComboBox QAbstractItemView {
    background-color: #ffffff;
    border: 1px solid #d1d5db;
    selection-background-color: #6366f1;
    selection-color: #ffffff;
    color: #374151;
}

/* List Widget (Files List) */
QListWidget {
    background-color: #ffffff;
    border: 1px solid #e5e7eb;
    border-radius: 8px;
    padding: 4px;
}

QListWidget::item {
    padding: 8px;
    border-radius: 4px;
    color: #4b5563;
}

QListWidget::item:hover {
    background-color: #f3f4f6;
    color: #111827;
}

QListWidget::item:selected {
    background-color: #e0e7ff;
    color: #312e81;
    border: 1px solid #a5b4fc;
}

/* Sliders */
QSlider::groove:horizontal {
    border: 1px solid #e5e7eb;
    height: 6px;
    background: #ffffff;
    border-radius: 3px;
}

QSlider::sub-page:horizontal {
    background: #6366f1;
    border-radius: 3px;
}

QSlider::handle:horizontal {
    background: #ffffff;
    border: 1px solid #6366f1;
    width: 14px;
    height: 14px;
    margin-top: -5px;
    border-radius: 7px;
}

QSlider::handle:horizontal:hover {
    background: #e0e7ff;
    border-color: #4f46e5;
}

/* Spinbox */
QSpinBox {
    background-color: #ffffff;
    border: 1px solid #d1d5db;
    border-radius: 6px;
    padding: 6px;
    color: #374151;
}

QSpinBox:hover {
    border-color: #6366f1;
}

/* ScrollBars */
QScrollBar:vertical {
    border: none;
    background: #ffffff;
    width: 10px;
    margin: 0px;
}

QScrollBar::handle:vertical {
    background: #d1d5db;
    min-height: 20px;
    border-radius: 5px;
}

QScrollBar::handle:vertical:hover {
    background: #9ca3af;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QScrollBar:horizontal {
    border: none;
    background: #ffffff;
    height: 10px;
    margin: 0px;
}

QScrollBar::handle:horizontal {
    background: #d1d5db;
    min-width: 20px;
    border-radius: 5px;
}

QScrollBar::handle:horizontal:hover {
    background: #9ca3af;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}

/* Tooltips */
QToolTip {
    background-color: #ffffff;
    color: #1f2937;
    border: 1px solid #d1d5db;
    border-radius: 4px;
    padding: 4px;
}
"""
