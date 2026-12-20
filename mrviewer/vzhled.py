"""Vzhled MR Viewer - tři motivy ve stylu ostatních aplikací: Tmavý, Šedý a Mušle.

Modul neimportuje Qt, takže jde snadno testovat.
"""
import os
import tempfile


def _theme(name, label, dark, **c):
    c.update(card=c["surface"], panel=c["surface"], base=c["surface"], btn=c["surface2"],
             dark=dark, name=name, label=label, view=c.get("view", "#000000"))
    return c


THEMES = {
    "dark": _theme("dark", "Tmavý", True,
                   bg="#0d1014", side="#11151a", surface="#161b21", surface2="#1c222a", hover="#232a33",
                   border="#262d36", text="#e8ebf0", muted="#8a94a3", accent="#14b8a6", accent2="#0ea5e9",
                   sel="#123a3a", rowalt="#13181d"),
    "gray": _theme("gray", "Šedý", True,
                   bg="#2a2c30", side="#303236", surface="#35383d", surface2="#3d4046", hover="#474b52",
                   border="#4b4f57", text="#eceef1", muted="#a6abb4", accent="#5b9bd5", accent2="#7fb2e5",
                   sel="#415a76", rowalt="#393c41"),
    # Světlý "Mušle": perleťový podklad, tmavě modrofialová skořápka
    "mussel": _theme("mussel", "Mušle", False,
                     bg="#f4f2f8", side="#ece9f4", surface="#ffffff", surface2="#f4f1f9", hover="#e8e3f2",
                     border="#ddd7e8", text="#1c1e35", muted="#6a6782", accent="#3d4a8f", accent2="#7b5aa6",
                     sel="#e1ddf3", rowalt="#faf8fd", nacre=True),
}
THEME_ORDER = ["dark", "gray", "mussel"]
DEFAULT_THEME = "dark"


def _asset(name, color):
    """Malé SVG pro styly Qt (šipka seznamu, fajfka) - Qt umí obrázky ve stylech jen ze souboru."""
    body = {"chev": '<path d="M6 9l6 6 6-6" fill="none" stroke="{c}" stroke-width="2.4" '
                    'stroke-linecap="round" stroke-linejoin="round"/>',
            "check": '<path d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke="{c}" stroke-width="3.2" '
                     'stroke-linecap="round" stroke-linejoin="round"/>'}[name].replace("{c}", color)
    d = os.path.join(tempfile.gettempdir(), "mrviewer-ui")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f"{name}_{color.strip('#')}.svg")
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            f.write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{body}</svg>')
    return path.replace("\\", "/")


