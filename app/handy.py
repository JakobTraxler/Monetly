"""Handy-Ordner: Fotos und Rechnungen in einen Cloud-Ordner legen, am Computer zuordnen.

Dateien werden nur gelesen, kopiert und nach dem Zuordnen in den Unterordner „Erledigt“ verschoben. Gelöscht wird nie etwas.
"""
import os
import shutil
import stat
import sys
import time
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QAbstractItemView, QFileDialog, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox

from . import dialoge as D
from . import dialoge_fahrzeug as DF
from . import icons
from .core import BILDENDUNGEN, REPARATURARTEN, datum, euro
from .widgets import Dlg, knopf, label, leeren, liste_aus, vorschau

ENDUNGEN = BILDENDUNGEN | {".pdf"}
AUSZUG = {".csv", ".ofx"}                      # Kontoauszüge, die im selben Ordner liegen dürfen
ERLEDIGT = "Erledigt"
UNTERORDNER = "Monetly Fotos"


def cloud_ordner():
    """Gefundene Cloud-Ordner auf diesem Computer: [(Name, Pfad)]"""
    home, out = Path.home(), []

    def add(name, p):
        p = Path(p)
        try:
            if p.is_dir() and all(p != q for _n, q in out):
                out.append((name, p))
        except OSError:
            pass
    for var in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        if os.environ.get(var):
            add("OneDrive", os.environ[var])
    for p in sorted(home.glob("OneDrive*")):
        add(p.name, p)
    add("iCloud Drive", home / "iCloudDrive")
    add("iCloud Drive", home / "Library" / "Mobile Documents" / "com~apple~CloudDocs")
    cs = home / "Library" / "CloudStorage"
    if cs.is_dir():
        for p in sorted(cs.iterdir()):
            add(p.name.split("-")[0], next((p / n for n in ("Meine Ablage", "My Drive") if (p / n).is_dir()), p))
    for n in ("Dropbox", "Google Drive", "Nextcloud"):
        add(n, home / n)
    if sys.platform == "win32":
        for lw in "GHIJKL":
            for n in ("Meine Ablage", "My Drive"):
                add("Google Drive", f"{lw}:\\{n}")
    return out


def ordner(config):
    p = config.get("handy_ordner")
    return Path(p) if p else None


def pruefen(main, pfad):
    """Fehlertext, falls der Ordner ungeeignet ist, sonst ''"""
    p = Path(pfad).resolve()
    for name, q in (("Datenordner", main.db.data_dir), ("Sicherungsordner", main.backup.dir)):
        q = Path(q).resolve()
        if p == q or q in p.parents:
            return f"Das ist der {name} von Monetly oder liegt darin. Bitte einen eigenen Ordner nehmen."
    return ""


def neue(config, endungen=ENDUNGEN):
    """Dateien direkt im Ordner, die noch nicht zugeordnet sind, älteste zuerst. Gerade erst entstehende werden ausgelassen."""
    p = ordner(config)
    if not p:
        return []
    weg, out = set(config.get("handy_ignoriert") or []), []
    try:
        for f in p.iterdir():
            if f.name.startswith((".", "~")) or f.suffix.lower() not in endungen or f.name in weg:
                continue
            st = f.stat()
            if stat.S_ISREG(st.st_mode) and st.st_size > 0 and not 0 <= time.time() - st.st_mtime < 3:
                out.append((st.st_mtime, f))
    except OSError:
        return []
    return [f for _t, f in sorted(out, key=lambda x: (x[0], x[1].name))]


def auszuege(config):
    """Kontoauszüge im Handy-Ordner, die noch nicht übernommen sind."""
    return neue(config, AUSZUG)


def ignorieren(config, dateien):
    config.set("handy_ignoriert", sorted(set(config.get("handy_ignoriert") or []) | {Path(f).name for f in dateien}))


def aufraeumen(dateien):
    """Zugeordnete Dateien in „Erledigt“ verschieben. → Namen, bei denen es nicht ging (z. B. Datei gerade offen)"""
    schief = []
    for f in map(Path, dateien):
        try:
            ziel = f.parent / ERLEDIGT
            ziel.mkdir(exist_ok=True)
            n, i = ziel / f.name, 2
            while n.exists():
                n, i = ziel / f"{f.stem} ({i}){f.suffix}", i + 1
            shutil.move(str(f), str(n))
        except OSError:
            schief.append(f.name)
    return schief


