"""MR Viewer - prohlížeč DICOM snímků magnetické rezonance (GE a další)."""
import os
import sys
from collections import OrderedDict

try:
    from . import bootstrap
except ImportError:  # spuštění jako skript
    import bootstrap
bootstrap.ensure()

import numpy as np
import pydicom
from PyQt6.QtCore import Qt, QMarginsF, QRectF, QSettings
from PyQt6.QtGui import (QAction, QActionGroup, QColor, QFont, QIcon, QImage, QKeySequence,
                         QPageLayout, QPageSize, QPainter, QPalette, QPdfWriter, QPen, QPixmap,
                         QTransform)
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                             QDockWidget, QFileDialog, QFormLayout, QGraphicsScene,
                             QGraphicsView, QHeaderView, QLabel, QLineEdit, QListWidget,
                             QMainWindow, QMessageBox, QProgressDialog, QSlider, QTreeWidget,
                             QTreeWidgetItem, QVBoxLayout, QWidget, QToolBar)

__version__ = "1.2.0"
APP_ID = "mrviewer"
APP_NAME = "MR Viewer"
HERE = os.path.dirname(os.path.abspath(__file__))

try:
    from . import formats
except ImportError:  # spuštění jako skript
    import formats

MODALITIES = {
    "MR": "Magnetická rezonance (MR)", "CT": "Výpočetní tomografie (CT)",
    "CR": "Rentgen (RTG)", "DX": "Rentgen (RTG)", "DR": "Rentgen (RTG)",
    "MG": "Mamografie", "US": "Ultrazvuk", "XA": "Angiografie", "RF": "Skiaskopie",
    "NM": "Nukleární medicína", "PT": "PET", "OT": "Jiné vyšetření", "SC": "Snímek",
}


def resource(name):
    return os.path.join(HERE, "resources", name)


def first_float(v, default=None):
    try:
        if isinstance(v, (list, tuple, pydicom.multival.MultiValue)):
            v = v[0]
        return float(v)
    except Exception:
        return default


class Slice:
    __slots__ = ("path", "frame", "meta", "order", "vol", "plane", "data", "rgb", "aspect")

    def __init__(self, path, frame, meta, vol=None, plane=None, data=None, rgb=False, aspect=None):
        self.path, self.frame, self.meta = path, frame, meta
        self.vol, self.plane, self.data, self.rgb, self.aspect = vol, plane, data, rgb, aspect
        self.order = 0.0


class SimpleMeta:
    """Metadata pro ne-DICOM soubory (chybějící atributy se chovají jako u pydicom)."""

    def __init__(self, **kw):
        self.__dict__.update(kw)


def dicom_aspect(m):
    try:
        r, c = [float(x) for x in m.PixelSpacing]
        return (c, r)
    except Exception:
        return None


def nice_date(d):
    d = str(d or "")
    if len(d) == 8 and d.isdigit():
        return f"{int(d[6:])}. {int(d[4:6])}. {d[:4]}"
    return d


def slice_order(meta, fallback):
    try:
        ipp = np.array([float(x) for x in meta.ImagePositionPatient])
        iop = np.array([float(x) for x in meta.ImageOrientationPatient])
        normal = np.cross(iop[:3], iop[3:])
        return float(np.dot(ipp, normal))
    except Exception:
        try:
            return float(meta.InstanceNumber)
        except Exception:
            return float(fallback)


class ImageView(QGraphicsView):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.setScene(QGraphicsScene(self))
        self.pix = self.scene().addPixmap(QPixmap())
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setBackgroundBrush(QColor(0, 0, 0))  # obraz vždy na černém
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.last = None

    def wheelEvent(self, e):
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            f = 1.15 if e.angleDelta().y() > 0 else 1 / 1.15
            self.scale(f, f)
            self.viewport().update()
        else:
            self.owner.step(-1 if e.angleDelta().y() > 0 else 1)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.RightButton:
            self.last = e.position()
            self.setCursor(Qt.CursorShape.SizeAllCursor)
        elif e.button() in (Qt.MouseButton.MiddleButton, Qt.MouseButton.LeftButton):
            self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
            super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self.last is not None and e.buttons() & Qt.MouseButton.RightButton:
            d = e.position() - self.last
            self.last = e.position()
            self.owner.adjust_window(d.x(), d.y())
        else:
            super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self.last = None
        self.unsetCursor()
        super().mouseReleaseEvent(e)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)

    def mouseDoubleClickEvent(self, e):
        self.owner.fit()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.owner.auto_fit:
            self.owner.fit()

    def paintEvent(self, e):
        if not self.owner.cur:
            self.paint_empty()
            return
        super().paintEvent(e)
        self.owner.paint_overlay(self.viewport())

    def paint_empty(self):
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.viewport().rect()
        p.fillRect(rect, QColor(CURRENT["bg"]))
        box = QRectF(rect).adjusted(48, 48, -48, -48)
        p.setPen(QPen(QColor(CURRENT["border"]), 2, Qt.PenStyle.DashLine))
        p.setBrush(QColor(CURRENT["card"]))
        p.drawRoundedRect(box, 18, 18)
        icon = QPixmap(resource("icon.png"))
        y = box.center().y() - 70
        if not icon.isNull():
            icon = icon.scaled(72, 72, Qt.AspectRatioMode.KeepAspectRatio,
                               Qt.TransformationMode.SmoothTransformation)
            p.drawPixmap(int(box.center().x() - 36), int(y - 40), icon)
        p.setPen(QColor(CURRENT["text"]))
        p.setFont(QFont("Sans", 16, QFont.Weight.DemiBold))
        p.drawText(QRectF(box.x(), y + 50, box.width(), 36), Qt.AlignmentFlag.AlignCenter,
                   "Přetáhněte sem složku nebo soubory")
        p.setPen(QColor(CURRENT["muted"]))
        p.setFont(QFont("Sans", 10))
        p.drawText(QRectF(box.x(), y + 90, box.width(), 60), Qt.AlignmentFlag.AlignCenter,
                   "DICOM, NIfTI, NRRD, MHA, Analyze, MGH, PAR/REC, PNG, JPEG, TIFF\nCtrl+Shift+O = složka   Ctrl+O = soubory   F1 = nápověda")
        p.end()


