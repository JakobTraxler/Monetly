"""Hauptfenster und Programmstart."""
import sys
import traceback
from datetime import date, datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QEvent, QLocale, QObject, QSize, Qt, QTimer, QTranslator
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow, QMenu,
                               QMessageBox, QStackedWidget, QStyledItemDelegate, QToolButton, QVBoxLayout, QWidget)

from . import dialoge as D
from . import dialoge_fahrzeug as DF
from . import dialoge_geld as DG
from . import handy, icons, ki, kurse, leiste, sprit, stil, umzug
from . import rechnen as R
from . import theme as T
from .backup import BackupManager
from .core import APP_TITLE, ASSETS, STRG, VERSION, Config, Database
from .einstellungen import Einstellungen
from .fahrzeuge import Fahrzeuge
from .plan import Monatsplan
from .seiten import Buchungen, Dokumente, Einkommen, Fixkosten, Sparen, Uebersicht, Vermoegen
from .spritseite import Spritpreise
from .updater import Updater
from .widgets import fragen, knopf, liste_aus

# (Schlüssel, Name, Farbe) – #E74011 steht für die Akzentfarbe
NAV = [("uebersicht", "Übersicht", "#E74011"), ("plan", "Monatsplan", "#0f766e"), ("buchungen", "Buchungen", "#2563eb"), ("einkommen", "Einkommen", "#16a34a"), ("fixkosten", "Fixkosten", "#db2777"),
       ("vermoegen", "Vermögen", "#7c3aed"), ("sparen", "Sparen & Budgets", "#d97706"), ("fahrzeuge", "Fahrzeuge", "#0891b2"), ("sprit", "Spritpreise", "#b45309"), ("dokumente", "Dokumente", "#0f766e"),
       ("einstellungen", "Einstellungen", "#6b7280")]
GRUPPEN = {"uebersicht": "", "buchungen": "GELD", "vermoegen": "VERMÖGEN", "fahrzeuge": "FAHRZEUGE", "dokumente": "ABLAGE", "einstellungen": ""}
SYMBOLE = {"plan": "tabelle", "einkommen": "gehalt", "fixkosten": "wiederholen", "vermoegen": "verlauf", "sparen": "sparschwein", "fahrzeuge": "auto", "sprit": "zapfsaeule"}
SEITEN = dict(uebersicht=Uebersicht, plan=Monatsplan, buchungen=Buchungen, einkommen=Einkommen, fixkosten=Fixkosten, vermoegen=Vermoegen, sparen=Sparen, fahrzeuge=Fahrzeuge, sprit=Spritpreise,
              dokumente=Dokumente, einstellungen=Einstellungen)