def ordner_waehlen(parent, main, pfad=None):
    pfad = pfad or QFileDialog.getExistingDirectory(parent, "Ordner für Handy-Fotos", str(ordner(main.config) or Path.home()))
    if not pfad:
        return False
    fehler = pruefen(main, pfad)
    if fehler:
        QMessageBox.warning(parent, "Ordner nicht geeignet", fehler)
        return False
    main.config.set("handy_ordner", str(pfad))
    main.config.set("handy_ignoriert", [])
    da = neue(main.config)
    if len(da) > 10 and QMessageBox.question(parent, "Schon Dateien im Ordner", f"In diesem Ordner liegen schon {len(da)} Fotos und Dokumente. Sollen sie alle zum Zuordnen "
                                             "erscheinen?\n\nBei „Nein“ zählt nur, was ab jetzt dazukommt.") != QMessageBox.Yes:
        main.config.set("handy_ignoriert", [f.name for f in da])
    return True


class HandyDialog(Dlg):
    def __init__(self, main):
        super().__init__(main, "Fotos vom Handy", "bild", breite=980)
        self.main, self.db = main, main.db
        self.info = label("", umbruch=True)
        self.aussen.addWidget(self.info)
        self.einrichten = QHBoxLayout()
        self.aussen.addLayout(self.einrichten)
        self.l = QListWidget()
        self.l.setViewMode(QListWidget.IconMode)
        self.l.setIconSize(QSize(120, 95))
        self.l.setGridSize(QSize(155, 140))
        self.l.setResizeMode(QListWidget.Adjust)
        self.l.setMovement(QListWidget.Static)
        self.l.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.l.setMinimumHeight(340)
        self.l.itemDoubleClicked.connect(self._ansehen)
        self.l.itemSelectionChanged.connect(self._knoepfe)
        self.aussen.addWidget(self.l, 1)
        h = QHBoxLayout()
        self.b = [knopf("Reparatur/Service", lambda: self._neu("rep"), "werkzeug"), knopf("Tanken", lambda: self._neu("tank"), "zapfsaeule"),
                  knopf("Ausgabe", lambda: self._neu("ausgabe"), "ausgaben"), knopf("Zu Vorhandenem …", self._vorhanden, "suche"),
                  knopf("Fahrzeug-Unterlagen ▾", self._unterlagen, "auto"), knopf("Nicht anzeigen", self._ignorieren)]
        for b in self.b:
            b.setAutoDefault(False)
            h.addWidget(b)
        h.addStretch()
        self.aussen.addLayout(h)
        h = QHBoxLayout()
        h.addWidget(knopf("Anderer Ordner …", lambda: ordner_waehlen(self, main) and self.fuellen()))
        h.addWidget(knopf("Neu einlesen", self.fuellen, "wiederholen"))
        h.addStretch()
        h.addWidget(knopf("Schließen", self.accept, art="primary"))
        self.aussen.addLayout(h)
        self.fuellen()

    def fuellen(self):
        leeren(self.einrichten)
        p = ordner(self.main.config)
        self.l.clear()
        if not p:
            self.info.setText("Lege am Handy Fotos und Rechnungen in einen Cloud-Ordner (OneDrive, iCloud, Google Drive …), dann erscheinen sie hier und du ordnest sie zu. Auch Kontoauszüge als CSV kannst du dort ablegen. "
                              "Welcher Ordner soll es sein?")
            for name, c in cloud_ordner()[:4]:
                self.einrichten.addWidget(knopf(f"{name}: „{UNTERORDNER}“ anlegen", lambda c=c: self._anlegen(c / UNTERORDNER), "ordner"))
            self.einrichten.addWidget(knopf("Ordner wählen …", lambda: ordner_waehlen(self, self.main) and self.fuellen()))
            self.einrichten.addStretch()
        else:
            n = neue(self.main.config)
            self.info.setText((f"{len(n)} neue Dateien in {p}. Eine oder mehrere markieren und unten zuordnen. Danach wandern sie in den Unterordner „{ERLEDIGT}“." if n else
                               f"Nichts Neues in {p}.") if p.is_dir() else f"Der Ordner {p} ist nicht erreichbar.")
            for f in n[:200]:
                it = QListWidgetItem(vorschau(f, 95), f.name if len(f.name) < 24 else f.name[:21] + "…")
                it.setData(Qt.UserRole, str(f))
                it.setToolTip(f.name)
                self.l.addItem(it)
        self._knoepfe()

    def _anlegen(self, p):
        try:
            p.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            QMessageBox.warning(self, "Ordner nicht angelegt", str(e))
            return
        if ordner_waehlen(self, self.main, p):
            self.fuellen()

    def _ansehen(self, it):
        from .ansicht import AnsichtDialog
        alle = [self.l.item(i) for i in range(self.l.count()) if self.l.item(i).data(Qt.UserRole)]
        AnsichtDialog(self, [(Path(x.data(Qt.UserRole)).name, x.data(Qt.UserRole)) for x in alle], alle.index(it)).exec()

    def _knoepfe(self):
        for b in self.b:
            b.setVisible(ordner(self.main.config) is not None)
            b.setEnabled(bool(self.l.selectedItems()))

    def dateien(self):
        return [it.data(Qt.UserRole) for it in self.l.selectedItems()]

    def _fertig(self, dateien):
        schief = aufraeumen(dateien)
        if schief:
            ign = set(self.main.config.get("handy_ignoriert") or []) | set(schief)
            self.main.config.set("handy_ignoriert", sorted(ign))
        self.main.geaendert()
        self.fuellen()

    def _neu(self, was):
        f = self.dateien()
        if was != "ausgabe" and not self.db.wert("SELECT COUNT(*) FROM fahrzeuge WHERE archiv=0"):
            QMessageBox.information(self, "Noch kein Fahrzeug", "Lege zuerst ein Fahrzeug an.")
            return
        d = DF.ReparaturDialog(self, self.db) if was == "rep" else D.TankDialog(self, self.db) if was == "tank" else D.BuchungDialog(self, self.db, "ausgabe")
        d.dateien.dazu(f)
        if d.exec():
            self._fertig(f)

    def _vorhanden(self):
        f, d = self.dateien(), ZielWahl(self, self.db)
        if d.exec():
            for x in f:
                self.db.datei_hinzufuegen(x, self.main.config.get("fotos_klein", True), **{d.wahl[0]: d.wahl[1]})
            self._fertig(f)

    def _unterlagen(self):
        m = QMenu(self)
        for i, n, s, c in liste_aus(self.db, "fahrzeuge"):
            m.addAction(icons.icon(s or "auto", c, 16), n.replace("&", "&&")).triggered.connect(lambda _=0, i=i: self._zu_fahrzeug(i))
        m.exec(self.b[4].mapToGlobal(self.b[4].rect().bottomLeft()))

    def _zu_fahrzeug(self, i):
        f = self.dateien()
        for x in f:
            self.db.datei_hinzufuegen(x, self.main.config.get("fotos_klein", True), fahrzeug_id=i)
        self._fertig(f)

    def _ignorieren(self):
        ign = set(self.main.config.get("handy_ignoriert") or []) | {Path(x).name for x in self.dateien()}
        self.main.config.set("handy_ignoriert", sorted(ign))
        self.fuellen()


