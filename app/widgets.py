"""Wiederverwendbare Bausteine: Seitenkopf, Karten, Diagramme, Listen mit wählbaren Spalten, Eingabefelder, Symbolauswahl."""
import shutil
import uuid
from datetime import date
from pathlib import Path

from PySide6.QtCore import QDate, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QColorDialog, QComboBox, QDateEdit, QDialog, QDialogButtonBox,
                               QFileDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMenu, QMessageBox, QPushButton, QScrollArea, QSpinBox, QTableWidget,
                               QTableWidgetItem, QToolButton, QVBoxLayout, QWidget)

from . import icons
from . import theme as T
from .core import MON_KURZ, cent_lesen, euro, zahl_lesen

GRUEN, ROT, BLAU, GRAU, DUNKEL = "#16a34a", "#dc2626", "#2563eb", "#6b7280", "#111827"
FARBEN = ["#157D83", "#16A34A", "#65A30D", "#D97706", "#EA580C", "#DC2626", "#DB2777", "#7C3AED", "#2563EB", "#0891B2", "#92400E",
          "#374151"]


# ---------------------------------------------------------------- Aufbau
def label(text="", name=None, umbruch=False, farbe=None):
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    w.setWordWrap(umbruch)
    if umbruch:                                 # sonst bleibt der Text in Formularen schmal und wird abgeschnitten
        r = w.sizePolicy()
        r.setHorizontalPolicy(r.Policy.Expanding)
        w.setSizePolicy(r)
    if farbe:
        w.setStyleSheet(f"color:{T.c(farbe)}")
    return w


def knopf(text, fn=None, symbol=None, art=None, tip=None):
    text = text.replace("&", "&&")                # sonst macht Qt aus „&“ einen Unterstrich
    b = QPushButton(" " + text if symbol and not text.startswith(" ") else text)
    if symbol:
        b.setIcon(icons.icon(symbol, "#ffffff" if art == "primary" else "#374151", 16))
    if art:
        b.setObjectName(art)
    if tip:
        b.setToolTip(tip)
    if fn:
        b.clicked.connect(lambda *_: fn())
    return b


def neu_knopf(eintraege):
    """„+ Neu ▾“ mit Menü [(text, symbol, funktion)]; bei nur einem Eintrag direkt."""
    b = QPushButton("+ Neu ▾" if len(eintraege) > 1 else f"+ {eintraege[0][0]}")
    b.setObjectName("primary")
    if len(eintraege) == 1:
        b.clicked.connect(lambda *_: eintraege[0][2]())
        return b

    def zeigen():
        m = QMenu(b)
        for text, sym, fn in eintraege:
            m.addAction(icons.icon(sym, T.accent(), 16), text).triggered.connect(lambda _=0, f=fn: f())
        m.exec(b.mapToGlobal(b.rect().bottomLeft()))
    b.clicked.connect(zeigen)
    return b


class Seite(QWidget):
    """Grundgerüst jedes Bereichs: farbiger Balken, Titel, Untertitel, rechts Platz für Knöpfe. Unterklassen füllen self.v."""

    def __init__(self, main, key, titel, sub=""):
        super().__init__()
        self.main, self.key, self.db = main, key, main.db
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(18, 14, 18, 8)
        self.v.setSpacing(10)
        h = QHBoxLayout()
        self.balken = QFrame()
        self.balken.setFixedWidth(5)
        self.balken.setMinimumHeight(34)
        h.addWidget(self.balken)
        t = QVBoxLayout()
        t.setSpacing(0)
        self.titel = label(titel, "pageTitle")
        t.addWidget(self.titel)
        self.sub = label(sub, "pageSub", True)
        self.sub.setVisible(bool(sub))
        t.addWidget(self.sub)
        h.addSpacing(4)
        h.addLayout(t, 1)
        self.kopf = h
        self.v.addLayout(h)

    def faerben(self):
        self.balken.setStyleSheet(f"background:{self.main.nav_farbe(self.key)}; border-radius:2px")

    def refresh(self):
        pass


def karte(titel="", symbol=None):
    """(Rahmen, Layout) im Kartenstil."""
    f = QFrame()
    f.setObjectName("card")
    v = QVBoxLayout(f)
    v.setContentsMargins(16, 12, 16, 12)
    v.setSpacing(6)
    if titel:
        h = QHBoxLayout()
        if symbol:
            s = QLabel()
            s.setPixmap(icons.icon(symbol, GRAU, 16).pixmap(16, 16))
            h.addWidget(s)
        h.addWidget(label(titel.upper(), "cardTitle"))
        h.addStretch()
        v.addLayout(h)
    return f, v


class Kennzahl(QFrame):
    def __init__(self, titel):
        super().__init__()
        self.setObjectName("kpiCard")
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 10, 16, 10)
        v.setSpacing(2)
        self.t, self.w, self.s = label(titel, "kpiTitle"), label("–", "kpiValue"), label("", "pageSub")
        for x in (self.t, self.w, self.s):
            v.addWidget(x)

    def setzen(self, wert, farbe=DUNKEL, sub="", titel=None):
        self.w.setText(wert)
        self.w.setStyleSheet(f"color:{T.c(farbe)}")
        self.s.setText(sub or " ")
        if titel:
            self.t.setText(titel)


def leeren(layout):
    while layout.count():
        it = layout.takeAt(0)
        if it.widget():
            it.widget().hide()
            it.widget().deleteLater()
        elif it.layout():
            leeren(it.layout())