def stylesheet(t):
    chev, check = _asset("chev", t["muted"]), _asset("check", "#ffffff")
    qss = f"""
QWidget {{ color: {t['text']}; }}
QMainWindow, QDialog, QMessageBox {{ background: {t['bg']}; }}
QToolBar {{ background: {t['side']}; border: 0; border-bottom: 1px solid {t['border']}; spacing: 4px; padding: 6px; }}
QToolButton {{ padding: 6px 12px; border-radius: 9px; color: {t['text']}; font-weight: 600; background: transparent; }}
QToolButton:hover {{ background: {t['hover']}; }}
QToolButton:pressed, QToolButton:checked {{ background: {t['border']}; }}
QMenuBar {{ background: {t['side']}; color: {t['text']}; }}
QMenuBar::item {{ padding: 6px 11px; border-radius: 7px; background: transparent; }}
QMenuBar::item:selected {{ background: {t['hover']}; }}
QMenu {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 7px 26px 7px 14px; border-radius: 6px; }}
QMenu::item:selected {{ background: {t['hover']}; }}
QMenu::item:disabled {{ color: {t['muted']}; }}
QMenu::separator {{ height: 1px; background: {t['border']}; margin: 5px 8px; }}
QMenu::indicator {{ width: 14px; height: 14px; margin-left: 6px; border-radius: 4px;
    border: 2px solid {t['muted']}; background: transparent; }}
QMenu::indicator:checked {{ background: {t['accent']}; border-color: {t['accent']}; }}
QDockWidget::title {{ background: {t['side']}; padding: 10px 12px; font-weight: 700; color: {t['muted']};
    border-bottom: 1px solid {t['border']}; }}
QListWidget {{ background: {t['side']}; border: 0; outline: 0; }}
QListWidget::item {{ padding: 9px 10px; margin: 2px 6px; border-radius: 8px; }}
QListWidget::item:hover {{ background: {t['hover']}; }}
QListWidget::item:selected {{ background: {t['sel']}; color: {t['text']}; }}
QPushButton {{ background: {t['surface2']}; border: 1px solid {t['border']}; border-radius: 9px;
    padding: 8px 18px; font-weight: 600; }}
QPushButton:hover {{ background: {t['hover']}; }}
QPushButton:pressed {{ background: {t['border']}; }}
QPushButton:default {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {t['accent']}, stop:1 {t['accent2']});
    color: white; border: none; }}
QLineEdit, QComboBox {{ background: {t['surface2']}; border: 1px solid {t['border']}; border-radius: 8px;
    padding: 6px 9px; selection-background-color: {t['accent']}; }}
QLineEdit:focus, QComboBox:focus {{ border: 1px solid {t['accent']}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox::down-arrow {{ image: url("{chev}"); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: {t['surface']}; border: 1px solid {t['border']};
    selection-background-color: {t['hover']}; selection-color: {t['text']}; outline: 0; padding: 4px; }}
QCheckBox {{ spacing: 9px; background: transparent; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 2px solid {t['muted']}; border-radius: 5px;
    background: transparent; }}
QCheckBox::indicator:checked {{ background: {t['accent']}; border-color: {t['accent']}; image: url("{check}"); }}
QTreeWidget {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 10px;
    alternate-background-color: {t['rowalt']}; selection-background-color: {t['sel']};
    selection-color: {t['text']}; outline: 0; }}
QTreeWidget::item {{ padding: 3px 6px; border: none; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{ background: {t['surface']}; color: {t['muted']}; border: none;
    border-bottom: 1px solid {t['border']}; border-right: 1px solid {t['border']}; padding: 7px 8px;
    font-weight: 600; }}
QHeaderView::section:last {{ border-right: none; }}
QSlider {{ background: {t['side']}; min-height: 24px; }}
QSlider::groove:horizontal {{ height: 4px; background: {t['border']}; border-radius: 2px; margin: 0 12px; }}
QSlider::sub-page:horizontal {{ background: {t['accent']}; border-radius: 2px; margin: 0 12px; }}
QSlider::handle:horizontal {{ background: {t['accent']}; width: 16px; height: 16px; margin: -6px -2px;
    border-radius: 8px; }}
QStatusBar {{ background: {t['side']}; color: {t['muted']}; border-top: 1px solid {t['border']}; }}
QProgressBar {{ background: {t['surface2']}; border: none; border-radius: 4px; text-align: center; }}
QProgressBar::chunk {{ border-radius: 4px; background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
    stop:0 {t['accent']}, stop:1 {t['accent2']}); }}
QToolTip {{ background: {t['surface2']}; color: {t['text']}; border: 1px solid {t['border']}; padding: 6px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {t['border']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {t['muted']}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {t['border']}; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
"""
    if t.get("nacre"):
        qss += f"""
QToolBar, QMenuBar {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #f3effa, stop:0.5 #e9eef8,
    stop:0.8 #f1eaf3, stop:1 #ebe8f5); }}
QListWidget, QDockWidget::title {{ background: qlineargradient(x1:0,y1:0,x2:0.4,y2:1, stop:0 #f3effa,
    stop:0.45 #e9eef8, stop:0.8 #f1eaf3, stop:1 #ebe8f5); }}
QPushButton:default {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #2f3a78,
    stop:0.55 {t['accent']}, stop:1 {t['accent2']}); }}
QProgressBar::chunk {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {t['accent']},
    stop:0.5 #6d8fd0, stop:1 {t['accent2']}); }}
"""
    return qss