class ZielWahl(Dlg):
    """Vorhandene Reparatur oder Buchung aussuchen."""

    def __init__(self, parent, db):
        super().__init__(parent, "Wozu gehört das?", "suche", breite=600)
        self.db, self.wahl = db, None
        self.e = QLineEdit()
        self.e.setPlaceholderText("Suchen …")
        icons.search_icon(self.e)
        self.l = QListWidget()
        self.l.setMinimumHeight(340)
        self.aussen.addWidget(self.e)
        self.aussen.addWidget(self.l)
        self.e.textChanged.connect(self._fuellen)
        self.l.itemDoubleClicked.connect(lambda _: self._ok())
        self._fuellen("")
        self.fertig("Zuordnen")

    def _fuellen(self, t):
        self.l.clear()
        q = f"%{t.strip()}%"
        for r in self.db.all("SELECT r.*, f.name fz FROM reparaturen r JOIN fahrzeuge f ON f.id=r.fahrzeug_id WHERE r.name LIKE ? ORDER BY COALESCE(r.datum,'9') DESC, r.id DESC LIMIT 40", (q,)):
            it = QListWidgetItem(icons.icon(*REPARATURARTEN[r["art"]][1:], 16), f"{datum(r['datum'])}   {r['fz']}: {r['name']}")
            it.setData(Qt.UserRole, ("reparatur_id", r["id"]))
            self.l.addItem(it)
        for r in self.db.all("SELECT * FROM buchungen WHERE reparatur_id IS NULL AND text LIKE ? ORDER BY COALESCE(datum,'9') DESC, id DESC LIMIT 80", (q,)):
            it = QListWidgetItem(icons.icon(*D.ART_SYMBOL[r["art"]], 16), f"{datum(r['datum'])}   {r['text']}   {euro(r['betrag'])}")
            it.setData(Qt.UserRole, ("buchung_id", r["id"]))
            self.l.addItem(it)

    def speichern(self):
        it = self.l.currentItem()
        if not it:
            return "Bitte einen Eintrag wählen."
        self.wahl = it.data(Qt.UserRole)
        return None