def rollflaeche(inhalt):
    s = QScrollArea()
    s.setWidgetResizable(True)
    s.setFrameShape(QFrame.NoFrame)
    s.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    s.setWidget(inhalt)
    return s


def fragen(parent, titel, text, ja="Löschen"):
    b = QMessageBox(QMessageBox.Question, titel, text, QMessageBox.NoButton, parent)
    j = b.addButton(ja, QMessageBox.DestructiveRole)
    b.setDefaultButton(b.addButton("Abbrechen", QMessageBox.RejectRole))
    b.exec()
    return b.clickedButton() is j


# ---------------------------------------------------------------- Diagramme
def _nett(x):
    """Runde Schrittweite für die Achse."""
    import math
    if x <= 0:
        return 1
    e = 10 ** math.floor(math.log10(x))
    return next(f * e for f in (1, 2, 2.5, 5, 10) if x <= f * e)


def nette_schritte(lo, hi):
    """Achsenwerte mit runden Abständen, die lo und hi einschließen."""
    import math
    schritt = _nett((hi - lo) / 4 or abs(hi) / 4 or 1)
    a, b = math.floor(lo / schritt), math.ceil(hi / schritt)
    b = max(b, a + 1)
    return [i * schritt for i in range(a, b + 1)]


class Diagramm(QWidget):
    """Balken je Gruppe und/oder Linien. reihen: [(name, farbe, [werte|None], 'balken'|'linie')]."""

    def __init__(self, hoehe=230):
        super().__init__()
        self.setMinimumHeight(hoehe)
        self.setMouseTracking(True)
        self.namen, self.reihen, self.fmt, self._flaechen = [], [], str, []

    def setzen(self, namen, reihen, fmt=str):
        self.namen, self.reihen, self.fmt = namen, reihen, fmt
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        f = QFont(self.font())
        f.setPixelSize(11)
        p.setFont(f)
        fm = p.fontMetrics()
        x = 0
        for n, c, _w, _a in self.reihen:                      # Legende
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T.c(c)))
            p.drawRoundedRect(QRectF(x, 3, 10, 10), 3, 3)
            p.setPen(QColor(T.d("#4b5563")))
            p.drawText(QPointF(x + 15, 12), n)
            x += 32 + fm.horizontalAdvance(n)
        werte = [w for _n, _c, ws, _a in self.reihen for w in ws if w is not None]
        self._flaechen = []
        if not werte or not any(werte):
            p.setPen(QColor(T.d("#9ca3af")))
            p.drawText(self.rect(), Qt.AlignCenter, "Noch keine Daten")
            return
        hat_balken = any(a == "balken" for *_x, a in self.reihen)
        lo, hi = min(werte), max(werte)
        if hat_balken:
            lo, hi = min(lo, 0), max(hi, 0)
        import math
        achse = nette_schritte(lo, hi)
        lo, hi = achse[0], achse[-1]
        links = max(fm.horizontalAdvance(self.fmt(a)) for a in achse) + 10
        r = QRectF(links, 26, self.width() - links - 4, self.height() - 48)

        def y(v):
            return r.bottom() - (v - lo) / (hi - lo) * r.height()
        for a in achse:
            p.setPen(QPen(QColor(T.d("#c9cdd4" if a == 0 else "#eceef2")), 1))
            p.drawLine(QPointF(r.left(), y(a)), QPointF(r.right(), y(a)))
            p.setPen(QColor(T.d("#9ca3af")))
            p.drawText(QRectF(0, y(a) - 8, links - 8, 16), Qt.AlignRight | Qt.AlignVCenter, self.fmt(a))
        n = max(len(self.namen), 1)
        breit = r.width() / n
        jeder = max(1, math.ceil(max((fm.horizontalAdvance(s) for s in self.namen), default=1) * 1.25 / breit))
        for i, s in enumerate(self.namen):
            self._flaechen.append((QRectF(r.left() + i * breit, r.top(), breit, r.height()), i))
            if i % jeder == 0:
                p.drawText(QRectF(r.left() + i * breit - 30, r.bottom() + 4, breit + 60, 16), Qt.AlignCenter, s)
        balken = [q for q in self.reihen if q[3] == "balken"]
        b = min(22, breit * 0.7 / max(len(balken), 1))
        for k, (_n, c, ws, _a) in enumerate(balken):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T.c(c)))
            for i, w in enumerate(ws):
                if w:
                    x0 = r.left() + (i + 0.5) * breit + (k - len(balken) / 2) * b
                    rr = QRectF(x0 + 1, min(y(w), y(0)), b - 2, max(2, abs(y(w) - y(0))))
                    pfad = QPainterPath()
                    pfad.addRoundedRect(rr, 3, 3)
                    p.drawPath(pfad)
        for _n, c, ws, a in self.reihen:
            if a != "linie":
                continue
            pts = [QPointF(r.left() + (i + 0.5) * breit, y(w)) for i, w in enumerate(ws) if w is not None]
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T.c(c)), 2))
            p.drawPolyline(QPolygonF(pts))
            if len(pts) < 60:
                p.setBrush(QColor(T.surface()))
                for q in pts:
                    p.drawEllipse(q, 3.5, 3.5)

    def mouseMoveEvent(self, e):
        for f, i in self._flaechen:
            if f.contains(e.position()):
                self.setToolTip(self.namen[i] + "\n" + "\n".join(f"{n}: {self.fmt(ws[i])}" for n, _c, ws, _a in self.reihen
                                                                if i < len(ws) and ws[i] is not None))
                return
        self.setToolTip("")


