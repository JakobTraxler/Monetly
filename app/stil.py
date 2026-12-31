"""Aussehen: Stylesheet und Paletten. Farben hier immer im hellen Orange-Schema schreiben – theme.css() setzt Akzent und Dunkelmodus um."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette

from . import theme as T
from .core import Config

STYLE = """
* { font-family: 'Segoe UI Variable Text', 'Segoe UI', '.AppleSystemUIFont', 'SF Pro Text', 'Helvetica Neue', 'Jost', sans-serif; font-size: 13px; color: #1f2937; }
QMainWindow, QDialog, #content, QScrollArea, QScrollArea > QWidget > QWidget { background: #f6f7f9; }
QLabel { background: transparent; }

/* Seitenleiste */
#sidebar { background: #ffffff; border-right: 1px solid #e8eaee; }
#brand { font-size: 18px; font-weight: 700; color: #E74011; padding: 4px 8px; }
#brandSub { color: #9ca3af; font-size: 11px; padding: 0 8px 10px 8px; }
#nav { background: transparent; border: none; outline: 0; }
QPushButton#leise { background: transparent; border: none; color: #6b7280; padding: 4px 8px; font-size: 12px; }
QPushButton#leise:hover { background: #f3f4f6; border-radius: 8px; color: #111827; }
#nav::item { padding: 6px 10px; margin: 1px 6px; border-radius: 8px; color: #374151; }
#nav::item:hover { background: #f3f4f6; }
#nav::item:selected { background: #fff1ea; color: #c2410c; font-weight: 600; }

/* Kopfleiste */
#topbar { background: transparent; }
#pageTitle { font-size: 22px; font-weight: 700; color: #111827; }
#pageSub { color: #6b7280; font-size: 12px; }
#hint { color: #6b7280; font-size: 12px; }
#sumLabel { font-size: 14px; font-weight: 600; padding: 6px 4px; }
#cardTitle { color: #6b7280; font-size: 11px; font-weight: 600; letter-spacing: 0.5px; }
#warnBox { background: #fffbeb; border: 1px solid #fde68a; border-radius: 10px; padding: 10px 14px; color: #92400e; }
#card { background: white; border: 1px solid #eceef2; border-radius: 12px; }
#segBox { background: #eef0f3; border-radius: 10px; }
QFrame#mapCard { border: none; background: transparent; }
QPushButton#segBtnE, QPushButton#segBtnA { background: transparent; border: none; border-radius: 8px;
    padding: 7px 18px; font-weight: 600; color: #6b7280; }
QPushButton#segBtnE:hover, QPushButton#segBtnA:hover { color: #1f2937; }
QPushButton#segBtnE:checked { background: white; color: #16a34a; }
QPushButton#segBtn { background: transparent; border: none; border-radius: 8px; padding: 6px 16px; color: #6b7280;
    font-weight: 600; }
QPushButton#segBtn:hover { color: #1f2937; }
QPushButton#segBtn:checked { background: white; color: #ea580c; }
QPushButton#segBtnA:checked { background: white; color: #dc2626; }
QPushButton#todoItem { text-align: left; background: #fafbfc; border: 1px solid #eceef2; border-radius: 8px;
    padding: 7px 12px; font-weight: 500; }
QPushButton#todoItem:hover { background: #fff1ea; border-color: #fbd5c7; }
#trend { font-size: 12px; }
#bannerDraft { background: #fffbeb; border: 1px solid #fde68a; border-radius: 8px; padding: 8px 12px; color: #92400e; }
#suggestBar { background: #eff6ff; border: 1px solid #bfdbfe; border-radius: 8px; color: #1e3a8a; }
QPushButton#suggestChip { background: #eff6ff; border: 1px solid #bfdbfe; color: #1e40af; border-radius: 11px; padding: 2px 10px; font-size: 12px; }
QPushButton#suggestChip:hover { background: #dbeafe; }
#bannerLocked { background: #f3f4f6; border: 1px solid #e5e7eb; border-radius: 8px; padding: 8px 12px; color: #374151; }
QToolButton#primaryTool { background: #E74011; color: white; border: none; border-radius: 8px; padding: 8px 16px;
    font-weight: 600; }
QToolButton#primaryTool:hover { background: #cf3a0f; }
QPushButton#chip { background: #f3f4f6; border: 1px solid #e5e7eb; border-radius: 12px; padding: 3px 10px;
    font-size: 12px; color: #374151; }