class MainWindow(QMainWindow):
    NAV = NAV

    def __init__(self, config, db, backup):
        super().__init__()
        self.config, self.db, self.backup = config, db, backup
        self.updater = Updater(config, self)
        self._zu = self._laedt_kurse = self._laedt_sprit = False
        self.resize(1400, 880)
        from .einstellungen import KiLauf
        self.ki_lauf = KiLauf(self)             # Download der KI, nur auf Wunsch
        self._bauen()
        for taste, fn in (("Ctrl+K", self.suchen), ("Ctrl+S", self.jetzt_sichern), ("Ctrl+N", lambda: self.neue_buchung("ausgabe")),
                          ("Ctrl+T", self.neue_tankung), ("F5", self.geaendert)):
            QShortcut(QKeySequence(taste), self, activated=fn)
        self.updater.geaendert.connect(self._update_knopf)
        self.statusBar().showMessage(f"Daten: {db.data_dir}")

    def nach_start(self):
        """Alles, was nach dem Anzeigen im Hintergrund laufen darf (in Tests nicht aufgerufen)."""
        QTimer.singleShot(200, self._willkommen)
        QTimer.singleShot(1500, self._auto_sicherung)
        QTimer.singleShot(2500, self.updater.beim_start)
        QTimer.singleShot(400, self._automatisch)
        QTimer.singleShot(3000, lambda: self.kurse_laden(False))
        QTimer.singleShot(3500, lambda: self.sprit_laden(False))
        self._stunde = QTimer(self)             # läuft Monetly tagelang, trotzdem täglich neue Kurse, Preise und Termine
        self._stunde.timeout.connect(lambda: (self._automatisch(), self.kurse_laden(False), self.sprit_laden(False)))
        self._stunde.start(3600 * 1000)

    def nur_plan(self):
        """Nur Monatsplan: keine fälligen Zahlungen, nichts wird gebucht."""
        return bool(self.config.get("nur_plan"))

    def _willkommen(self):
        """Beim allerersten Start einmal fragen, wofür Monetly da sein soll."""
        if self.config.get("auswahl_gefragt") or self.backup.has_data():
            return
        self.config.set("auswahl_gefragt", True)
        d = leiste.StartDialog(self)
        if d.exec() and d.wahl and d.wahl != "alles":
            leiste.anwenden(self.config, d.wahl, NAV)
            self.aussehen()

    def _automatisch(self):
        """Nur Einträge, bei denen „Automatisch buchen“ angehakt ist."""
        if self.nur_plan():
            return
        f = R.automatisch_buchen(self.db)
        if f:
            namen = list(dict.fromkeys(n for n, _d in f))
            self.statusBar().showMessage(f"Automatisch gebucht: {', '.join(namen)}" + (f" ({len(f)} Zahlungen)" if len(f) > len(namen) else ""), 20000)
            self.geaendert()

    # ------------------------------------------------------------ Aufbau
    def _bauen(self):
        jahr = self.jahr_wahl.currentData() if hasattr(self, "jahr_wahl") else date.today().year
        reihe, aus = leiste.ordnung(self.config, NAV), self.config.get("nav_aus") or []
        jetzt = self.jetzt if hasattr(self, "jetzt") else None
        if jetzt is None or jetzt in aus:
            jetzt = next(k for k in reihe if k not in aus)
        icons.BILDER = self.db.data_dir / "symbole"
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(240)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(10, 16, 10, 12)
        h = QHBoxLayout()
        h.setContentsMargins(6, 0, 0, 0)
        logo = QLabel()
        dpr = max(self.devicePixelRatioF(), 1.0)
        pm = T.app_pixmap(round(36 * dpr))
        pm.setDevicePixelRatio(dpr)
        logo.setPixmap(pm)
        logo.setFixedSize(36, 36)
        h.addWidget(logo)
        name = QLabel(T.wordmark())
        name.setObjectName("brand")
        h.addWidget(name, 1)
        b = self.b_sich = QToolButton()
        b.setObjectName("saveBtn")
        b.setIcon(icons.icon("speichern", T.accent(), 20))
        b.setIconSize(QSize(20, 20))
        b.clicked.connect(self.jetzt_sichern)
        h.addWidget(b)
        sl.addLayout(h)
        u = QLabel("Geld · Vermögen · Fahrzeuge")
        u.setObjectName("brandSub")
        sl.addWidget(u)
        self.jahr_wahl = QComboBox()
        self._jahre(jahr)
        self.jahr_wahl.currentIndexChanged.connect(lambda _: self.refresh())
        h = QHBoxLayout()
        h.setContentsMargins(6, 0, 6, 8)
        h.addWidget(self.jahr_wahl)
        sl.addLayout(h)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setIconSize(QSize(20, 20))
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nav.setContextMenuPolicy(Qt.CustomContextMenu)
        self.nav.customContextMenuRequested.connect(self._navmenue)
        sl.addWidget(self.nav, 1)
        self.bearb, self.seite_l = None, sl
        self.b_update = knopf("", self._update_klick, "import", "primary")
        self.b_update.hide()
        sl.addWidget(self.b_update)
        self.unten = []
        for t, s, fn, tip in (("  Suchen", "suche", self.suchen, f"Überall suchen ({STRG}+K)"), ("  Importieren …", "import", self.importieren, "Kontoauszug, Auto-Kosten- oder Finanz-Excel übernehmen"),
                              ("  Exportieren …", "export", self.exportieren, "Alle Daten als Excel-Datei")):
            self.unten.append(knopf(t, fn, s, tip=tip))
            sl.addWidget(self.unten[-1])
        v = QLabel(f"Version {VERSION}")
        v.setObjectName("brandSub")
        self.b_bearb = knopf("Bearbeiten", self.leiste_bearbeiten, "stift", "leise", "Seitenleiste bearbeiten: Bereiche ein- und ausblenden und ordnen")
        h = QHBoxLayout()
        h.addWidget(v, 1)
        h.addWidget(self.b_bearb)
        sl.addLayout(h)
        self.stapel = QStackedWidget()
        self.stapel.setObjectName("content")
        self.seiten, self.zeilen, namen = {}, {}, {k: n for k, n, _c in NAV}
        for k in namen:
            self.seiten[k] = SEITEN[k](self)
            self.seiten[k].faerben()
            self.stapel.addWidget(self.seiten[k])
        eigene = reihe != list(namen)           # selbst geordnet: ohne Zwischenüberschriften
        for k in reihe:
            n = namen[k]
            if GRUPPEN.get(k) and not eigene:
                it = QListWidgetItem(GRUPPEN[k])
                it.setFlags(Qt.NoItemFlags)
                f = QFont(self.font())
                f.setPixelSize(10)
                f.setBold(True)
                it.setFont(f)
                it.setForeground(QColor(T.d("#9ca3af")))
                self.nav.addItem(it)
                it.setHidden(all(x in aus for x in self._gruppe(k)))
            it = QListWidgetItem(icons.icon(self.nav_symbol(k), self.nav_farbe(k)), "  " + n)
            it.setData(Qt.UserRole, k)
            self.nav.addItem(it)
            it.setHidden(k in aus)
            self.zeilen[k] = self.nav.count() - 1
        self.nav.currentItemChanged.connect(self._gewechselt)
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        h.addWidget(side)
        h.addWidget(self.stapel, 1)
        self.setCentralWidget(w)
        self.setWindowTitle(APP_TITLE)
        self.setWindowIcon(T.app_icon())
        if sys.platform == "darwin":            # Dock: mit Rand nach Apple-Raster, sonst wirkt das Symbol zu groß
            QApplication.instance().setWindowIcon(QIcon(T.app_pixmap(1024, 0.098)))
        self.nav.setCurrentRow(self.zeilen[jetzt])
        self._sicher_tip()
        self._update_knopf()

    # ------------------------------------------------------------ Seitenleiste bearbeiten
    def leiste_bearbeiten(self):
        if self.bearb:
            return
        self.bearb = leiste.Bearbeiten(self, self._leiste_fertig, self._leiste_zu)
        self.seite_l.insertWidget(self.seite_l.indexOf(self.nav), self.bearb, 1)
        for w in (self.nav, self.b_bearb, *self.unten):
            w.hide()

    def _leiste_zu(self):
        if self.bearb:
            self.bearb.hide()
            self.bearb.deleteLater()
            self.bearb = None
        for w in (self.nav, self.b_bearb, *self.unten):
            w.show()

    def _leiste_fertig(self):
        plante = self.nur_plan()
        self.bearb.speichern()
        n = len(R.faellige(self.db)) if plante and not self.nur_plan() else 0
        if n and fragen(self, "Fällige Zahlungen", f"In der Zwischenzeit sind {n} Termine für Gehalt, Fixkosten und Sparraten vergangen.\n\nSollen sie übersprungen werden? Sonst kannst du "
                        "sie unter „Fixkosten“ nachtragen.", "Überspringen"):
            R.neu_beginnen(self.db)
        self.aussehen()

    def _navmenue(self, pos):
        it = self.nav.itemAt(pos)
        k = it.data(Qt.UserRole) if it else None
        m = QMenu(self)
        if k and k != leiste.FEST:
            m.addAction(f"„{it.text().strip()}“ ausblenden".replace("&", "&&"), lambda: self._ausblenden(k))
        if k:
            m.addAction("Symbol und Farbe ändern …", lambda: self.seiten["einstellungen"]._nav_symbol(k))
        m.addAction("Seitenleiste bearbeiten …", self.leiste_bearbeiten)
        m.exec(self.nav.viewport().mapToGlobal(pos))

    def _ausblenden(self, k):
        self.config.set("nav_aus", [*(self.config.get("nav_aus") or []), k])
        self.statusBar().showMessage("Ausgeblendet. Mit „Bearbeiten“ in der Seitenleiste holst du es wieder.", 8000)
        self.aussehen()

    @staticmethod
    def _gruppe(k):
        """Alle Bereiche unter derselben Überschrift."""
        keys = [x[0] for x in NAV]
        out = [k]
        for x in keys[keys.index(k) + 1:]:
            if x in GRUPPEN:
                break
            out.append(x)
        return out

    def nav_symbol(self, k):
        return ((self.config.get("nav") or {}).get(k) or [SYMBOLE.get(k, k)])[0]

    def nav_farbe(self, k):
        return (self.config.get("nav") or {}).get(k, [None, None])[1] or T.c(next(c for x, _n, c in NAV if x == k))

    def aussehen(self):
        """Farbe, Hell/Dunkel oder Menü geändert: Oberfläche neu aufbauen und am selben Platz weitermachen."""
        def neu():
            reiter = self.seiten["einstellungen"].t.currentIndex()
            stil_setzen(QApplication.instance(), self.config)
            self._bauen()
            self.seiten["einstellungen"].t.setCurrentIndex(reiter)
        QTimer.singleShot(0, neu)

    # ------------------------------------------------------------ Navigation
    def _gewechselt(self, it, _alt=None):
        k = it.data(Qt.UserRole) if it else None
        if k:
            self.jetzt = k
            self.stapel.setCurrentWidget(self.seiten[k])
            self.refresh()

    def daten_wechseln(self, ordner):
        """Mit den Daten in einem anderen Ordner weiterarbeiten (siehe umzug.py)."""
        umzug.umstellen(self.db, self.config, ordner)
        self.statusBar().showMessage(f"Daten: {self.db.data_dir}")
        self.aussehen()

    def go(self, ziel):
        """Zu einem Bereich springen: 'fixkosten' oder (Bereich, Zusatz)."""
        k, x = ziel if isinstance(ziel, tuple) else (ziel, None)
        if k == "buchung":
            return self.buchung_oeffnen(x)
        if k == "fix":
            return self.dialog(DG.FixDialog(self, self.db, x))
        if k == "wert":
            return self.dialog(DG.WertDialog(self, self.db, id_=x))
        if k == "reparatur":
            return self.dialog(DF.ReparaturDialog(self, self.db, id_=x))
        if k == "faellig":
            return R.faellige(self.db) and self.dialog(DG.FaelligDialog(self, self.db))
        if k == "auszug":
            return self.auszug_aus_ordner(x)
        if k == "handy":
            return handy.HandyDialog(self).exec()
        if k == "tanken":                       # Tankungen ohne km-Stand eines Fahrzeugs
            self.go(("fahrzeuge", x))
            self.seiten["fahrzeuge"].tanken_filtern("ohne_km")
            return self.seiten["fahrzeuge"].reiter.setCurrentIndex(1)
        s = self.seiten[k]
        if k in ("fixkosten", "sparen", "einkommen") and x is not None:
            s.t.setCurrentIndex(x)
        if k == "buchungen" and x:
            s.filter = x
        if k == "fahrzeuge" and x:
            s.fz = x
            s.reiter.setCurrentIndex(0)
        self.nav.setCurrentRow(self.zeilen[k])
        self.jetzt = k
        self.stapel.setCurrentWidget(s)          # auch wenn der Bereich im Menü ausgeblendet ist
        self.refresh()
        if k == "sparen" and x == "budget":
            s.t.setCurrentIndex(1)
        if k == "fixkosten" and x == "faellig":
            s.faellig()

    def _jahre(self, wahl):
        self.jahr_wahl.blockSignals(True)
        self.jahr_wahl.clear()
        self.jahr_wahl.addItem("Alle Jahre", None)
        for j in self.db.jahre():
            self.jahr_wahl.addItem(f"Jahr {j}", j)
        self.jahr_wahl.setCurrentIndex(max(0, self.jahr_wahl.findData(wahl)) if wahl else 0)
        self.jahr_wahl.blockSignals(False)

    def jahr(self):
        return self.jahr_wahl.currentData()

    def refresh(self):
        s = self.stapel.currentWidget()
        if s:
            s.refresh()

    def geaendert(self):
        """Nach jeder Änderung an den Daten aufrufen."""
        self._jahre(self.jahr())
        self.refresh()

    # ------------------------------------------------------------ Aktionen
    def dialog(self, d):
        if d.exec():
            self.geaendert()
            return True
        return False

    def neu_menue(self):
        return [("Ausgabe", "ausgaben", lambda: self.neue_buchung("ausgabe")), ("Einnahme", "einnahmen", lambda: self.neue_buchung("einnahme")),
                ("Tanken", "zapfsaeule", self.neue_tankung), ("Reparatur / Service", "werkzeug", self.neue_reparatur), ("Sparen", "sparschwein", lambda: self.neue_buchung("sparen")),
                ("Umbuchung zwischen Konten", "tauschen", lambda: self.neue_buchung("umbuchung"))]

    def neue_buchung(self, art, vorgabe=None):
        self.dialog(D.BuchungDialog(self, self.db, art, vorgabe=vorgabe))

    def _fahrzeug_da(self):
        if self.db.wert("SELECT COUNT(*) FROM fahrzeuge WHERE archiv=0"):
            return True
        QMessageBox.information(self, "Noch kein Fahrzeug", "Lege zuerst ein Fahrzeug an.")
        return self.dialog(D.FahrzeugDialog(self, self.db))

    def neue_tankung(self, fz=None):
        if self._fahrzeug_da():
            self.dialog(D.TankDialog(self, self.db, fz))

    def neue_reparatur(self):
        if self._fahrzeug_da():
            self.dialog(DF.ReparaturDialog(self, self.db))

    def buchung_oeffnen(self, i):
        t = self.db.wert("SELECT id FROM tankungen WHERE buchung_id=?", (i,))
        r = self.db.wert("SELECT reparatur_id FROM buchungen WHERE id=?", (i,))
        if t:
            self.dialog(D.TankDialog(self, self.db, id_=t))
        elif r:                                 # Zahlung einer Reparatur: gleich die ganze Mappe öffnen
            self.dialog(DF.ReparaturDialog(self, self.db, id_=r))
        elif self.db.wert("SELECT 1 FROM buchungen WHERE id=?", (i,)):
            self.dialog(D.BuchungDialog(self, self.db, id_=i))

    def buchung_menue(self, m, ids):
        q = ",".join("?" * len(ids))
        if len(ids) == 1:
            m.addAction(icons.icon("stift", "#6b7280", 16), "Bearbeiten …", lambda: self.buchung_oeffnen(ids[0]))
            if not self.db.wert("SELECT 1 FROM buchungen WHERE id=? AND (reparatur_id IS NOT NULL OR id IN (SELECT buchung_id FROM tankungen))", (ids[0],)):
                m.addAction(icons.icon("kopieren", "#6b7280", 16), "Als Vorlage für neue Buchung …", lambda: self._kopie(ids[0]))
        arten = {r["art"] for r in self.db.all(f"SELECT DISTINCT art FROM buchungen WHERE id IN ({q})", ids)}
        if len(arten) == 1 and arten <= {"ausgabe", "einnahme"}:
            art = arten.pop()
            u = QMenu("Kategorie", m)
            u.setIcon(icons.icon("tag", "#6b7280", 16))
            for i, n, s, f in liste_aus(self.db, "kategorien", None, "art=?", (art,)):
                u.addAction(icons.icon(s, f, 16), n.replace("&", "&&")).triggered.connect(lambda _=0, i=i: self._setzen(ids, kategorie_id=i))
            m.addMenu(u)
        if arten <= {"ausgabe", "einnahme"} and not self.db.wert(f"SELECT 1 FROM buchungen WHERE id IN ({q}) AND (reparatur_id IS NOT NULL OR id IN "
                                                                                     "(SELECT buchung_id FROM tankungen))", ids):
            u = QMenu("Fahrzeug", m)
            u.setIcon(icons.icon("auto", "#6b7280", 16))
            u.addAction("Kein Fahrzeug").triggered.connect(lambda: self._setzen(ids, fahrzeug_id=None, gruppe_id=None))
            for i, n, s, f in liste_aus(self.db, "fahrzeuge"):
                u.addAction(icons.icon(s or "auto", f, 16), n.replace("&", "&&")).triggered.connect(lambda _=0, i=i: self._setzen(ids, fahrzeug_id=i, gruppe_id=None))
            for i, n, s, f in liste_aus(self.db, "gruppen"):
                u.addAction(icons.icon(s or "tauschen", f, 16), n.replace("&", "&&")).triggered.connect(lambda _=0, i=i: self._setzen(ids, fahrzeug_id=None, gruppe_id=i, km=None))
            m.addMenu(u)
        if arten <= {"ausgabe", "einnahme"}:
            m.addAction(icons.icon("tag", "#6b7280", 16), "Stichwort dazugeben …", lambda: self._stichwort(ids))
        m.addAction(icons.icon("kalender", "#6b7280", 16), "Datum setzen …", lambda: self._datum(ids))
        m.addSeparator()
        m.addAction(icons.icon("papierkorb", "#dc2626", 16), "Löschen …", lambda: self.buchungen_loeschen(ids))

    def _kopie(self, i):
        r = dict(self.db.one("SELECT * FROM buchungen WHERE id=?", (i,)))
        for k in ("id", "datum", "km", "fixkosten_id", "stueck", "bank_id"):
            r.pop(k)
        self.neue_buchung(r["art"], r)

    def _setzen(self, ids, **werte):
        with self.db.con:
            for i in ids:
                self.db._save("buchungen", werte, i)
        self.geaendert()

    def _stichwort(self, ids):
        d = D.Dlg(self, "Stichwort dazugeben", "tag")
        e = QComboBox()
        e.setEditable(True)
        e.addItems(D.alle_stichworte(self.db))
        e.setCurrentText("")
        d.form.addRow(f"Für {len(ids)} Buchung(en)", e)
        d.fertig("Übernehmen")
        if d.exec() and e.currentText().strip():
            with self.db.con:
                for i in ids:
                    alt = self.db.wert("SELECT stichworte FROM buchungen WHERE id=?", (i,)) or ""
                    self.db._save("buchungen", dict(stichworte=D.stichworte(f"{alt}, {e.currentText()}")), i)
            self.geaendert()

    def _datum(self, ids):
        d = D.Dlg(self, "Datum setzen", "kalender")
        f = D.DatumFeld(self.db.wert("SELECT datum FROM buchungen WHERE id=?", (ids[0],)))
        d.form.addRow(f"Für {len(ids)} Buchung(en)", f)
        d.fertig("Übernehmen")
        if d.exec():
            with self.db.con:
                for i in ids:
                    self.db._save("buchungen", dict(datum=f.iso()), i)
            self.geaendert()

    def buchungen_loeschen(self, ids):
        q = ",".join("?" * len(ids))
        n = self.db.wert(f"SELECT COUNT(*) FROM dateien WHERE reparatur_id IS NULL AND buchung_id IN ({q})", ids)
        r = self.db.wert(f"SELECT COUNT(*) FROM buchungen WHERE reparatur_id IS NOT NULL AND id IN ({q})", ids)
        if fragen(self, "Löschen", f"{len(ids)} Buchung(en) löschen?" + (f"\n\nDabei verschwinden auch {n} angehängte Dateien." if n else "")
                  + (f"\n\n{r} davon sind Zahlungen von Reparaturen. Die Reparatur selbst bleibt erhalten, nur ohne diese Kosten." if r else "")):
            self.db.buchung_loeschen(ids)
            self.geaendert()

    def suchen(self):
        D.SucheDialog(self).exec()

    def importieren(self):
        f = D.datei_waehlen(self)
        if f:
            self.datei_importieren(f)

    def auszug_aus_ordner(self, f):
        """Kontoauszug aus dem Handy-Ordner: nach dem Übernehmen in „Erledigt“ verschieben."""
        from . import bankimport
        try:
            d = bankimport.lesen(f)
        except (bankimport.BankFehler, OSError, ValueError) as e:
            if fragen(self, "Kein Kontoauszug", f"{e}\n\nSoll „{Path(f).name}“ nicht mehr angezeigt werden? Die Datei bleibt, wo sie ist.", "Nicht mehr anzeigen"):
                handy.ignorieren(self.config, [f])
                self.refresh()
            return
        if self.dialog(DG.BankDialog(self, d)):
            handy.ignorieren(self.config, handy.aufraeumen([f]))
            self.go("buchungen")

    def datei_importieren(self, f):
        """Erkennt selbst, was es ist: Tankkarten-Abrechnung, Kontoauszug, Auto-Kosten- oder Finanz-Excel; enthält eine Excel beides, kommt beides nacheinander."""
        from . import bankimport, excelimport, finanzimport, tankimport
        a, g = dict.fromkeys(("tanken", "kosten", "service"), ()), dict.fromkeys(("gehalt", "grund", "posten"), ())
        try:
            if f.lower().endswith((".xlsx", ".xlsm")):
                a, g = excelimport.lesen(f), finanzimport.lesen(f)
            if not any(list(a[k]) for k in ("tanken", "kosten", "service")) and not any(g[k] for k in ("gehalt", "grund", "posten")):
                if t := tankimport.lesen(f):
                    if self.dialog(DF.TankkartenDialog(self, t)):
                        self.go("fahrzeuge")
                elif f.lower().endswith(".pdf"):
                    QMessageBox.information(self, "Importieren", "In diesem PDF wurden keine Tankungen gefunden. Gibt es die Abrechnung auch als CSV oder Excel, klappt es damit vielleicht besser.\n\n"
                                            "Kontoauszüge bitte immer als CSV herunterladen.")
                elif self.dialog(DG.BankDialog(self, bankimport.lesen(f))):
                    self.go("buchungen")
                return
        except (bankimport.BankFehler, tankimport.TankFehler) as e:
            QMessageBox.information(self, "Importieren", str(e))
            return
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Importieren", f"Diese Datei lässt sich nicht lesen:\n{e}")
            return
        autos, geld = any(a[k] for k in ("tanken", "kosten", "service")), any(g[k] for k in ("gehalt", "grund", "posten"))
        if geld and self.dialog(DG.FinanzImportDialog(self, g)):
            self.go("fixkosten")
        if autos and self.dialog(D.ImportDialog(self, a)):
            self.go("fahrzeuge")

    def exportieren(self):
        f, _ = QFileDialog.getSaveFileName(self, "Exportieren", f"Monetly {date.today():%Y-%m-%d}.xlsx", "Excel (*.xlsx)")
        if f:
            from .export import excel
            try:
                excel(self.db, f)
                self.statusBar().showMessage(f"Exportiert: {f}", 8000)
            except OSError as e:
                QMessageBox.warning(self, "Exportieren", f"Die Datei konnte nicht gespeichert werden. Ist sie noch in Excel offen?\n\n{e}")

    # ------------------------------------------------------------ Kurse
    def kurse_laden(self, von_hand):
        """Beim Start höchstens alle 6 Stunden, per Knopf jederzeit."""
        r = self.db.all("SELECT w.id, w.kuerzel, COALESCE(w.seit, date('now')) seit, MIN(k.datum) a, MAX(k.datum) b FROM werte w LEFT JOIN kurse k ON k.wert_id=w.id "
                        "WHERE w.archiv=0 AND w.kuerzel IS NOT NULL GROUP BY w.id")
        if self._zu or self._laedt_kurse or not r:
            return
        z = self.config.get("kurse_zuletzt")
        if not von_hand and z and (datetime.now() - datetime.fromisoformat(z)).total_seconds() < 6 * 3600:
            return
        liste = []
        for x in r:                             # fehlende Tage nachholen: ganz am Anfang oder seit dem letzten Mal
            anfang = (date.fromisoformat(x["seit"]) + timedelta(days=5)).isoformat()
            ab = x["seit"] if not x["a"] or x["a"] > anfang else x["b"] if x["b"] < (date.today() - timedelta(days=1)).isoformat() else None
            liste.append((x["id"], x["kuerzel"], ab))
        self._laedt_kurse = True
        self.statusBar().showMessage("Kurse werden geladen …")

        def da(erg):
            self._laedt_kurse = False
            if self._zu:
                return
            gut, schlecht = erg
            with self.db.con:
                for i, (k, alte) in gut.items():
                    if self.db.one("SELECT 1 FROM werte WHERE id=?", (i,)):
                        self.db._save("werte", k, i)
                        for d, x in alte:
                            R.kurs_merken(self.db, i, x, d)
                        R.kurs_merken(self.db, i, k["kurs_eur"])
            if gut:
                self.config.set("kurse_zuletzt", datetime.now().isoformat(timespec="seconds"))
            self.statusBar().showMessage(f"{len(gut)} Kurse aktualisiert" + (f", nicht erreichbar: {', '.join(schlecht)}" if schlecht else ""), 10000)
            if self.jetzt in ("vermoegen", "uebersicht"):
                self.refresh()

        def panne(t):
            self._laedt_kurse = False
            self.statusBar().showMessage(t, 10000)
        kurse.im_hintergrund(self, lambda: kurse.alle_laden(liste), da, panne)

    # ------------------------------------------------------------ Spritpreise
    def sprit_laden(self, von_hand):
        """Einmal am Tag eine Datei mit allen Tagespreisen. Bis der gestrige Tag da ist, höchstens alle 3 Stunden nochmal."""
        if self._zu or self._laedt_sprit or not (von_hand or self.db.wert("SELECT COUNT(*) FROM fahrzeuge WHERE archiv=0 AND sorte<>'andere'")):
            return
        z = self.config.get("sprit_zuletzt")
        neu = (self.db.wert("SELECT MAX(datum) FROM spritpreise") or "") >= (date.today() - timedelta(days=1)).isoformat()
        if not von_hand and (neu or (z and (datetime.now() - datetime.fromisoformat(z)).total_seconds() < 3 * 3600)):
            return
        self._laedt_sprit = True
        self.config.set("sprit_zuletzt", datetime.now().isoformat(timespec="seconds"))
        if von_hand:
            self.statusBar().showMessage("Spritpreise werden geladen …")

        def da(zeilen):
            self._laedt_sprit = False
            if self._zu:
                return
            sprit.speichern(self.db, zeilen)
            self.statusBar().showMessage(f"Spritpreise geladen, letzter Tag {max(x[0] for x in zeilen)[8:]}.{max(x[0] for x in zeilen)[5:7]}.", 8000)
            if self.jetzt in ("sprit", "fahrzeuge"):
                self.refresh()

        def panne(_t):
            self._laedt_sprit = False
            self.statusBar().showMessage("Die Spritpreise sind gerade nicht erreichbar.", 10000)
        kurse.im_hintergrund(self, sprit.laden, da, panne)

    # ------------------------------------------------------------ Updates
    def _update_knopf(self):
        u = self.updater
        self.b_update.setVisible(u.stand in ("bereit", "neu"))
        if u.info:
            self.b_update.setText(f" Version {u.info['version']} " + ("installieren" if u.stand == "bereit" else "ansehen"))
        if u.stand == "laedt":
            self.statusBar().showMessage(f"Update wird geladen: {u.prozent} %", 3000)

    def _update_klick(self):
        self.update_installieren() if self.updater.stand == "bereit" else self.updater.seite_oeffnen()

    def update_installieren(self):
        v = self.updater.info["version"]
        if not fragen(self, "Update installieren", (f"Monetly sichert deine Daten, beendet sich und öffnet ein Fenster mit Version {v}.\n\nZiehe darin Monetly auf „Programme“ und "
                                                    "wähle „Ersetzen“. Danach startest du Monetly wie gewohnt." if sys.platform == "darwin" else
                                                    f"Monetly sichert deine Daten, schließt sich, installiert Version {v} und startet danach neu."), "Jetzt installieren"):
            return
        if not self._sichern_still():
            QMessageBox.warning(self, "Update", "Die Sicherung vor dem Update hat nicht geklappt. Es wurde nichts installiert.")
            return
        if self.updater.installieren():
            self.close()

    # ------------------------------------------------------------ Sicherung
    def _sichern_still(self):
        try:
            self.backup.run()
            return True
        except Exception:  # noqa: BLE001
            return False

    def _auto_sicherung(self):
        if not self._zu and self.backup.is_due() and not self._sichern_still():
            self.statusBar().showMessage("Die automatische Sicherung hat nicht geklappt. Bitte den Ordner in den Einstellungen prüfen.", 20000)
        self._sicher_tip()

    def _sicher_tip(self):
        t = self.backup.last_backup_time()
        self.b_sich.setToolTip(f"Jetzt sichern ({STRG}+S)\nLetzte Sicherung: {t.replace('T', ' ')[:16] if t else 'noch keine'}\n\n"
                               "Eingaben werden immer sofort gespeichert. Das hier erstellt die ZIP mit allem.")

    def jetzt_sichern(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            ok, text = self.backup.run()
            fehler = None
        except Exception as e:  # noqa: BLE001
            fehler = str(e)
        QApplication.restoreOverrideCursor()
        if fehler:
            QMessageBox.warning(self, "Sicherung fehlgeschlagen", fehler)
            return
        self.statusBar().showMessage(text, 8000)
        self.b_sich.setIcon(icons.icon("haken", "#16a34a", 20))
        b = self.b_sich
        QTimer.singleShot(2500, b, lambda: b.setIcon(icons.icon("speichern", T.accent(), 20)))
        self._sicher_tip()
        if self.jetzt == "einstellungen":
            self.refresh()

    def closeEvent(self, e):
        if not self._zu:
            self._zu = True
            self.statusBar().showMessage("Sicherung wird erstellt …")
            QApplication.processEvents()
            if not self._sichern_still():
                self._zu = fragen(self, "Sicherung fehlgeschlagen", "Die Sicherung beim Beenden hat nicht geklappt. Deine Daten sind gespeichert, nur die ZIP "
                                  "fehlt.\n\nTrotzdem beenden?", "Trotzdem beenden")
                if not self._zu:
                    e.ignore()
                    return
            self.ki_lauf.stopp = True           # beim nächsten Mal wird dort weitergeladen
            ki.dienst.stop()
            self.db.close()
        e.accept()


# ---------------------------------------------------------------- Start
class _Feinschliff(QObject):
    """Dropdowns und Menüs bekommen die Abstände und runden Ecken aus dem Stylesheet."""

    def eventFilter(self, o, e):
        if e.type() == QEvent.Polish and isinstance(o, (QComboBox, QMenu)) and not o.property("_fein"):
            o.setProperty("_fein", True)
            if isinstance(o, QComboBox):
                o.setItemDelegate(QStyledItemDelegate(o))
            else:
                o.setWindowFlags(o.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
                o.setAttribute(Qt.WA_TranslucentBackground)
        if e.type() == QEvent.Wheel and isinstance(o, QComboBox) and not o.hasFocus():
            e.ignore()                          # Scrollen über einem Dropdown soll nichts verstellen
            return True
        return False


def stil_setzen(app, config):
    T.set_accent(config.get("akzent"))
    T.set_dark(stil.wants_dark(app, config.get("darstellung") or "hell"))
    icons._fertig.clear()
    app.setPalette(stil.dark_palette() if T.dark() else stil.light_palette())
    stil.checkbox_palette(app)
    app.setStyleSheet(T.css(stil.STYLE) + stil.combo_arrow_qss())


def _absturz(t, v, tb):
    text = "".join(traceback.format_exception(t, v, tb))
    try:
        ort = Config().dir / "fehler.log"
        with open(ort, "a", encoding="utf-8") as f:
            f.write(f"\n--- {datetime.now()} (Version {VERSION})\n{text}")
    except OSError:
        ort = "–"
    sys.stderr and sys.stderr.write(text)
    QMessageBox.critical(None, "Fehler", f"Es ist ein Fehler aufgetreten:\n\n{v}\n\nDetails stehen in:\n{ort}")


def app_vorbereiten(argv=None):
    app = QApplication.instance() or QApplication(argv or sys.argv)
    app.setApplicationName(APP_TITLE)
    QLocale.setDefault(QLocale(QLocale.German, QLocale.Austria))
    t = QTranslator(app)
    if t.load(str(ASSETS / "qtbase_de.qm")):
        app.installTranslator(t)
    app.setStyle("Fusion")
    for f in (ASSETS / "fonts").glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(f))
    app._feinschliff = _Feinschliff(app)
    app.installEventFilter(app._feinschliff)
    return app


def daten_erreichbar(config):
    """Fehlt der gewohnte Datenordner (z. B. Platte abgesteckt), nachfragen statt still leer anzufangen. → False = beenden"""
    while umzug.fehlt(config):
        b = QMessageBox(QMessageBox.Warning, "Deine Daten sind nicht erreichbar", f"Der Datenordner fehlt gerade:\n{config.get('data_dir')}\n\nLiegt er auf einer externen Platte oder in "
                        "einem Cloud-Ordner? Dann verbinde sie und versuche es nochmal.")
        nochmal, anderer = b.addButton("Nochmal versuchen", QMessageBox.AcceptRole), b.addButton("Anderen Ordner wählen …", QMessageBox.ActionRole)
        leer, aus = b.addButton("Leer neu anfangen", QMessageBox.DestructiveRole), b.addButton("Beenden", QMessageBox.RejectRole)
        b.setDefaultButton(nochmal)
        b.setEscapeButton(aus)
        b.exec()
        k = b.clickedButton()
        if k is aus:
            return False
        if k is leer:
            return True
        if k is anderer:
            p = QFileDialog.getExistingDirectory(None, "Ordner mit deinen Monetly-Daten")
            p = next((x for x in (Path(p), Path(p) / "Monetly-Daten", Path(p) / "Daten") if umzug.ist_monetly(x)), None) if p else None
            if p:
                config.set("data_dir", str(p))
                config.set("daten_ort", str(p))
            else:
                QMessageBox.information(None, "Monetly", "In diesem Ordner sind keine Monetly-Daten (gesucht wird „daten.db“).")
    return True


def run():
    app = app_vorbereiten()
    sys.excepthook = _absturz
    config = Config()
    stil_setzen(app, config)
    if not daten_erreichbar(config):
        return 0
    try:
        db = Database(config.get("data_dir"))
        config.set("daten_ort", config.get("data_dir"))
    except Exception as e:  # noqa: BLE001
        QMessageBox.critical(None, "Monetly", f"Die Daten lassen sich nicht öffnen:\n\n{e}\n\nOrdner: {config.get('data_dir')}")
        return 1
    win = MainWindow(config, db, BackupManager(db, config.get("backup_dir")))
    app.commitDataRequest.connect(lambda _m: win._sichern_still())      # Windows wird heruntergefahren
    win.show()
    win.nach_start()
    return app.exec()