def jahresdiagramm(d, reihen):
    d.setzen(MON_KURZ, reihen, euro_kurz)


def euro_kurz(c):
    return euro(round(c / 100) * 100).replace(",00", "")


class Fortschritt(QWidget):
    """Zeile mit Symbol, Name, Betrag und Balken."""

    def __init__(self, name, wert, anteil, farbe, symbol=None):
        super().__init__()
        g = QGridLayout(self)
        g.setContentsMargins(0, 2, 0, 4)
        g.setVerticalSpacing(4)
        if symbol:
            s = QLabel()
            s.setPixmap(icons.icon(symbol, farbe or GRAU, 16).pixmap(16, 16))
            g.addWidget(s, 0, 0)
        g.addWidget(label(name), 0, 1)
        w = label(f"<b>{wert}</b>")
        g.addWidget(w, 0, 2, Qt.AlignRight)
        g.setColumnStretch(1, 1)
        g.addWidget(_Balken(anteil, farbe or GRAU), 1, 0, 1, 3)


class _Balken(QWidget):
    def __init__(self, anteil, farbe):
        super().__init__()
        self.a, self.f = max(0.0, min(1.0, anteil or 0)), farbe
        self.setFixedHeight(7)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T.d("#eef0f3")))
        p.drawRoundedRect(self.rect(), 3.5, 3.5)
        if self.a:
            p.setBrush(QColor(T.c(self.f)))
            p.drawRoundedRect(QRectF(0, 0, max(7, self.width() * self.a), 7), 3.5, 3.5)


# ---------------------------------------------------------------- Listen
class Zelle(QTableWidgetItem):
    def __lt__(self, o):
        a, b = self.data(Qt.UserRole + 1), o.data(Qt.UserRole + 1)
        if a is None or b is None:
            return a is None and b is not None
        try:
            return a < b
        except TypeError:
            return str(a) < str(b)


class Liste(QTableWidget):
    """Tabelle mit frei wählbaren Spalten. spalten: [(key, titel, breite)]; Rechtsklick auf die Überschrift wählt Spalten.

    fuellen(zeilen): zeilen = [(id, {key: text | (text, sortierwert) | (text, sortierwert, farbe, symbol)})]
    """
    geoeffnet = Signal(int)

    def __init__(self, config, name, spalten, menue=None, dehnen=None, versteckt=()):
        super().__init__()
        self.config, self.name, self.alle = config, name, spalten
        self.menue, self.dehnen, self.zeilen = menue, dehnen or spalten[1][0], []
        self.standard = [k for k, *_ in spalten if k not in versteckt]
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setShowGrid(False)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(36)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._rechts)
        self.cellDoubleClicked.connect(lambda z, _s: self.geoeffnet.emit(self.item(z, 0).data(Qt.UserRole)))
        h = self.horizontalHeader()
        h.setHighlightSections(False)
        h.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        h.setContextMenuPolicy(Qt.CustomContextMenu)
        h.customContextMenuRequested.connect(self._kopfmenue)
        h.setToolTip("Klick: sortieren · Rechtsklick: Spalten wählen")
        self.sortierung = (0, Qt.AscendingOrder)
        h.sortIndicatorChanged.connect(self._sortiert)
        self._baut = False
        self._spalten_bauen()

    def _sortiert(self, i, o):
        if not self._baut and i >= 0:
            self.sortierung = (i, o)

    def sichtbar(self):
        g = self.config.get(f"spalten_{self.name}")
        da = {k for k, *_ in self.alle}
        return [k for k in g if k in da] or self.standard if g else self.standard

    def _spalten_bauen(self):
        self._baut = True
        self.setSortingEnabled(False)
        info = {k: (t, b) for k, t, b in self.alle}
        self.keys = self.sichtbar()
        self.setColumnCount(len(self.keys))
        self.setHorizontalHeaderLabels([info[k][0] for k in self.keys])
        h = self.horizontalHeader()
        dehn = self.dehnen if self.dehnen in self.keys else self.keys[-1]
        for i, k in enumerate(self.keys):
            h.setSectionResizeMode(i, QHeaderView.Stretch if k == dehn else QHeaderView.Interactive)
            self.setColumnWidth(i, info[k][1])
        self._baut = False

    def sortiere(self, key, absteigend=True):
        if key in self.keys:
            self.sortierung = (self.keys.index(key), Qt.DescendingOrder if absteigend else Qt.AscendingOrder)

    def fuellen(self, zeilen):
        self.zeilen = zeilen
        self._baut = True
        merken = set(self.auswahl())
        self.setSortingEnabled(False)
        self.setRowCount(len(zeilen))
        for z, (id_, d) in enumerate(zeilen):
            for s, k in enumerate(self.keys):
                w = d.get(k, "")
                w = w if isinstance(w, tuple) else (w,)
                it = Zelle(str(w[0] if w[0] is not None else ""))
                it.setData(Qt.UserRole, id_)
                it.setData(Qt.UserRole + 1, w[1] if len(w) > 1 else str(w[0] or "").lower())
                if len(w) > 1 and isinstance(w[1], (int, float)):
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if len(w) > 2 and w[2]:
                    it.setForeground(QColor(T.c(w[2])))
                if len(w) > 3 and w[3]:
                    it.setIcon(icons.icon(w[3], w[2] or GRAU, 16))
                    it.setForeground(QColor(T.c("#374151")))
                if k in ("text", "name", "arbeit"):
                    f = it.font()
                    f.setBold(True)
                    it.setFont(f)
                self.setItem(z, s, it)
        self.setSortingEnabled(True)
        self.sortByColumn(min(self.sortierung[0], len(self.keys) - 1), self.sortierung[1])
        for z in range(self.rowCount()):
            if self.item(z, 0).data(Qt.UserRole) in merken:
                self.selectionModel().select(self.model().index(z, 0), self.selectionModel().SelectionFlag.Select
                                             | self.selectionModel().SelectionFlag.Rows)
        self._baut = False

    def auswahl(self):
        return [self.item(i.row(), 0).data(Qt.UserRole) for i in self.selectionModel().selectedRows()] if self.selectionModel() else []

    def _rechts(self, pos):
        ids = self.auswahl()
        if self.menue and ids:
            m = QMenu(self)
            self.menue(m, ids)
            if not m.isEmpty():
                m.exec(self.viewport().mapToGlobal(pos))

    def _kopfmenue(self, pos):
        m = QMenu(self)
        m.addAction("Spalten wählen und ordnen …", self.spalten_waehlen)
        m.exec(self.horizontalHeader().mapToGlobal(pos))

    def spalten_waehlen(self):
        neu = OrdnenDialog.fragen(self, "Spalten wählen", [(k, t or k) for k, t, _b in self.alle], self.keys, self.standard)
        if neu is not None:
            alt = self.keys[min(self.sortierung[0], len(self.keys) - 1)]
            self.config.set(f"spalten_{self.name}", neu)
            self._spalten_bauen()
            self.sortiere(alt, self.sortierung[1] == Qt.DescendingOrder)
            self.fuellen(self.zeilen)