class TagsDialog(QDialog):
    def __init__(self, parent, rows):
        super().__init__(parent)
        self.setWindowTitle("Hlavičky / DICOM tagy")
        self.resize(820, 600)
        lay = QVBoxLayout(self)
        self.search = QLineEdit(placeholderText="Hledat (tag, název, hodnota)...")
        self.tree = QTreeWidget()
        self.tree.setColumnCount(4)
        self.tree.setHeaderLabels(["Tag", "Název", "VR", "Hodnota"])
        self.tree.setAlternatingRowColors(True)
        self.tree.setRootIsDecorated(False)
        self.tree.header().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        lay.addWidget(self.search)
        lay.addWidget(self.tree)
        for row in rows:
            self.tree.addTopLevelItem(QTreeWidgetItem([str(c) for c in row]))
        self.search.textChanged.connect(self.filter)

    def filter(self, text):
        t = text.lower()
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            it.setHidden(bool(t) and not any(t in it.text(c).lower() for c in range(4)))


class PdfDialog(QDialog):
    def __init__(self, parent, n, anonymize):
        super().__init__(parent)
        self.setWindowTitle("Export do PDF")
        form = QFormLayout(self)
        self.scope = QComboBox()
        self.scope.addItems(["Aktuální řez", f"Celá série ({n} řezů)"])
        if n < 2:
            self.scope.setEnabled(False)
        self.grid = QComboBox()
        self.grid.addItems(["1 řez na stránku", "4 řezy (2 x 2)", "9 řezů (3 x 3)",
                            "16 řezů (4 x 4)"])
        self.anon = QCheckBox("Anonymizovat (bez jména a ID pacienta)")
        self.anon.setChecked(anonymize)
        form.addRow("Rozsah:", self.scope)
        form.addRow("Rozložení:", self.grid)
        form.addRow("", self.anon)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                              QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        form.addRow(bb)


