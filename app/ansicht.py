"""Vorschau für angehängte Dateien: PDF, Bilder (auch iPhone-Fotos) und Texte. Zeigt nur an und verändert nie etwas."""
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QImageReader, QKeySequence, QPixmap, QShortcut, QTransform
from PySide6.QtWidgets import QDialog, QGraphicsScene, QGraphicsView, QHBoxLayout, QPlainTextEdit, QStackedWidget, QVBoxLayout, QWidget

try:
    from PySide6.QtPdf import QPdfDocument
    from PySide6.QtPdfWidgets import QPdfView
except ImportError:                             # ältere Macs (vor macOS 14): PDFs dann nur über „Öffnen“
    QPdfDocument, QPdfView = None, QWidget

from .core import BILDENDUNGEN, HEIC, heic_lesen
from .widgets import knopf, label

TEXTE = {".txt", ".csv", ".md", ".log", ".json", ".xml", ".ini"}


def _groesse(n):
    return f"{n / 1e6:.1f} MB".replace(".", ",") if n >= 1e6 else f"{max(1, round(n / 1000))} KB"


class _Bild(QGraphicsView):
    def __init__(self, wechsel):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setFrameShape(QGraphicsView.NoFrame)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.passend, self.wechsel = True, wechsel

    def bild(self, pm):
        self.scene().clear()
        self.scene().addPixmap(pm).setTransformationMode(Qt.SmoothTransformation)
        self.scene().setSceneRect(pm.rect())
        self.einpassen()

    def einpassen(self):
        self.passend = True
        self.resetTransform()
        r = self.scene().sceneRect()
        if r.width() and (r.width() > self.viewport().width() or r.height() > self.viewport().height()):
            self.fitInView(r, Qt.KeepAspectRatio)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.passend:
            self.einpassen()

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.wechsel(1.2 if e.angleDelta().y() > 0 else 1 / 1.2)
        else:
            super().wheelEvent(e)


class _Pdf(QPdfView):
    def __init__(self, wechsel):
        super().__init__()
        self.wechsel = wechsel
        if QPdfDocument is None:
            return
        self.setFrameShape(QPdfView.NoFrame)
        self.setPageMode(QPdfView.PageMode.MultiPage)

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.wechsel(1.2 if e.angleDelta().y() > 0 else 1 / 1.2)
        else:
            super().wheelEvent(e)