# ---------------------------------------------------------------- Eingabefelder
WAEHRUNGEN = {"EUR": "€", "CZK": "Kč", "CHF": "CHF", "HUF": "Ft", "PLN": "zł", "USD": "$", "GBP": "£", "DKK": "dkr", "NOK": "nkr", "SEK": "skr"}


def geld(cent, waehrung="EUR"):
    return euro(cent).replace("€", WAEHRUNGEN.get(waehrung, waehrung))


class GeldFeld(QLineEdit):
    def __init__(self, cent=None, platz="0,00 €", waehrung="EUR"):
        self.waehrung = waehrung
        super().__init__("" if cent is None else geld(cent, waehrung))
        self.setPlaceholderText(platz)
        self.editingFinished.connect(lambda: self.setzen(self.cent()) if self.cent() is not None else None)

    def setzen(self, cent, waehrung=None):
        self.waehrung = waehrung or self.waehrung
        self.setText("" if cent is None else geld(cent, self.waehrung))

    def cent(self):
        return cent_lesen(self.text())


class ZahlFeld(QLineEdit):
    def __init__(self, wert=None, platz="", stellen=0):
        from .core import zahl
        super().__init__("" if wert is None else zahl(wert, stellen))
        self.setPlaceholderText(platz)

    def wert(self):
        return zahl_lesen(self.text())

    def ganz(self):
        w = self.wert()
        return None if w is None else round(w)


class DatumFeld(QWidget):
    """Datum mit Kalender; auf Wunsch mit „ohne Datum“."""
    geaendert = Signal()

    def __init__(self, iso=None, optional=False, neu=True, text="kein Datum"):
        super().__init__()
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        self.d = QDateEdit(QDate.fromString(iso, "yyyy-MM-dd") if iso else QDate.currentDate())
        self.d.setDisplayFormat("dd.MM.yyyy")
        self.d.setCalendarPopup(True)
        h.addWidget(self.d, 1)
        self.ohne = QCheckBox(text)
        self.ohne.setVisible(optional)
        self.ohne.setChecked(optional and not iso and not neu)
        self.ohne.toggled.connect(lambda an: self.d.setEnabled(not an))
        self.d.setEnabled(not self.ohne.isChecked())
        h.addWidget(self.ohne)
        self.d.dateChanged.connect(lambda _: self.geaendert.emit())
        self.ohne.toggled.connect(lambda _: self.geaendert.emit())

    def iso(self):
        return None if self.ohne.isChecked() else self.d.date().toString("yyyy-MM-dd")


class KursFeld(QWidget):
    """„1 € = [24,35] CZK“ mit Knopf für den Tageskurs. tag() liefert das Datum, für das der Kurs gelten soll."""
    geaendert = Signal()

    def __init__(self, tag, kurs=None, waehrung="CZK"):
        super().__init__()
        self.tag, self.waehrung = tag, waehrung
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(4)
        h = QHBoxLayout()
        self.k = ZahlFeld(kurs, "Kurs", 4)
        self.l_w = label(waehrung)
        self.b = knopf("Tageskurs holen", self.holen, "wiederholen")
        self.b.setAutoDefault(False)
        h.addWidget(label("1 € ="))
        h.addWidget(self.k, 1)
        h.addWidget(self.l_w)
        h.addWidget(self.b)
        v.addLayout(h)
        self.info = label("", "hint", True)
        self.info.hide()
        v.addWidget(self.info)
        self.k.textChanged.connect(lambda _: self.geaendert.emit())

    def setze_waehrung(self, w):
        if w != self.waehrung:
            self.k.clear()
            self.info.hide()
        self.waehrung = w
        self.l_w.setText(w)

    def wert(self):
        k = self.k.wert()
        return k if k and k > 0 else None

    def holen(self):
        from . import kurse
        w, tag = self.waehrung, self.tag() or date.today().isoformat()
        self.b.setEnabled(False)

        def da(x):
            self.b.setEnabled(True)
            if w == self.waehrung:
                self.k.setText(f"{x[0]:.4f}".replace(".", ","))
                self._info(f"Kurs der EZB vom {x[1][8:]}.{x[1][5:7]}. Deine Bank rechnet meist etwas schlechter, der Euro-Betrag lässt sich ändern.")

        def panne(_t):
            self.b.setEnabled(True)
            self._info("Der Kurs ist gerade nicht erreichbar. Du kannst ihn von Hand eintragen.")
        kurse.im_hintergrund(self, lambda: kurse.tageskurs(w, tag), da, panne)

    def _info(self, t):
        self.info.setText(t)
        self.info.show()


