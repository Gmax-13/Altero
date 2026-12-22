"""Altero's look: dark purple cyber.

Near-black violet surfaces, a neon violet accent, cyan for secondary
highlights and hot magenta for anything that is on air.
"""

BG = "#0a0612"          # deepest background
SURFACE = "#120b1f"     # sidebar, cards
SURFACE_2 = "#1a1030"   # inputs, hover
BORDER = "#2e1d4d"
GLOW = "#5b2bb5"        # card edge / focus glow
TEXT = "#ece6ff"
MUTED = "#8d7fb3"
ACCENT = "#b266ff"      # neon violet
ACCENT_HI = "#cc94ff"
CYAN = "#3df0ff"        # secondary neon
LIVE = "#ff2bd6"        # on-air magenta
OK = "#3dffb0"
WARN = "#ffcf4d"

MONO = '"Cascadia Code", "JetBrains Mono", "Consolas", monospace'

QSS = f"""
* {{
    font-family: "Segoe UI Variable Text", "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
    color: {TEXT};
}}
QMainWindow, QWidget#page, QStackedWidget, QScrollArea, QScrollArea > QWidget > QWidget {{
    background: {BG};
}}
QWidget#sidebar {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #170c2b, stop:1 {SURFACE});
    border-right: 1px solid {BORDER};
}}
QLabel#brand {{
    font-family: {MONO};
    font-size: 22px;
    font-weight: 700;
    letter-spacing: 6px;
    color: {ACCENT};
    padding: 22px 18px 4px 20px;
}}
QLabel#brandTag {{
    font-family: {MONO};
    font-size: 10px;
    letter-spacing: 2px;
    color: {CYAN};
    padding: 0 18px 18px 21px;
}}
QPushButton#nav {{
    font-family: {MONO};
    text-align: left;
    padding: 11px 20px;
    border: none;
    border-left: 3px solid transparent;
    background: transparent;
    color: {MUTED};
    font-size: 12px;
    letter-spacing: 2px;
}}
QPushButton#nav:hover {{ color: {TEXT}; background: {SURFACE_2}; }}
QPushButton#nav:checked {{
    color: {ACCENT_HI};
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #2a1450, stop:1 transparent);
    border-left: 3px solid {ACCENT};
}}
QLabel#pageTitle {{
    font-family: {MONO};
    font-size: 22px;
    font-weight: 700;
    letter-spacing: 3px;
    color: {TEXT};
}}
QLabel#pageSubtitle {{ color: {MUTED}; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#value {{ font-family: {MONO}; color: {CYAN}; min-width: 52px; }}
QLabel#sectionTitle {{
    font-family: {MONO};
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 3px;
    color: {ACCENT_HI};
}}
QLabel#stat {{ font-family: {MONO}; color: {CYAN}; }}
QFrame#card {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-top: 1px solid {GLOW};
    border-radius: 12px;
}}
QFrame#preview {{
    background: #05030a;
    border: 1px solid {GLOW};
    border-radius: 14px;
}}
QPushButton {{
    background: {SURFACE_2};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 7px 14px;
}}
QPushButton:hover {{ border-color: {ACCENT}; color: {ACCENT_HI}; }}
QPushButton:disabled {{ color: #4f4566; border-color: {BORDER}; }}
QPushButton#primary {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #8a3dff, stop:1 {ACCENT});
    border: none;
    color: white;
    font-weight: 600;
}}
QPushButton#primary:hover {{ background: {ACCENT_HI}; color: white; }}
QPushButton#goLive {{
    font-family: {MONO};
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #8a3dff, stop:1 {LIVE});
    border: none;
    color: white;
    font-size: 15px;
    font-weight: 700;
    letter-spacing: 4px;
    border-radius: 12px;
    padding: 15px;
}}
QPushButton#goLive:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #a35cff, stop:1 #ff5ce1);
    color: white;
}}
QPushButton#goLive[live="true"] {{
    background: {SURFACE_2};
    border: 2px solid {LIVE};
    color: {LIVE};
}}
QPushButton#danger {{ color: {LIVE}; }}
QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox {{
    background: {SURFACE_2};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 6px 10px;
    min-height: 18px;
}}
QComboBox:focus, QLineEdit:focus {{ border-color: {ACCENT}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{
    background: {SURFACE_2};
    border: 1px solid {GLOW};
    selection-background-color: {ACCENT};
    selection-color: white;
}}
QSlider::groove:horizontal {{ height: 4px; background: {BORDER}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7a2cff, stop:1 {CYAN});
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    width: 14px; height: 14px; margin: -6px 0;
    background: {TEXT};
    border: 2px solid {ACCENT};
    border-radius: 8px;
}}
QSlider::handle:horizontal:hover {{ border-color: {CYAN}; }}
QSlider::handle:horizontal:disabled {{ background: #4f4566; border-color: {BORDER}; }}
QCheckBox {{ spacing: 10px; }}
QCheckBox::indicator {{
    width: 34px; height: 18px; border-radius: 9px;
    background: {BORDER};
    border: 1px solid {GLOW};
}}
QCheckBox::indicator:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7a2cff, stop:1 {ACCENT});
    border: 1px solid {ACCENT_HI};
}}
QListWidget {{
    background: {SURFACE_2};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 4px;
}}
QListWidget::item {{ padding: 8px; border-radius: 6px; }}
QListWidget::item:hover {{ background: #241542; }}
QListWidget::item:selected {{ background: {ACCENT}; color: white; }}
QStatusBar {{
    font-family: {MONO};
    font-size: 11px;
    background: {SURFACE};
    border-top: 1px solid {BORDER};
    color: {MUTED};
}}
QToolTip {{ background: {SURFACE_2}; color: {TEXT}; border: 1px solid {GLOW}; padding: 6px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {BORDER}; border-radius: 5px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {GLOW}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QProgressBar {{
    font-family: {MONO};
    background: {SURFACE_2}; border: 1px solid {BORDER}; border-radius: 6px;
    text-align: center; height: 14px;
}}
QProgressBar::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7a2cff, stop:1 {CYAN});
    border-radius: 6px;
}}
"""