class Ansicht(QWidget):
    """zeigen(pfad, name) – leer: Hinweistext"""

    def __init__(self, hinweis="Datei anklicken für eine Vorschau."):
        super().__init__()
        self.pfad, self.hinweis, self.dreh = None, hinweis, 0
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        h = QHBoxLayout()
        self.titel = label("", "cardTitle")
        h.addWidget(self.titel, 1)
        self.b_klein = knopf("−", lambda: self.zoom(1 / 1.25), tip="Kleiner (Strg + Mausrad)")
        self.b_pass = knopf("Einpassen", self.einpassen)
        self.b_gross = knopf("+", lambda: self.zoom(1.25), tip="Größer (Strg + Mausrad)")
        self.b_dreh = knopf("Drehen", self.drehen, "wiederholen", tip="Nur in der Vorschau, die Datei bleibt unverändert")
        self.b_auf = knopf("Öffnen", self.oeffnen, "ordner", tip="Mit dem üblichen Programm öffnen")
        for b in (self.b_klein, self.b_pass, self.b_gross, self.b_dreh, self.b_auf):
            b.setAutoDefault(False)
            h.addWidget(b)
        v.addLayout(h)
        self.s = QStackedWidget()
        self.leer = label("", "hint", True)
        self.leer.setAlignment(Qt.AlignCenter)
        self.bild, self.pdf, self.text = _Bild(self.zoom), _Pdf(self.zoom), QPlainTextEdit()
        self.text.setReadOnly(True)
        if QPdfDocument:
            self.doc = QPdfDocument(self)
            self.pdf.setDocument(self.doc)
        self.puffer = None
        for w in (self.leer, self.bild, self.pdf, self.text):
            self.s.addWidget(w)
        v.addWidget(self.s, 1)
        self.leeren()

    def leeren(self, text=None):
        self.pfad = None
        self.titel.setText("")
        self._nur(self.leer, text or self.hinweis)

    def _nur(self, w, text=""):
        if w is not self.pdf and self.puffer:
            self.doc.close()
            self.puffer = None
        self.leer.setText(text)
        self.s.setCurrentWidget(w)
        for b in (self.b_klein, self.b_pass, self.b_gross):
            b.setVisible(w in (self.bild, self.pdf))
        self.b_dreh.setVisible(w is self.bild)
        self.b_auf.setVisible(self.pfad is not None)

    def zeigen(self, pfad, name=None):
        p = Path(pfad)
        self.pfad, self.dreh, art = p, 0, p.suffix.lower()
        self.titel.setText(name or p.name)
        self.titel.setToolTip(name or p.name)
        try:
            if art in BILDENDUNGEN:
                b = heic_lesen(p) if art in HEIC else None
                if b is None:
                    r = QImageReader(str(p))
                    r.setAutoTransform(True)
                    r.setAllocationLimit(1024)
                    b = r.read()
                if not b.isNull():
                    self.pm = QPixmap.fromImage(b)
                    self._nur(self.bild)
                    self.bild.bild(self.pm)
                    return
            elif art == ".pdf" and QPdfDocument:                 # aus dem Speicher, damit Windows die Datei nicht sperrt
                self.doc.close()
                self.puffer = QBuffer(self)
                self.puffer.setData(QByteArray(p.read_bytes()))
                self.puffer.open(QIODevice.ReadOnly)
                self.doc.load(self.puffer)
                if self.doc.error() == QPdfDocument.Error.IncorrectPassword:
                    self._nur(self.leer, "Dieses PDF ist mit einem Passwort geschützt.\nMit „Öffnen“ kannst du es eingeben.")
                    return
                if self.doc.pageCount():
                    self._nur(self.pdf)
                    self.einpassen()
                    self.pdf.verticalScrollBar().setValue(0)
                    return
            elif art in TEXTE:
                roh = p.read_bytes()[:400_000]
                try:
                    t = roh.decode("utf-8-sig")
                except UnicodeDecodeError:
                    t = roh.decode("cp1252", "replace")
                self.text.setPlainText(t)
                self._nur(self.text)
                return
            self._nur(self.leer, f"{p.suffix[1:].upper() or 'Datei'}, {_groesse(p.stat().st_size)}\nHier gibt es keine Vorschau. „Öffnen“ zeigt die Datei im üblichen Programm.")
        except OSError:
            self.pfad = None
            self._nur(self.leer, "Diese Datei ist nicht mehr da.")

    def zoom(self, f):
        if self.s.currentWidget() is self.bild:
            z = self.bild.transform().m11() * f
            if 0.02 < z < 20:
                self.bild.passend = False
                self.bild.scale(f, f)
        elif self.s.currentWidget() is self.pdf:
            z = self.pdf.zoomFactor()
            if self.pdf.zoomMode() != QPdfView.ZoomMode.Custom and self.doc.pageCount():      # von „an Breite angepasst“ aus weiterzoomen
                z = max(0.1, (self.pdf.viewport().width() - 12) / (self.doc.pagePointSize(0).width() * self.pdf.logicalDpiX() / 72))
            self.pdf.setZoomMode(QPdfView.ZoomMode.Custom)
            self.pdf.setZoomFactor(max(0.2, min(8, z * f)))

    def einpassen(self):
        if self.s.currentWidget() is self.bild:
            self.bild.einpassen()
        else:
            self.pdf.setZoomMode(QPdfView.ZoomMode.FitToWidth)

    def drehen(self):
        self.dreh = (self.dreh + 90) % 360
        self.bild.bild(self.pm.transformed(QTransform().rotate(self.dreh)))

    def oeffnen(self):
        if self.pfad:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.pfad)))


class AnsichtDialog(QDialog):
    """Großes Vorschaufenster. dateien: [(name, pfad)]; Pfeiltasten blättern."""

    def __init__(self, parent, dateien, start=0):
        super().__init__(parent)
        self.setWindowTitle("Vorschau")
        self.dateien, self.i = dateien, start
        g = self.screen().availableGeometry()
        self.resize(min(1050, g.width() - 60), min(820, g.height() - 80))
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 14)
        self.a = Ansicht()
        v.addWidget(self.a, 1)
        h = QHBoxLayout()
        self.vor, self.nach = knopf("Vorige", lambda: self.blaettern(-1), "zurueck"), knopf("Nächste", lambda: self.blaettern(1))
        self.wo = label("", "hint")
        h.addWidget(self.vor)
        h.addWidget(self.nach)
        h.addWidget(self.wo)
        h.addStretch()
        zu = knopf("Schließen", self.accept)
        h.addWidget(zu)
        v.addLayout(h)
        for b in (self.vor, self.nach, zu):
            b.setAutoDefault(False)
        for t, fn in ((Qt.Key_Left, lambda: self.blaettern(-1)), (Qt.Key_Right, lambda: self.blaettern(1)), ("Ctrl++", lambda: self.a.zoom(1.25)), ("Ctrl+-", lambda: self.a.zoom(0.8)),
                      ("Ctrl+0", self.a.einpassen)):
            QShortcut(QKeySequence(t), self, activated=fn)
        self._zeigen()

    def blaettern(self, n):
        if 0 <= self.i + n < len(self.dateien):
            self.i += n
            self._zeigen()

    def _zeigen(self):
        n, p = self.dateien[self.i]
        self.a.zeigen(p, n)
        self.vor.setVisible(len(self.dateien) > 1)
        self.nach.setVisible(len(self.dateien) > 1)
        self.vor.setEnabled(self.i > 0)
        self.nach.setEnabled(self.i < len(self.dateien) - 1)
        self.wo.setText(f"{self.i + 1} von {len(self.dateien)}, blättern mit den Pfeiltasten" if len(self.dateien) > 1 else "")


__all__ = ["Ansicht", "AnsichtDialog"]