class RhythmusFeld(QWidget):
    """„alle [n] [Tage|Wochen|Monate|Jahre]“, dazu die üblichen Rhythmen zum Anklicken."""
    geaendert = Signal()
    UEBLICH = [("monatlich", 1, "monat"), ("alle 2 Wochen", 2, "woche"), ("vierteljährlich", 3, "monat"), ("halbjährlich", 6, "monat"), ("jährlich", 1, "jahr")]

    def __init__(self, n=1, einheit="monat"):
        super().__init__()
        from .core import EINHEITEN
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        self.wahl = QComboBox()
        for t, a, e in self.UEBLICH:
            self.wahl.addItem(t, f"{a} {e}")
        self.wahl.addItem("anderer Rhythmus …", None)
        self.n = QSpinBox()
        self.n.setRange(1, 999)
        self.n.setPrefix("alle ")
        self.e = QComboBox()
        for k, (_ein, viele) in EINHEITEN.items():
            self.e.addItem(viele, k)
        for w, x in ((self.wahl, 2), (self.n, 1), (self.e, 1)):
            h.addWidget(w, x)
        self.setzen(n, einheit)
        self.wahl.currentIndexChanged.connect(self._gewaehlt)
        self.n.valueChanged.connect(lambda _: self.geaendert.emit())
        self.e.currentIndexChanged.connect(lambda _: self.geaendert.emit())

    def setzen(self, n, einheit):
        if (n, einheit) == (12, "monat"):
            n, einheit = 1, "jahr"
        self.n.setValue(n)
        self.e.setCurrentIndex(self.e.findData(einheit))
        i = self.wahl.findData(f"{n} {einheit}")
        self.wahl.setCurrentIndex(i if i >= 0 else self.wahl.count() - 1)
        self._sicht()

    def _sicht(self):
        frei = self.wahl.currentData() is None
        self.n.setVisible(frei)
        self.e.setVisible(frei)

    def _gewaehlt(self, _):
        if self.wahl.currentData():
            n, e = self.wahl.currentData().split()
            self.n.setValue(int(n))
            self.e.setCurrentIndex(self.e.findData(e))
        self._sicht()
        self.geaendert.emit()

    def wert(self):
        return dict(rhythmus=self.n.value(), einheit=self.e.currentData())


class MitzahlerFeld(QWidget):
    """Wer zahlt mit? Zeilen aus Name und Betrag. mit_zeitraum: Betrag darf pro Zahlung, Monat oder Jahr angegeben werden."""
    geaendert = Signal()

    def __init__(self, db, zeilen=(), mit_zeitraum=False):
        super().__init__()
        self.db, self.mit_zeitraum, self.zeilen = db, mit_zeitraum, []
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(0, 0, 0, 0)
        self.v.setSpacing(6)
        self.b = knopf("Person hinzufügen", lambda: self.dazu(), "plus")
        self.v.addWidget(self.b, 0, Qt.AlignLeft)
        for n, b in zeilen:
            self.dazu(n, b, False)

    def dazu(self, name="", betrag=None, fokus=True):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        n = QComboBox()
        n.setEditable(True)
        n.addItems([r["name"] for r in self.db.all("SELECT name FROM personen ORDER BY name COLLATE NOCASE")])
        n.setCurrentText(name)
        n.lineEdit().setPlaceholderText("Name")
        g = GeldFeld(betrag)
        z = QComboBox()
        for t, k in (("pro Zahlung", None), ("pro Monat", 12), ("pro Jahr", 1)):
            z.addItem(t, k)
        z.setVisible(self.mit_zeitraum)
        x = QToolButton()
        x.setObjectName("iconBtn")
        x.setIcon(icons.icon("papierkorb", GRAU, 16))
        x.setToolTip("Person entfernen")
        for a, s in ((n, 3), (g, 2), (z, 2), (x, 0)):
            h.addWidget(a, s)
        zeile = (w, n, g, z)
        self.zeilen.append(zeile)
        self.v.insertWidget(self.v.count() - 1, w)

        def weg():
            self.zeilen.remove(zeile)
            w.hide()
            w.deleteLater()
            self.geaendert.emit()
        x.clicked.connect(lambda *_: weg())
        n.currentTextChanged.connect(lambda _: self.geaendert.emit())
        g.textChanged.connect(lambda _: self.geaendert.emit())
        z.currentIndexChanged.connect(lambda _: self.geaendert.emit())
        if fokus:
            n.setFocus()
            self.geaendert.emit()

    def wert(self, mal_im_jahr=None):
        """[(name, cent pro Zahlung)]; leere Zeilen zählen nicht. ValueError bei halben Angaben."""
        out = {}
        for _w, n, g, z in self.zeilen:
            name, c = n.currentText().strip(), g.cent()
            if not name and not c:
                continue
            if not name or not c or c < 0:
                raise ValueError("Bei „Wer zahlt mit?“ fehlt ein Name oder ein Betrag.")
            if z.currentData() and mal_im_jahr:
                c = round(c * z.currentData() / mal_im_jahr)
            if name.lower() in (x.lower() for x in out):
                raise ValueError(f"„{name}“ steht zweimal bei „Wer zahlt mit?“.")
            out[name] = c
        return list(out.items())

    def summe(self, mal_im_jahr=None):
        try:
            return sum(c for _n, c in self.wert(mal_im_jahr))
        except ValueError:
            return 0