QPushButton#chip:hover { background: #fff1ea; border-color: #fbd5c7; }
#heroTitle { font-size: 20px; font-weight: 700; color: #111827; }
#infoCard { background: #fafbfc; border: 1px solid #eceef2; border-radius: 10px; }
#infoText { color: #1f2937; font-size: 13px; }
#logoBox { background: white; border: 1px dashed #d6d9de; border-radius: 10px; color: #9ca3af; }
QToolButton#colorPick { text-align: left; padding: 5px 10px; font-size: 12px; }
QPushButton#modeBtn { padding: 9px 16px; border-radius: 10px; font-weight: 600; }
QPushButton#modeBtn:checked { border: 2px solid #E74011; background: #fff1ea; color: #111827; }
QToolButton#tplSwatch { border: 2px solid transparent; border-radius: 15px; padding: 2px; background: transparent; }
QToolButton#tplSwatch:hover { border-color: #e5e7eb; }
QToolButton#tplSwatch:checked { border-color: #1f2937; }
QToolButton#swatch { border: 2px solid transparent; border-radius: 12px; background: white; padding: 6px 4px 4px 4px;
    font-size: 12px; color: #374151; }
QToolButton#swatch:hover { border-color: #e5e7eb; background: #f9fafb; }
QToolButton#swatch:checked { border-color: #1f2937; background: white; font-weight: 600; }