class Viewer(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings("MRViewer", "MRViewer")
        self.theme_mode = self.settings.value("theme", "system")
        self.theme_actions = {}
        self.setWindowTitle(APP_NAME)
        self.resize(1280, 860)
        if os.path.exists(resource("icon.png")):
            self.setWindowIcon(QIcon(resource("icon.png")))
        self.series = []
        self.cur = []
        self.idx = 0
        self.wc = self.ww = None
        self.invert = False
        self.auto_fit = True
        self.show_overlay = True
        self.anonymize = self.settings.value("anonymize", False, type=bool)
        self.lay_mode = self.settings.value("lay", False, type=bool)
        self.plane = "axial"
        self.plane_actions = {}
        self.cache = OrderedDict()
        self._qimg = None

        central = QWidget()
        lay = QVBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.view = ImageView(self)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setEnabled(False)
        self.slider.valueChanged.connect(self.goto)
        lay.addWidget(self.view, 1)
        lay.addWidget(self.slider)
        self.setCentralWidget(central)

        self.series_list = QListWidget()
        self.series_list.currentRowChanged.connect(self.set_series)
        dock = QDockWidget("Série", self)
        dock.setWidget(self.series_list)
        dock.setMinimumWidth(240)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)
        self.dock = dock

        self.info = QLabel("Otevři složku nebo přetáhni soubory do okna.")
        self.statusBar().addWidget(self.info)
        self.build_menu()
        self.setAcceptDrops(True)

    # ---------- menu ----------
    def act(self, text, slot, shortcut=None, checkable=False, checked=False):
        a = QAction(text, self)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        a.setCheckable(checkable)
        if checkable:
            a.setChecked(checked)
            a.toggled.connect(slot)
        else:
            a.triggered.connect(lambda _=False: slot())
        return a

    def build_menu(self):
        mb = self.menuBar()
        f = mb.addMenu("&Soubor")
        a_files = self.act("Otevřít soubor(y)...", self.open_files, "Ctrl+O")
        a_dir = self.act("Otevřít složku...", self.open_dir, "Ctrl+Shift+O")
        a_png = self.act("Uložit řez jako PNG...", self.save_png, "Ctrl+S")
        a_pdf = self.act("Exportovat do PDF...", self.export_pdf, "Ctrl+P")
        a_quit = self.act("Konec", self.close, "Ctrl+Q")
        f.addActions([a_files, a_dir])
        f.addSeparator()
        f.addActions([a_png, a_pdf])
        f.addSeparator()
        f.addAction(a_quit)

        v = mb.addMenu("&Zobrazení")
        a_fit = self.act("Přizpůsobit oknu", self.fit, "F")
        a_100 = self.act("Skutečná velikost (100 %)", self.actual_size, "1")
        a_zin = self.act("Přiblížit", lambda: self.zoom(1.25), "+")
        a_zout = self.act("Oddálit", lambda: self.zoom(0.8), "-")
        a_inv = self.act("Invertovat", self.toggle_invert, "I", True, False)
        a_ovl = self.act("Informace přes obraz", self.toggle_overlay, "H", True, True)
        a_anon = self.act("Skrýt jméno pacienta", self.toggle_anon, "Ctrl+H", True, self.anonymize)
        a_lay = self.act("Zjednodušený režim (pro laiky)", self.toggle_lay, "Ctrl+M", True, self.lay_mode)
        a_full = self.act("Celá obrazovka", self.toggle_fullscreen, "F11")
        tm = v.addMenu("Motiv")
        grp = QActionGroup(self)
        grp.setExclusive(True)
        for label, key in (("Podle systému", "system"), ("Světlý", "light"), ("Tmavý", "dark")):
            ta = QAction(label, self, checkable=True)
            ta.setChecked(self.theme_mode == key)
            ta.triggered.connect(lambda _=False, k=key: self.set_theme(k))
            grp.addAction(ta)
            tm.addAction(ta)
            self.theme_actions[key] = ta
        a_theme = self.act("Přepnout světlý/tmavý", self.toggle_theme, "Ctrl+L")
        a_dock = self.dock.toggleViewAction()
        a_dock.setText("Panel sérií")
        self.a_inv = a_inv
        v.addActions([a_fit, a_100, a_zin, a_zout])
        v.addSeparator()
        v.addActions([a_lay, a_inv, a_ovl, a_anon, a_dock, a_theme, a_full])

        pm = mb.addMenu("&Rovina")
        pgrp = QActionGroup(self)
        pgrp.setExclusive(True)
        for label, key, sc in (("Axiální (příčná)", "axial", "Ctrl+1"),
                               ("Koronální (čelní)", "coronal", "Ctrl+2"),
                               ("Sagitální (boční)", "sagittal", "Ctrl+3")):
            pa = QAction(label, self, checkable=True)
            pa.setShortcut(QKeySequence(sc))
            pa.setChecked(key == self.plane)
            pa.setEnabled(False)
            pa.triggered.connect(lambda _=False, k=key: self.set_plane(k))
            pgrp.addAction(pa)
            pm.addAction(pa)
            self.plane_actions[key] = pa
        pm.addSeparator()
        hint = pm.addAction("Roviny jsou dostupné u 3D objemů (NIfTI, NRRD, MHA...)")
        hint.setEnabled(False)

        w = mb.addMenu("&Okno/jas")
        w.addAction(self.act("Z DICOM (výchozí)", self.reset_window, "R"))
        w.addAction(self.act("Min - Max", lambda: self.preset(0, 100), "2"))
        w.addAction(self.act("Percentil 1-99", lambda: self.preset(1, 99), "3"))
        w.addAction(self.act("Percentil 5-95 (kontrastní)", lambda: self.preset(5, 95), "4"))

        n = mb.addMenu("&Nástroje")
        n.addAction(self.act("DICOM tagy...", self.show_tags, "Ctrl+T"))
        h = mb.addMenu("&Nápověda")
        h.addAction(self.act("Ovládání", self.show_help, "F1"))
        h.addAction(self.act("O programu", self.show_about))

        tb = QToolBar("Nástroje")
        tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.addToolBar(tb)
        for a in (a_dir, a_files):
            tb.addAction(a)
        tb.addSeparator()
        for a in (a_fit, a_zin, a_zout, a_inv):
            tb.addAction(a)
        tb.addSeparator()
        tb.addAction(self.act("DICOM tagy", self.show_tags))
        tb.addAction(a_png)
        tb.addAction(a_pdf)

    # ---------- načítání ----------
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.load([u.toLocalFile() for u in e.mimeData().urls()])

    def open_files(self):
        start = self.settings.value("last_dir", "")
        p, _ = QFileDialog.getOpenFileNames(self, "Otevřít DICOM", start, "Všechny soubory (*)")
        if p:
            self.settings.setValue("last_dir", os.path.dirname(p[0]))
            self.load(p)

    def open_dir(self):
        start = self.settings.value("last_dir", "")
        d = QFileDialog.getExistingDirectory(self, "Otevřít složku", start)
        if d:
            self.settings.setValue("last_dir", d)
            self.load([d])

    def load(self, paths):
        files = []
        for p in paths:
            if os.path.isdir(p):
                for r, _, fs in os.walk(p):
                    files += [os.path.join(r, f) for f in sorted(fs)]
            elif os.path.isfile(p):
                files.append(p)
        prog = QProgressDialog("Načítám snímky...", "Zrušit", 0, len(files), self)
        prog.setWindowModality(Qt.WindowModality.WindowModal)
        prog.setMinimumDuration(400)
        groups = {}
        extra, errors = [], []
        for i, f in enumerate(files):
            prog.setValue(i)
            if prog.wasCanceled():
                break
            if i % 20 == 0:
                QApplication.processEvents()
            if os.path.basename(f).upper() == "DICOMDIR":
                continue
            kind = formats.kind_of(f)
            if kind == "skip":
                continue
            if kind in ("volume", "image"):
                try:
                    extra += formats.load_nondicom(f)
                except Exception as ex:
                    errors.append(str(ex))
                continue
            try:
                ds = pydicom.dcmread(f, stop_before_pixels=True)
                if "Rows" not in ds:
                    continue
            except Exception:
                continue
            uid = str(getattr(ds, "SeriesInstanceUID", "?"))
            nf = int(getattr(ds, "NumberOfFrames", 1) or 1)
            for fr in range(nf if nf > 1 else 1):
                sl = Slice(f, fr if nf > 1 else None, ds)
                sl.aspect = dicom_aspect(ds)
                groups.setdefault(uid, []).append(sl)
        prog.setValue(len(files))
        if not groups and not extra:
            msg = "Nenalezeny žádné podporované snímky."
            if errors:
                msg += "\n\n" + "\n".join(errors[:5])
            QMessageBox.warning(self, APP_NAME, msg)
            return
        series = []
        for uid, sl in groups.items():
            for k, s in enumerate(sl):
                s.order = slice_order(s.meta, k) + (s.frame or 0) * 1e-3
            sl.sort(key=lambda s: s.order)
            m = sl[0].meta
            series.append({"uid": uid, "slices": sl,
                           "num": int(getattr(m, "SeriesNumber", 0) or 0),
                           "desc": str(getattr(m, "SeriesDescription", "") or "bez popisu")})
        series.sort(key=lambda s: s["num"])
        for k, item in enumerate(extra):
            if item["kind"] == "volume":
                vol = item["volume"]
                meta = SimpleMeta(SeriesDescription=vol.name, FormatName=vol.fmt, header_rows=vol.header,
                                  Modality="", voxel=vol.spacing[::-1])
                series.append({"uid": f"v{k}", "slices": [], "num": 1000 + k, "volume": vol,
                               "meta": meta, "desc": vol.name, "label": f"[{vol.fmt}] {vol.name}",
                               "count": vol.count("axial")})
            else:
                meta = SimpleMeta(SeriesDescription=item["name"], FormatName="Obrázek",
                                  header_rows=item["header"], Modality="")
                sl = [Slice(item["name"], n, meta, data=a, rgb=rgb) for n, (a, rgb) in enumerate(item["frames"])]
                series.append({"uid": f"i{k}", "slices": sl, "num": 1000 + k, "meta": meta,
                               "desc": item["name"], "label": f"[Obrázek] {item['name']}"})
        self.series = series
        self.cache.clear()
        self.series_list.blockSignals(True)
        self.series_list.clear()
        for s in series:
            n = s.get("count", len(s["slices"]))
            self.series_list.addItem(s.get("label") and f'{s["label"]}  ({n})' or
                                     f'{s["num"]}: {s["desc"]}  ({n})')
        self.series_list.blockSignals(False)
        self.series_list.setCurrentRow(0)
        self.set_series(0)

    def set_series(self, i):
        if not (0 <= i < len(self.series)):
            return
        sr = self.series[i]
        vol = sr.get("volume")
        if vol is not None:
            asp = vol.aspect(self.plane)
            sr["slices"] = [Slice(vol.name, k, sr["meta"], vol=vol, plane=self.plane, aspect=asp)
                            for k in range(vol.count(self.plane))]
        for a in self.plane_actions.values():
            a.setEnabled(vol is not None)
        self.cur = sr["slices"]
        self.idx = len(self.cur) // 2
        self.slider.blockSignals(True)
        self.slider.setRange(0, len(self.cur) - 1)
        self.slider.setValue(self.idx)
        self.slider.setEnabled(len(self.cur) > 1)
        self.slider.blockSignals(False)
        self.auto_fit = True
        self.reset_window()
        self.fit()

    # ---------- pixely ----------
    def decode(self, path):
        if path in self.cache:
            self.cache.move_to_end(path)
            return self.cache[path]
        ds = pydicom.dcmread(path)
        arr = ds.pixel_array
        self.cache[path] = (ds, arr)
        while len(self.cache) > 24:
            self.cache.popitem(last=False)
        return ds, arr

    def pixels(self, sl):
        if sl.vol is not None:
            return np.asarray(sl.vol.slice(sl.plane, sl.frame), dtype=np.float32), False
        if sl.data is not None:
            return sl.data.astype(np.float32), sl.rgb
        ds, arr = self.decode(sl.path)
        spp = int(getattr(ds, "SamplesPerPixel", 1) or 1)
        if spp > 1:
            a = arr[sl.frame] if sl.frame is not None else arr
            return a.astype(np.float32), True
        a = arr[sl.frame] if sl.frame is not None else arr
        a = a.astype(np.float32)
        slope = first_float(getattr(ds, "RescaleSlope", 1), 1.0) or 1.0
        icpt = first_float(getattr(ds, "RescaleIntercept", 0), 0.0)
        return a * slope + icpt, False

    def preset(self, lo_p, hi_p):
        if not self.cur:
            return
        sl = self.cur[self.idx]
        try:
            arr, rgb = (sl.vol.sample(), False) if sl.vol is not None else self.pixels(sl)
        except Exception:
            return
        if rgb:
            return
        lo, hi = np.percentile(arr, [lo_p, hi_p])
        self.wc, self.ww = (lo + hi) / 2, max(hi - lo, 1.0)
        self.show_slice()

    def reset_window(self):
        if not self.cur:
            return
        m = self.cur[self.idx].meta
        wc, ww = first_float(getattr(m, "WindowCenter", None)), first_float(getattr(m, "WindowWidth", None))
        if wc is None or ww is None or ww <= 0:
            self.preset(1, 99.5)
            return
        self.wc, self.ww = wc, ww
        self.show_slice()

    def adjust_window(self, dx, dy):
        if self.wc is None:
            return
        self.ww = max(1.0, self.ww + dx * (self.ww / 200))
        self.wc += dy * (self.ww / 200)
        self.show_slice()

    def render_slice(self, sl):
        arr, rgb = self.pixels(sl)
        if rgb:
            img8 = np.ascontiguousarray(np.clip(arr, 0, 255).astype(np.uint8)[..., :3])
            qi = QImage(img8.data, img8.shape[1], img8.shape[0], img8.shape[1] * 3,
                        QImage.Format.Format_RGB888)
            return qi.copy()
        lo, hi = self.wc - self.ww / 2, self.wc + self.ww / 2
        img8 = np.clip((arr - lo) / (hi - lo) * 255, 0, 255).astype(np.uint8)
        if getattr(sl.meta, "PhotometricInterpretation", "") == "MONOCHROME1":
            img8 = 255 - img8
        if self.invert:
            img8 = 255 - img8
        img8 = np.ascontiguousarray(img8)
        return QImage(img8.data, img8.shape[1], img8.shape[0], img8.shape[1],
                      QImage.Format.Format_Grayscale8).copy()

    def show_slice(self):
        if not self.cur:
            return
        try:
            qi = self.render_slice(self.cur[self.idx])
        except Exception as ex:
            QMessageBox.critical(
                self, "Chyba dekódování",
                f"{ex}\n\nPro komprimované snímky nainstaluj:\n"
                "pip install pylibjpeg pylibjpeg-libjpeg pylibjpeg-openjpeg python-gdcm")
            return
        self._qimg = qi
        self.view.pix.setPixmap(QPixmap.fromImage(qi))
        self.view.pix.setTransform(self.aspect_transform(self.cur[self.idx]))
        self.view.scene().setSceneRect(self.view.pix.sceneBoundingRect())
        m = self.cur[self.idx].meta
        self.info.setText(f"Řez {self.idx + 1}/{len(self.cur)}   |   {qi.width()} x {qi.height()} px"
                          f"   |   {getattr(m, 'Modality', '')}")
        self.view.viewport().update()

    # ---------- ovládání ----------
    @staticmethod
    def aspect_ratio(sl):
        a = sl.aspect
        if not a or min(a) <= 0 or abs(a[0] - a[1]) / max(a) < 0.01:
            return 1.0, 1.0
        m = min(a)
        return a[0] / m, a[1] / m

    def aspect_transform(self, sl):
        ax, ay = self.aspect_ratio(sl)
        return QTransform.fromScale(ax, ay)

    def display_size(self, sl, img):
        ax, ay = self.aspect_ratio(sl)
        return img.width() * ax, img.height() * ay

    def set_plane(self, plane):
        self.plane = plane
        if self.series and 0 <= self.series_list.currentRow() < len(self.series):
            self.set_series(self.series_list.currentRow())

    def toggle_lay(self, on):
        self.lay_mode = on
        self.settings.setValue("lay", on)
        self.view.viewport().update()

    def goto(self, i):
        if 0 <= i < len(self.cur):
            self.idx = i
            self.show_slice()

    def step(self, d):
        if self.cur:
            self.slider.setValue(min(max(self.idx + d, 0), len(self.cur) - 1))

    def fit(self):
        self.auto_fit = True
        self.view.resetTransform()
        if self.view.pix.pixmap().isNull():
            return
        self.view.fitInView(self.view.pix, Qt.AspectRatioMode.KeepAspectRatio)
        self.view.viewport().update()

    def zoom(self, f):
        self.auto_fit = False
        self.view.scale(f, f)
        self.view.viewport().update()

    def actual_size(self):
        self.auto_fit = False
        self.view.resetTransform()
        self.view.viewport().update()

    def toggle_invert(self, on):
        self.invert = on
        self.show_slice()

    def toggle_overlay(self, on):
        self.show_overlay = on
        self.view.viewport().update()

    def toggle_anon(self, on):
        self.anonymize = on
        self.settings.setValue("anonymize", on)
        self.view.viewport().update()

    def set_theme(self, mode):
        self.theme_mode = mode
        self.settings.setValue("theme", mode)
        apply_theme(QApplication.instance(), mode)
        if mode in self.theme_actions:
            self.theme_actions[mode].setChecked(True)
        self.view.viewport().update()

    def toggle_theme(self):
        self.set_theme("light" if CURRENT["name"] == "dark" else "dark")

    def bring_front(self):
        self.showNormal() if self.isMinimized() else self.show()
        self.raise_()
        self.activateWindow()

    def toggle_fullscreen(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def keyPressEvent(self, e):
        k = e.key()
        if k in (Qt.Key.Key_Up, Qt.Key.Key_Left, Qt.Key.Key_PageUp):
            self.step(-1)
        elif k in (Qt.Key.Key_Down, Qt.Key.Key_Right, Qt.Key.Key_PageDown):
            self.step(1)
        elif k == Qt.Key.Key_Home:
            self.step(-10 ** 6)
        elif k == Qt.Key.Key_End:
            self.step(10 ** 6)
        else:
            super().keyPressEvent(e)

    # ---------- overlay ----------
    def paint_overlay(self, vp):
        if not self.show_overlay or not self.cur:
            return
        m = self.cur[self.idx].meta
        g = lambda n, d="": str(getattr(m, n, d) or d)
        name = "***" if self.anonymize else g("PatientName")
        pid = "***" if self.anonymize else g("PatientID")
        zoom = self.view.transform().m11() * 100
        wcww = f"WC {round(self.wc)}  WW {round(self.ww)}" if self.wc is not None else ""
        fmt = getattr(m, "FormatName", None)
        if self.lay_mode:
            mod = MODALITIES.get(g("Modality"), g("Modality") or fmt or "")
            tl = [mod, nice_date(g("StudyDate"))]
            if not self.anonymize and name:
                tl.insert(1, name)
            tr = [g("SeriesDescription")]
            bl = [f"Řez {self.idx + 1} z {len(self.cur)}", "Listuj kolečkem myši nebo šipkami"]
            br = []
        elif fmt:
            vx = getattr(m, "voxel", None)
            tl = [fmt, g("SeriesDescription")]
            tr = [f"Voxel {vx[0]:.2f} x {vx[1]:.2f} x {vx[2]:.2f} mm" if vx else "",
                  f"Rovina: {self.plane}" if self.cur[self.idx].vol is not None else ""]
            bl = [f"Řez {self.idx + 1}/{len(self.cur)}", wcww]
            br = [f"Zoom {zoom:.0f} %"]
        else:
            tl = [name, f"ID: {pid}", g("StudyDate")]
            tr = [g("Manufacturer") + " " + g("ManufacturerModelName"), g("SeriesDescription"),
                  f"TR {g('RepetitionTime', '-')}  TE {g('EchoTime', '-')}",
                  f"{g('MagneticFieldStrength', '-')} T   Tl. {g('SliceThickness', '-')} mm"]
            bl = [f"Řez {self.idx + 1}/{len(self.cur)}", wcww]
            br = [f"Zoom {zoom:.0f} %"]
        p = QPainter(vp)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setFont(QFont("Sans", 9))
        p.setPen(QColor(255, 220, 80))
        w, h, pad = vp.width(), vp.height(), 10
        fm = p.fontMetrics()
        lh = fm.height() + 2

        def block(lines, right, bottom):
            lines = [l for l in lines if l]
            y0 = h - pad - lh * len(lines) if bottom else pad
            for i, line in enumerate(lines):
                r = QRectF(pad, y0 + i * lh, w - 2 * pad, lh)
                al = Qt.AlignmentFlag.AlignRight if right else Qt.AlignmentFlag.AlignLeft
                p.setPen(QColor(0, 0, 0))
                p.drawText(r.translated(1, 1), al, line)
                p.setPen(QColor(255, 220, 80))
                p.drawText(r, al, line)
        block(tl, False, False)
        block(tr, True, False)
        block(bl, False, True)
        block(br, True, True)
        p.end()

    # ---------- nástroje ----------
    def show_tags(self):
        if not self.cur:
            return
        sl = self.cur[self.idx]
        rows = getattr(sl.meta, "header_rows", None)
        if rows is None:
            try:
                ds = pydicom.dcmread(sl.path, stop_before_pixels=True)
            except Exception as ex:
                QMessageBox.warning(self, APP_NAME, str(ex))
                return
            rows = []
            for el in ds:
                if el.tag == 0x7FE00010:
                    continue
                try:
                    val = str(el.value)
                except Exception:
                    val = "?"
                rows.append((str(el.tag), el.name, str(el.VR), (val[:300] + "...") if len(val) > 300 else val))
        TagsDialog(self, rows).exec()

    def save_png(self):
        if not self.cur:
            return
        p, _ = QFileDialog.getSaveFileName(self, "Uložit PNG", "snimek.png", "PNG (*.png)")
        if p:
            self._qimg.save(p, "PNG")
            self.statusBar().showMessage(f"Uloženo: {p}", 5000)

    def export_pdf(self):
        if not self.cur:
            return
        n = len(self.cur)
        dlg = PdfDialog(self, n, self.anonymize)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        p, _ = QFileDialog.getSaveFileName(self, "Uložit PDF", "snimek.pdf", "PDF (*.pdf)")
        if not p:
            return
        indices = [self.idx] if dlg.scope.currentIndex() == 0 else list(range(n))
        g = dlg.grid.currentIndex() + 1
        per = g * g
        anon = dlg.anon.isChecked()
        w = QPdfWriter(p)
        w.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        w.setPageMargins(QMarginsF(10, 10, 10, 10), QPageLayout.Unit.Millimeter)
        w.setResolution(150)
        painter = QPainter(w)
        prog = QProgressDialog("Exportuji PDF...", "Zrušit", 0, len(indices), self)
        prog.setWindowModality(Qt.WindowModality.WindowModal)
        prog.setMinimumDuration(300)
        try:
            for k, i in enumerate(indices):
                prog.setValue(k)
                if prog.wasCanceled():
                    break
                if k % per == 0:
                    if k > 0:
                        w.newPage()
                    self._pdf_header(painter, self.cur[i].meta, anon, len(self.cur))
                page = painter.viewport()
                head_h = 110
                cw, ch = page.width() / g, (page.height() - head_h) / g
                cell = k % per
                cx, cy = (cell % g) * cw, head_h + (cell // g) * ch
                img = self.render_slice(self.cur[i])
                cap = 22 if g > 1 else 0
                dw, dh = self.display_size(self.cur[i], img)
                s = min((cw - 8) / dw, (ch - 8 - cap) / dh)
                tw, th = dw * s, dh * s
                r = QRectF(cx + (cw - tw) / 2, cy + 4, tw, th)
                painter.fillRect(r, QColor(0, 0, 0))
                painter.drawImage(r, img)
                if g > 1:
                    painter.setPen(QColor(0, 0, 0))
                    painter.setFont(QFont("Sans", 7))
                    painter.drawText(QRectF(cx, cy + th + 6, cw, cap),
                                     Qt.AlignmentFlag.AlignHCenter, f"Řez {i + 1}/{len(self.cur)}")
        finally:
            prog.setValue(len(indices))
            painter.end()
        self.statusBar().showMessage(f"PDF uloženo: {p}", 8000)
        QMessageBox.information(self, APP_NAME, f"PDF uloženo:\n{p}")

    def _pdf_header(self, painter, m, anon, total):
        g = lambda n, d="": str(getattr(m, n, d) or d)
        name = "(anonymizováno)" if anon else g("PatientName")
        pid = "-" if anon else g("PatientID")
        page = painter.viewport()
        painter.setPen(QColor(0, 0, 0))
        painter.setFont(QFont("Sans", 10, QFont.Weight.Bold))
        painter.drawText(QRectF(0, 0, page.width(), 40), Qt.AlignmentFlag.AlignLeft,
                         f"{APP_NAME} - {g('SeriesDescription')}")
        painter.setFont(QFont("Sans", 8))
        painter.drawText(QRectF(0, 40, page.width(), 70), Qt.AlignmentFlag.AlignLeft,
                         f"Pacient: {name}   ID: {pid}   Datum studie: {g('StudyDate')}\n"
                         f"{g('Modality')}  {g('Manufacturer')} {g('ManufacturerModelName')}   "
                         f"TR {g('RepetitionTime', '-')}  TE {g('EchoTime', '-')}   Počet řezů: {total}")

    def show_help(self):
        QMessageBox.information(self, "Ovládání", (
            "Kolečko / šipky / PgUp,PgDn: listování řezy\n"
            "Ctrl + kolečko, + / -: zoom\n"
            "Levé nebo prostřední tlačítko + tažení: posun\n"
            "Pravé tlačítko + tažení: okno/jas (vodorovně šířka, svisle střed)\n"
            "Dvojklik / F: přizpůsobit oknu     1: 100 %\n"
            "R: reset okna     2/3/4: presety okna     I: invertovat\n"
            "H: informace přes obraz     Ctrl+H: skrýt jméno\n"
            "Ctrl+1/2/3: axiální/koronální/sagitální rovina (3D objemy)\nCtrl+M: zjednodušený režim pro laiky     Ctrl+L: světlý/tmavý motiv\nCtrl+T: hlavičky a DICOM tagy     Ctrl+S: PNG     Ctrl+P: PDF     F11: celá obrazovka"))

    def show_about(self):
        QMessageBox.about(self, f"O programu {APP_NAME}", (
            f"<h3>{APP_NAME} {__version__}</h3>"
            "<p>Univerzální prohlížeč lékařských snímků: DICOM (GE a další), NIfTI, NRRD, MetaImage, Analyze, FreeSurfer MGH, MINC, Philips PAR/REC a běžné obrázky.</p>"
            "<p><b>Pouze pro prohlížení a studijní účely. "
            "Není zdravotnický prostředek a nesmí se používat k diagnostice.</b></p>"
            "<p>Python, PyQt6, pydicom, numpy. Licence MIT.</p>"))


THEMES = {
    "dark": {"bg": "#12141a", "base": "#171a23", "card": "#1b1f2a", "btn": "#232838",
             "hover": "#2b3250", "border": "#2f3650", "text": "#e6e9ef", "muted": "#8791ad",
             "accent": "#4f8cff", "view": "#07080b"},
    "light": {"bg": "#f4f6fa", "base": "#ffffff", "card": "#ffffff", "btn": "#e9edf5",
              "hover": "#dde4f2", "border": "#d3d9e6", "text": "#1b2030", "muted": "#667089",
              "accent": "#2f6fe4", "view": "#e9ecf2"},
}
CURRENT = dict(THEMES["dark"], name="dark")

STYLE = """
QMainWindow, QDialog { background: @bg@; }
QToolBar { background: @bg@; border: 0; border-bottom: 1px solid @border@; spacing: 4px; padding: 5px; }
QToolButton { padding: 6px 12px; border-radius: 8px; color: @text@; }
QToolButton:hover { background: @hover@; }
QToolButton:pressed, QToolButton:checked { background: @border@; }
QMenuBar { background: @bg@; color: @text@; }
QMenuBar::item { padding: 5px 10px; border-radius: 6px; background: transparent; }
QMenuBar::item:selected { background: @hover@; }
QMenu { background: @card@; border: 1px solid @border@; padding: 6px; }
QMenu::item { padding: 6px 26px 6px 16px; border-radius: 6px; }
QMenu::item:selected { background: @accent@; color: white; }
QMenu::separator { height: 1px; background: @border@; margin: 5px 8px; }
QDockWidget::title { background: @bg@; padding: 9px 12px; font-weight: 600; color: @muted@;
                     border-bottom: 1px solid @border@; }
QListWidget { background: @bg@; border: 0; outline: 0; }
QListWidget::item { padding: 9px 10px; margin: 2px 6px; border-radius: 8px; }
QListWidget::item:hover { background: @hover@; }
QListWidget::item:selected { background: @accent@; color: white; }
QPushButton { background: @btn@; border: 1px solid @border@; border-radius: 8px; padding: 7px 18px; }
QPushButton:hover { background: @hover@; }
QPushButton:default { background: @accent@; border: none; color: white; font-weight: 600; }
QLineEdit { background: @base@; border: 1px solid @border@; border-radius: 8px; padding: 7px 10px; }
QLineEdit:focus { border-color: @accent@; }
QTreeWidget { background: @base@; border: 1px solid @border@; border-radius: 8px;
              alternate-background-color: @bg@; }
QHeaderView::section { background: @btn@; border: 0; padding: 7px 8px; color: @muted@; font-weight: 600; }
QSlider { background: @bg@; min-height: 22px; }
QSlider::groove:horizontal { height: 4px; background: @border@; border-radius: 2px; margin: 0 12px; }
QSlider::sub-page:horizontal { background: @accent@; border-radius: 2px; margin: 0 12px; }
QSlider::handle:horizontal { background: @accent@; width: 16px; height: 16px; margin: -6px -2px; border-radius: 8px; }
QStatusBar { background: @bg@; color: @muted@; border-top: 1px solid @border@; }
QProgressBar { background: @btn@; border: none; border-radius: 3px; text-align: center; }
QProgressBar::chunk { background: @accent@; border-radius: 3px; }
QToolTip { background: @card@; color: @text@; border: 1px solid @border@; padding: 4px; }
QScrollBar:vertical { background: transparent; width: 12px; margin: 0; }
QScrollBar::handle:vertical { background: @border@; border-radius: 5px; min-height: 30px; margin: 2px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 0; }
QScrollBar::handle:horizontal { background: @border@; border-radius: 5px; min-width: 30px; margin: 2px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
"""


def system_is_dark(app):
    try:
        return app.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except Exception:
        return app.palette().color(QPalette.ColorRole.Window).lightness() < 128


def apply_theme(app, mode):
    key = mode if mode in THEMES else ("dark" if system_is_dark(app) else "light")
    t = THEMES[key]
    CURRENT.clear()
    CURRENT.update(t, name=key)
    app.setStyle("Fusion")
    c, R = QColor, QPalette.ColorRole
    pal = QPalette()
    for role, col in ((R.Window, t["bg"]), (R.WindowText, t["text"]), (R.Base, t["base"]),
                      (R.AlternateBase, t["card"]), (R.Text, t["text"]), (R.Button, t["btn"]),
                      (R.ButtonText, t["text"]), (R.ToolTipBase, t["card"]),
                      (R.ToolTipText, t["text"]), (R.Highlight, t["accent"]),
                      (R.HighlightedText, "#ffffff"), (R.PlaceholderText, t["muted"]),
                      (R.Link, t["accent"])):
        pal.setColor(role, c(col))
    for role in (R.Text, R.ButtonText, R.WindowText):
        pal.setColor(QPalette.ColorGroup.Disabled, role, c(t["muted"]))
    app.setPalette(pal)
    qss = STYLE
    for k, v in t.items():
        qss = qss.replace(f"@{k}@", v)
    app.setStyleSheet(qss)


def send_to_running(paths):
    sock = QLocalSocket()
    sock.connectToServer(APP_ID)
    if not sock.waitForConnected(300):
        return False
    sock.write((("\n".join(paths)) if paths else "SHOW").encode() + b"\n")
    sock.flush()
    sock.waitForBytesWritten(1000)
    sock.disconnectFromServer()
    return True


def start_server(win):
    QLocalServer.removeServer(APP_ID)
    srv = QLocalServer(win)

    def on_conn():
        conn = srv.nextPendingConnection()

        def read():
            lines = [l for l in bytes(conn.readAll()).decode(errors="ignore").split("\n") if l.strip()]
            win.bring_front()
            paths = [l for l in lines if l != "SHOW"]
            if paths:
                win.load(paths)
        conn.readyRead.connect(read)

    srv.newConnection.connect(on_conn)
    srv.listen(APP_ID)
    return srv


def main():
    if "--version" in sys.argv:
        print(f"{APP_NAME} {__version__}")
        return
    app = QApplication(sys.argv)
    app.setApplicationName(APP_ID)
    app.setApplicationDisplayName(APP_NAME)
    app.setDesktopFileName(APP_ID)
    args = [os.path.abspath(a) for a in sys.argv[1:] if not a.startswith("-")]
    if send_to_running(args):
        return
    apply_theme(app, QSettings("MRViewer", "MRViewer").value("theme", "system"))
    w = Viewer()
    srv = start_server(w)  # noqa: F841
    w.show()
    if args:
        w.load(args)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