def auswahl(eintraege, wert=None, leer=None):
    """Dropdown aus [(id, name, symbol, farbe)]."""
    c = QComboBox()
    if leer is not None:
        c.addItem(leer, None)
    for i, n, s, f in eintraege:
        if s:
            c.addItem(icons.icon(s, f or GRAU, 16), n, i)
        else:
            c.addItem(n, i)
    c.setCurrentIndex(max(0, c.findData(wert)))
    c.setMaxVisibleItems(16)
    return c


def liste_aus(db, tabelle, wert=None, wo="1=1", args=()):
    """Einträge für auswahl(): nicht archivierte plus der gerade verwendete."""
    return [(r["id"], r["name"], r["symbol"], r["farbe"]) for r in db.all(
        f"SELECT * FROM {tabelle} WHERE (archiv=0 OR id IS ?) AND {wo} ORDER BY name COLLATE NOCASE", (wert, *args))]


class Dlg(QDialog):
    """Grundgerüst aller Eingabefenster. Unterklassen: self.form füllen, speichern() → Fehlertext oder None."""

    def __init__(self, parent, titel, symbol=None, farbe=None, breite=520):
        super().__init__(parent)
        self.setWindowTitle(titel)
        self.setMinimumWidth(breite)
        self.aussen = QVBoxLayout(self)
        self.aussen.setContentsMargins(20, 16, 20, 16)
        self.aussen.setSpacing(12)
        h = QHBoxLayout()
        if symbol:
            s = QLabel()
            s.setPixmap(icons.icon(symbol, farbe or T.accent(), 26).pixmap(26, 26))
            h.addWidget(s)
        h.addWidget(label(titel, "dlgTitle"))
        h.addStretch()
        self.kopf = h
        self.aussen.addLayout(h)
        self.form = QFormLayout()
        self.form.setHorizontalSpacing(16)
        self.form.setVerticalSpacing(10)
        self.form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        self.aussen.addLayout(self.form)
        self.fehler = label("", "warnBox", True)
        self.fehler.hide()

    def fertig(self, ok="Speichern"):
        self.aussen.addWidget(self.fehler)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        b = bb.button(QDialogButtonBox.Save)
        b.setText(ok)
        b.setObjectName("primary")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        self.aussen.addWidget(bb)

    # Passt das Fenster nicht auf den Bildschirm, wird das Formular scrollbar und die Knöpfe bleiben sichtbar
    rolle = None

    def showEvent(self, e):
        super().showEvent(e)
        self._einpassen()

    def adjustSize(self):
        super().adjustSize()
        self._einpassen()

    def _einpassen(self):
        if not self.isVisible():
            return
        platz = self.screen().availableGeometry().height() - 60
        if self.rolle is None:
            if self.layout().sizeHint().height() <= platz or not self.form.rowCount():
                return
            aktiv = self.focusWidget()
            i = next(i for i in range(self.aussen.count()) if self.aussen.itemAt(i).layout() is self.form)
            self.aussen.takeAt(i)
            self.form.setParent(None)
            w = QWidget()
            w.setLayout(self.form)
            self.form.setContentsMargins(0, 0, 12, 0)
            self.rolle = rollflaeche(w)
            self.aussen.insertWidget(i, self.rolle, 1)
            if aktiv:
                aktiv.setFocus()
        rest = self.layout().sizeHint().height() - self.rolle.sizeHint().height()
        self.resize(max(self.width(), self.minimumWidth() + 14), min(platz, rest + self.form.sizeHint().height() + 4))
        g = self.screen().availableGeometry()
        if self.frameGeometry().bottom() > g.bottom() or self.y() < g.top():
            self.move(self.x(), g.top() + 30)

    def _ok(self):
        f = self.speichern()
        if f:
            self.fehler.setText(f)
            self.fehler.show()
        else:
            self.accept()

    def speichern(self):
        return None