/* Buttons */
QPushButton, QToolButton { padding: 7px 14px; border: 1px solid #dfe2e7; border-radius: 8px; background: white;
                           color: #1f2937; font-weight: 500; }
QPushButton:hover, QToolButton:hover { background: #f9fafb; border-color: #c9cdd4; }
QPushButton:pressed { background: #f3f4f6; }
QPushButton:disabled, QToolButton:disabled { color: #a3a8b1; background: #f3f4f6; border-color: #eceef2; }
QPushButton#primary { background: #E74011; color: white; border: 1px solid #E74011; font-weight: 600; }
QPushButton#primary:hover { background: #cf3a0f; }
QPushButton#primary:disabled { background: #f3f4f6; color: #9ca3af; border-color: #e5e7eb; }
QPushButton#primaryGreen { background: #16a34a; color: white; border: 1px solid #16a34a; font-weight: 600; }
QPushButton#primaryGreen:hover { background: #15803d; }
QPushButton#primaryRed { background: #dc2626; color: white; border: 1px solid #dc2626; font-weight: 600; }
QPushButton#primaryRed:hover { background: #b91c1c; }
QPushButton#primaryPurple { background: #7c3aed; color: white; border: 1px solid #7c3aed; font-weight: 600; }
QPushButton#primaryTeal { background: #0f766e; color: white; border: 1px solid #0f766e; font-weight: 600; }
QTreeWidget#folderTree { background: white; border: 1px solid #eceef2; border-radius: 12px; padding: 6px; outline: 0; }
QTreeWidget#folderTree::item { padding: 5px 4px; border-radius: 6px; }
QTreeWidget#folderTree::item:selected { background: #ecfdf5; color: #0f766e; font-weight: 600; }
QTreeWidget#equipTree { background: white; border: 1px solid #eceef2; border-radius: 12px; padding: 4px; outline: 0; }
QTreeWidget#equipTree::item { padding: 6px 2px; border-bottom: 1px solid #f3f4f6; }
QTreeWidget#equipTree::item:selected { background: #f5f3ff; color: #4c1d95; }
QTreeWidget#equipTree::item:hover:!selected { background: #faf9ff; }
QPushButton#primaryCyan { background: #0891b2; color: white; border: 1px solid #0891b2; font-weight: 600; }
QToolButton#saveBtn { border: 1px solid #e5e7eb; background: white; border-radius: 8px; padding: 5px; }
QToolButton#saveBtn:hover { background: #fff1ea; border-color: #fbd5c7; }
QToolButton#saveBtn:pressed { background: #ffe1d3; }
QToolButton#iconBtn { border: 1px solid transparent; background: transparent; padding: 4px; border-radius: 6px; }
QToolButton#iconBtn:hover { background: #fff1ea; border-color: #fbd5c7; }
QToolButton#iconBtn:disabled { background: transparent; }
QTabWidget::pane { border: none; border-top: 1px solid #eceef2; top: -1px; }
QTabBar { background: transparent; }
QTabBar::tab { background: transparent; border: none; padding: 9px 2px 9px 2px; margin-right: 26px; color: #6b7280;
    border-bottom: 3px solid transparent; font-weight: 600; }
QTabBar::tab:selected { color: #E74011; border-bottom: 3px solid #E74011; }
QTabBar::tab:hover:!selected { color: #111827; }
QTabWidget#subTabs::pane { border: none; }

/* Buchungen: Kennzahlen + Filter-Chips */
#kpiCard, #kpiWarn { background: white; border: 1px solid #eceef2; border-radius: 12px; }
#kpiWarn { background: #fffbeb; border-color: #fcd34d; }
#kpiWarn[ok="true"] { background: #f0fdf4; border-color: #bbf7d0; }
#kpiTitle { color: #6b7280; font-size: 12px; }
#kpiValue { font-size: 21px; font-weight: 700; color: #111827; }
#kpiWarn #kpiValue { color: #b45309; }
#kpiWarn[ok="true"] #kpiValue { color: #15803d; }
QPushButton#filterChip { background: white; border: 1px solid #e5e7eb; border-radius: 14px; padding: 5px 12px;
    color: #4b5563; font-weight: 500; }
QPushButton#filterChip:hover { border-color: #c9cdd4; color: #111827; }
QPushButton#filterChip:checked { background: #2563eb; border-color: #2563eb; color: white; }
QPushButton#filterChip[warn="true"] { border-color: #fcd34d; color: #b45309; font-weight: 600; }
QPushButton#filterChip[warn="true"]:checked { background: #b45309; border-color: #b45309; color: white; }
QToolButton#moreBtn { background: white; border: 1px solid #dfe2e7; border-radius: 8px; padding: 6px 12px; color: #374151; }
QToolButton#spaltenKnopf { background: white; border: 1px solid #dfe2e7; border-radius: 8px; padding: 6px 10px; color: #374151; }
QToolButton#spaltenKnopf:hover { border-color: #9ca3af; }
QToolButton#moreBtn::menu-indicator { image: none; width: 0; }
QToolButton#iconPick { background: transparent; border: 1px solid transparent; border-radius: 7px; padding: 2px;
    min-width: 26px; min-height: 24px; }
QToolButton#iconPick:hover { background: white; border-color: #dfe2e7; }
QToolButton#iconPick::menu-indicator { image: none; width: 0; }

/* Einheitlicher Kopf in Detailfenstern */
#dlgHead { background: transparent; }
#dlgIcon { border-radius: 11px; }
#dlgTitle { font-size: 19px; font-weight: 700; color: #111827; }
#dlgSub { color: #6b7280; font-size: 12px; }
#dlgFoot { border-top: 1px solid #eceef2; }

/* Import-Fenster */
#dropZone { border: 2px dashed #cbd5e1; border-radius: 12px; background: #f8fafc; }
#dropZone[hover="true"] { border-color: #2563eb; background: #eff6ff; }
QPushButton#importCard { background: white; border: 1px solid #e5e7eb; border-radius: 12px; padding: 12px 14px;
    text-align: left; }
QPushButton#importCard:hover { border-color: #93c5fd; background: #f8fbff; }
QPushButton#danger { color: #b91c1c; }
QPushButton#danger:hover { background: #fef2f2; border-color: #fecaca; }
QPushButton#ghost { background: white; border: 1px solid #dfe2e7; color: #374151; }
QPushButton#ghost:hover { background: #f9fafb; border-color: #c9cdd4; }
QPushButton#small { padding: 3px 10px; border-radius: 6px; font-size: 12px; }

/* Eingaben */
QLineEdit, QPlainTextEdit, QListWidget, QSpinBox, QDoubleSpinBox, QDateEdit, QComboBox {
    background: white; border: 1px solid #dfe2e7; border-radius: 7px; padding: 5px 8px; color: #1f2937;
    selection-background-color: #fbd5c7; selection-color: #1f2937; }
QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus, QComboBox:focus {
    border: 1px solid #E74011; }
QComboBox { padding-right: 28px; combobox-popup: 0; }
QComboBox:hover { border-color: #c4c9d1; }
QComboBox:on { border-color: #E74011; }
QComboBox QAbstractItemView { background: white; border: 1px solid #e5e7eb; border-radius: 0; padding: 4px; min-width: 250px;
    outline: 0; selection-background-color: #fff1ea; selection-color: #111827; }
QComboBox QAbstractItemView::item { min-height: 30px; padding: 0 10px; border-radius: 7px; color: #1f2937; }
QComboBox QAbstractItemView::item:hover { background: #f5f6f8; }
QComboBox QAbstractItemView::item:selected { background: #fff1ea; color: #111827; }
QComboBox#cellCombo { padding: 2px 20px 2px 8px; border-radius: 7px; border: 1px solid #e5e7eb; background: #fafafa; }
QComboBox#cellCombo:hover { background: white; border-color: #c4c9d1; }
QComboBox#cellCombo[warn="true"] { background: #fffbeb; border-color: #fcd34d; }
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { width: 16px;
    border: none; }

/* Tabellen */
QTableView::indicator:unchecked, QListView::indicator:unchecked { width: 13px; height: 13px; border: 1px solid #9ca3af; border-radius: 2px; background: white; }
QTableWidget, QTableView { background: white; border: 1px solid #eceef2; border-radius: 12px; gridline-color: #f1f2f4;
    selection-background-color: #fff1ea; selection-color: #1f2937; }
QTableWidget::item { padding: 0 8px; border-bottom: 1px solid #f3f4f6; }
QTableWidget::item:selected { background: #ffe8dc; color: #111827; }
QHeaderView { background: transparent; }
QHeaderView::section { background: white; color: #6b7280; padding: 8px; border: none;
    border-bottom: 1px solid #eceef2; font-weight: 600; font-size: 12px; }
QHeaderView::section:hover { color: #111827; }
QTableCornerButton::section { background: white; border: none; }

QGroupBox { font-weight: 600; border: 1px solid #eceef2; border-radius: 12px; margin-top: 32px; padding: 14px 14px 12px 14px;
    background: white; }
QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top left; left: 2px; top: 8px; padding: 0 2px; color: #E74011; background: transparent; }
QMenu { background: white; border: 1px solid #e5e7eb; border-radius: 10px; padding: 5px; }
QMenu::item { padding: 7px 22px 7px 12px; border-radius: 7px; color: #1f2937; }
QMenu::item:selected { background: #fff1ea; color: #111827; }
QMenu::separator { height: 1px; background: #eceef2; margin: 4px 8px; }
QMenu::icon { padding-left: 8px; }
QToolButton::menu-indicator { image: none; width: 0; }
QCalendarWidget QWidget#qt_calendar_navigationbar { background: #E74011; }
QCalendarWidget QToolButton { color: white; background: transparent; border: none; font-weight: 600; padding: 4px 8px; }
QCalendarWidget QToolButton:hover { background: rgba(255,255,255,0.18); }
QCalendarWidget QAbstractItemView { selection-background-color: #E74011; selection-color: white; outline: 0; }
QMenu::item:disabled { color: #9ca3af; }
QToolTip { background: #111827; color: white; border: none; padding: 5px 8px; border-radius: 5px; }
QStatusBar { color: #6b7280; background: #f6f7f9; }
QProgressBar { background: #e5e7eb; border: none; border-radius: 4px; min-height: 8px; max-height: 8px; }
QProgressBar::chunk { background: #E74011; border-radius: 4px; }
QScrollBar:vertical { background: transparent; width: 12px; margin: 2px 2px 2px 2px; border: none; }
QScrollBar::handle:vertical { background: #d3d7dd; border-radius: 4px; min-height: 32px; margin: 0 0; }
QScrollBar::handle:vertical:hover, QScrollBar::handle:vertical:pressed { background: #aab0b9; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 2px; border: none; }
QScrollBar::handle:horizontal { background: #d3d7dd; border-radius: 4px; min-width: 32px; }
QScrollBar::handle:horizontal:hover, QScrollBar::handle:horizontal:pressed { background: #aab0b9; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; border: none; background: none; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QScrollBar::up-arrow, QScrollBar::down-arrow, QScrollBar::left-arrow, QScrollBar::right-arrow { width: 0; height: 0; }
QSplitter::handle { background: #eceef2; }
QListWidget { outline: 0; padding: 4px; }
QListWidget::item { padding: 5px 8px; border-radius: 6px; }
QListWidget::item:hover { background: #f5f6f8; }
QListWidget::item:selected { background: #fff1ea; color: #111827; }
QCheckBox { spacing: 6px; }
"""

def light_palette():
    """Festes helles Farbschema – unabhängig vom Windows-Dunkelmodus."""
    p = QPalette()
    dark, white = QColor("#1f2937"), QColor("#ffffff")
    for group in (QPalette.Active, QPalette.Inactive, QPalette.Disabled):
        p.setColor(group, QPalette.Window, QColor("#f6f7f9"))
        p.setColor(group, QPalette.Base, white)
        p.setColor(group, QPalette.AlternateBase, QColor("#fafafa"))
        p.setColor(group, QPalette.Button, white)
        p.setColor(group, QPalette.ToolTipBase, QColor("#111827"))
        p.setColor(group, QPalette.Highlight, QColor("#ffe8dc"))
        p.setColor(group, QPalette.HighlightedText, dark)
        p.setColor(group, QPalette.Link, QColor("#E74011"))
        p.setColor(group, QPalette.PlaceholderText, QColor("#9ca3af"))
        txt = QColor("#a3a8b1") if group == QPalette.Disabled else dark
        for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
            p.setColor(group, role, txt)
        p.setColor(group, QPalette.ToolTipText, white)
        p.setColor(group, QPalette.BrightText, white)
    return p


def dark_palette():
    """Dunkles Farbschema (Darkmode)."""
    p = QPalette()
    txt, base = QColor("#e5e7eb"), QColor("#1e2128")
    for group in (QPalette.Active, QPalette.Inactive, QPalette.Disabled):
        p.setColor(group, QPalette.Window, QColor("#15171c"))
        p.setColor(group, QPalette.Base, base)
        p.setColor(group, QPalette.AlternateBase, QColor("#23262e"))
        p.setColor(group, QPalette.Button, base)
        p.setColor(group, QPalette.ToolTipBase, QColor("#2a2e37"))
        p.setColor(group, QPalette.Highlight, QColor(T.mix(T.accent(), 0.30, "#1e2128")))
        p.setColor(group, QPalette.HighlightedText, QColor("#ffffff"))
        p.setColor(group, QPalette.Link, QColor(T.accent()))
        p.setColor(group, QPalette.PlaceholderText, QColor("#8b93a1"))
        c = QColor("#6b7280") if group == QPalette.Disabled else txt
        for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
            p.setColor(group, role, c)
        p.setColor(group, QPalette.ToolTipText, QColor("#ffffff"))
        p.setColor(group, QPalette.BrightText, QColor("#ffffff"))
    return p


def checkbox_palette(app):
    """Rahmen leerer Kästchen im dunklen Design sichtbar machen (Qt leitet ihn aus der Fensterfarbe ab)."""
    if T.dark():
        p = dark_palette()
        for group in (QPalette.Active, QPalette.Inactive, QPalette.Disabled):
            p.setColor(group, QPalette.Window, QColor("#a8b0bd"))
        for cls in ("QCheckBox", "QRadioButton"):
            app.setPalette(p, cls)


def wants_dark(app, mode):
    """mode: 'hell' | 'dunkel' | 'system'."""
    if mode == "dunkel":
        return True
    if mode == "system":
        try:
            return app.styleHints().colorScheme() == Qt.ColorScheme.Dark
        except Exception:
            return False
    return False


def combo_arrow_qss():
    """Moderner Pfeil für alle Dropdowns. Wird als SVG in den Einstellungsordner geschrieben,
    damit er auch in der fertigen EXE sicher gefunden wird."""
    from .icons import svg_text
    try:
        d = Config().dir / "ui"
        d.mkdir(parents=True, exist_ok=True)
        f = d / "chevron.svg"
        f.write_text(svg_text("chevron", "#a0a8b6" if T.dark() else "#6b7280", 2.2), encoding="utf-8")
        u = f.as_posix()
    except Exception:
        return ""          # ohne Datei bleibt der Standard-Pfeil sichtbar
    return (f"""
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right; width: 26px; border: none; }}
QComboBox#cellCombo::drop-down {{ width: 20px; }}
QDateEdit {{ padding-right: 28px; }}
QDateEdit::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right; width: 26px; border: none; }}
QDateEdit::down-arrow {{ image: url("{u}"); width: 12px; height: 12px; }}
QComboBox::down-arrow {{ image: url("{u}"); width: 12px; height: 12px; }}
QComboBox::down-arrow:on {{ top: 1px; }}
""")