class OrdnenDialog(Dlg):
    """Einträge anhaken und in die gewünschte Reihenfolge ziehen."""

    def __init__(self, parent, titel, alle, an, standard, pflicht=()):
        super().__init__(parent, titel, "spalten", breite=380)
        self.alle, self.standard, self.pflicht = alle, standard, pflicht
        self.aussen.addWidget(label("Anhaken, was sichtbar sein soll. Zum Ordnen ziehen.", "hint", True))
        self.l = QListWidget()
        self.l.setDragDropMode(QAbstractItemView.InternalMove)
        self.l.setMinimumHeight(320)
        self.aussen.addWidget(self.l)
        self._fuellen(an)
        self.aussen.addWidget(knopf("Standard wiederherstellen", lambda: self._fuellen(self.standard)))
        self.fertig("Übernehmen")

    def _fuellen(self, an):
        self.l.clear()
        namen = dict(self.alle)
        for k in list(an) + [k for k, _t in self.alle if k not in an]:
            it = QListWidgetItem(namen[k])
            it.setData(Qt.UserRole, k)
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDragEnabled
                        | (Qt.NoItemFlags if k in self.pflicht else Qt.ItemIsUserCheckable))
            it.setCheckState(Qt.Checked if k in an else Qt.Unchecked)
            self.l.addItem(it)

    def ergebnis(self):
        return [self.l.item(i).data(Qt.UserRole) for i in range(self.l.count()) if self.l.item(i).checkState() == Qt.Checked]

    def speichern(self):
        return None if self.ergebnis() else "Mindestens ein Eintrag muss sichtbar bleiben."

    @classmethod
    def fragen(cls, parent, titel, alle, an, standard, pflicht=()):
        d = cls(parent, titel, alle, an, standard, pflicht)
        return d.ergebnis() if d.exec() else None


# ---------------------------------------------------------------- Symbol und Farbe
class SymbolFeld(QWidget):
    """Symbol + Farbe wählen: aus der Sammlung (mit Suche) oder als eigenes Bild."""

    def __init__(self, db, symbol, farbe):
        super().__init__()
        self.db, self.symbol, self.farbe = db, symbol or "tag", farbe or FARBEN[0]
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        self.b = knopf("  Symbol und Farbe wählen …", self.waehlen)
        self.b.setIconSize(QSize(20, 20))
        h.addWidget(self.b, 1)
        self._zeigen()

    def _zeigen(self):
        self.b.setIcon(icons.icon(self.symbol, self.farbe, 20))

    def waehlen(self):
        d = SymbolDialog(self, self.db, self.symbol, self.farbe)
        if d.exec():
            self.symbol, self.farbe = d.symbol, d.farbe
            self._zeigen()


class SymbolDialog(Dlg):
    def __init__(self, parent, db, symbol, farbe):
        super().__init__(parent, "Symbol und Farbe", "pinsel", breite=560)
        self.db, self.symbol, self.farbe = db, symbol, farbe
        r = QHBoxLayout()
        self.such = QLineEdit()
        self.such.setPlaceholderText("Symbol suchen, z. B. auto, haus, schild …")
        icons.search_icon(self.such)
        self.such.textChanged.connect(self._fuellen)
        r.addWidget(self.such, 1)
        r.addWidget(knopf("Eigenes Bild …", self._eigenes, "bild", tip="PNG, JPG oder SVG"))
        self.aussen.addLayout(r)
        self.l = QListWidget()
        self.l.setViewMode(QListWidget.IconMode)
        self.l.setResizeMode(QListWidget.Adjust)
        self.l.setMovement(QListWidget.Static)
        self.l.setIconSize(QSize(26, 26))
        self.l.setGridSize(QSize(48, 48))
        self.l.setMinimumHeight(290)
        self.l.currentItemChanged.connect(lambda it, _a: it and setattr(self, "symbol", it.data(Qt.UserRole)))
        self.aussen.addWidget(self.l)
        f = QHBoxLayout()
        for c in FARBEN:
            b = QToolButton()
            b.setObjectName("iconBtn")
            b.setIcon(farbpunkt(c))
            b.setIconSize(QSize(22, 22))
            b.clicked.connect(lambda _=0, c=c: self._farbe(c))
            f.addWidget(b)
        f.addStretch()
        self.aussen.addLayout(f)
        f = QHBoxLayout()
        f.addWidget(knopf("Eigene Farbe …", self._eigene_farbe, "pinsel"))
        f.addWidget(label("Eigene Bilder behalten ihre Farben.", "hint"), 1)
        self.aussen.addLayout(f)
        self._fuellen()
        self.fertig("Übernehmen")

    def _fuellen(self, *_):
        t = self.such.text().strip().lower()
        jetzt = self.symbol
        self.l.blockSignals(True)
        self.l.clear()
        eigene = [f"bild:{p.name}" for p in sorted((self.db.data_dir / "symbole").iterdir()) if p.is_file()]
        for n in eigene + sorted(icons.PATHS):
            if t and t not in n.lower():
                continue
            it = QListWidgetItem(icons.icon(n, self.farbe, 26), "")
            it.setData(Qt.UserRole, n)
            it.setToolTip("Eigenes Bild" if n.startswith("bild:") else n.replace("_", " ").capitalize())
            self.l.addItem(it)
            if n == jetzt:
                self.l.setCurrentItem(it)
        self.l.blockSignals(False)

    def _farbe(self, c):
        self.farbe = c
        self._fuellen()

    def _eigene_farbe(self):
        c = QColorDialog.getColor(QColor(self.farbe), self, "Eigene Farbe")
        if c.isValid():
            self._farbe(c.name())

    def _eigenes(self):
        f, _ = QFileDialog.getOpenFileName(self, "Eigenes Symbol", "", "Bilder (*.png *.jpg *.jpeg *.svg *.webp)")
        if not f:
            return
        ziel = self.db.data_dir / "symbole" / f"{uuid.uuid4().hex[:10]}{Path(f).suffix.lower()}"
        shutil.copy2(f, ziel)
        self.symbol = f"bild:{ziel.name}"
        self.such.clear()
        self._fuellen()


def farbpunkt(farbe, groesse=22):
    from PySide6.QtGui import QIcon, QPixmap
    pm = QPixmap(groesse * 2, groesse * 2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(farbe))
    p.drawEllipse(2, 2, groesse * 2 - 4, groesse * 2 - 4)
    p.end()
    return QIcon(pm)


# ---------------------------------------------------------------- Belege und Fotos
DATEIFILTER = "Belege und Fotos (*.pdf *.jpg *.jpeg *.png *.webp *.heic *.heif *.tif *.tiff *.bmp *.docx *.xlsx *.txt);;Alle Dateien (*)"


class DateienFeld(QFrame):
    """Dateien anhängen (Knopf oder hineinziehen). Neue Dateien werden erst mit uebernehmen() kopiert."""
    neue_dateien = Signal(list)

    def __init__(self, db, bezug=None, id_=None):
        super().__init__()
        self.db, self.bezug, self.id_ = db, bezug, id_
        self.neu, self.weg = [], []
        self.setObjectName("dropZone")
        self.setAcceptDrops(True)
        v = QVBoxLayout(self)
        v.setContentsMargins(10, 8, 10, 8)
        self.l = QListWidget()
        self.l.setIconSize(QSize(40, 40))
        self.l.setMaximumHeight(130)
        self.l.itemDoubleClicked.connect(lambda it: self._oeffnen(it.data(Qt.UserRole)))
        v.addWidget(self.l)
        h = QHBoxLayout()
        h.addWidget(label("Fotos und Belege hierher ziehen oder", "hint"))
        h.addWidget(knopf("Datei wählen …", self.waehlen, "clip"))
        self.b_an = knopf("Ansehen", lambda: self._oeffnen((self.l.currentItem() or self.l.item(0)).data(Qt.UserRole)), "anzeigen")
        self.b_weg = knopf("Entfernen", self._entfernen)
        for b in (self.b_an, self.b_weg):
            b.setAutoDefault(False)
        h.addWidget(self.b_an)
        h.addWidget(self.b_weg)
        h.addStretch()
        v.addLayout(h)
        self._fuellen()

    def _fuellen(self):
        self.l.clear()
        rows = self.db.all(f"SELECT * FROM dateien WHERE {self.bezug}=? ORDER BY id", (self.id_,)) if self.id_ else []
        for r in rows:
            if r["id"] not in self.weg:
                self._dazu(r["name"], self.db.datei_pfad(r), ("alt", r["id"], str(self.db.datei_pfad(r))))
        for p in self.neu:
            self._dazu(Path(p).name + "  (neu)", Path(p), ("neu", p, p))
        self.l.setVisible(self.l.count() > 0)
        self.l.setFixedHeight(min(130, 14 + 46 * max(self.l.count(), 1)))
        self.b_weg.setVisible(self.l.count() > 0)
        self.b_an.setVisible(self.l.count() > 0)

    def _dazu(self, name, pfad, daten):
        it = QListWidgetItem(vorschau(pfad), name)
        it.setData(Qt.UserRole, daten)
        self.l.addItem(it)

    def waehlen(self):
        self.dazu(QFileDialog.getOpenFileNames(self, "Fotos und Belege wählen", "", DATEIFILTER)[0])

    def dazu(self, dateien):
        dazu = [f for f in dateien if f not in self.neu]
        self.neu += dazu
        self._fuellen()
        if dazu:
            self.neue_dateien.emit(dazu)

    def _entfernen(self):
        for it in self.l.selectedItems() or ([self.l.item(0)] if self.l.count() == 1 else []):
            art, x, _p = it.data(Qt.UserRole)
            self.weg.append(x) if art == "alt" else self.neu.remove(x)
        self._fuellen()

    def _oeffnen(self, d):
        from .ansicht import AnsichtDialog
        alle = [self.l.item(i) for i in range(self.l.count())]
        AnsichtDialog(self, [(it.text(), it.data(Qt.UserRole)[2]) for it in alle], next(i for i, it in enumerate(alle) if it.data(Qt.UserRole)[2] == d[2])).exec()

    def uebernehmen(self, id_):
        from .core import Config
        verkleinern = bool(Config().get("fotos_klein", True))
        for i in self.weg:
            self.db.datei_loeschen(i)
        for f in self.neu:
            self.db.datei_hinzufuegen(f, verkleinern, **{self.bezug: id_})
        self.neu, self.weg = [], []

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.dazu([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile() and Path(u.toLocalFile()).is_file()])
        e.acceptProposedAction()


def vorschau(pfad, groesse=40):
    from PySide6.QtGui import QIcon, QImageReader, QPixmap
    from .core import BILDENDUNGEN, HEIC, heic_lesen
    if Path(pfad).suffix.lower() in HEIC:
        b = heic_lesen(pfad)
        if b is not None:
            return QIcon(QPixmap.fromImage(b.scaled(groesse * 2, groesse * 2, Qt.KeepAspectRatio, Qt.SmoothTransformation)))
    elif Path(pfad).suffix.lower() in BILDENDUNGEN:
        r = QImageReader(str(pfad))
        r.setAutoTransform(True)
        s = r.size()
        if s.isValid():
            r.setScaledSize(s.scaled(groesse * 2, groesse * 2, Qt.KeepAspectRatio))
        b = r.read()
        if not b.isNull():
            return QIcon(QPixmap.fromImage(b))
    return icons.icon("rechnung", GRAU, groesse)


def heute():
    return date.today().isoformat()
