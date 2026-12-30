"""Hauptfenster und Programmstart."""
import sys
import traceback
from datetime import date, datetime

from PySide6.QtCore import QEvent, QLocale, QObject, QSize, Qt, QTimer, QTranslator
from PySide6.QtGui import QColor, QFont, QFontDatabase, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow, QMenu,
                               QMessageBox, QStackedWidget, QStyledItemDelegate, QToolButton, QVBoxLayout, QWidget)

from . import dialoge as D
from . import icons, kurse, stil
from . import rechnen as R
from . import theme as T
from .backup import BackupManager
from .core import APP_TITLE, ASSETS, VERSION, Config, Database
from .einstellungen import Einstellungen
from .fahrzeuge import Fahrzeuge
from .seiten import Buchungen, Dokumente, Einkommen, Fixkosten, Sparen, Uebersicht, Vermoegen
from .updater import Updater
from .widgets import fragen, knopf, liste_aus

# (Schlüssel, Name, Farbe) – #E74011 steht für die Akzentfarbe
NAV = [("uebersicht", "Übersicht", "#E74011"), ("buchungen", "Buchungen", "#2563eb"), ("einkommen", "Einkommen", "#16a34a"), ("fixkosten", "Fixkosten", "#db2777"),
       ("vermoegen", "Vermögen", "#7c3aed"), ("sparen", "Sparen & Budgets", "#d97706"), ("fahrzeuge", "Fahrzeuge", "#0891b2"), ("dokumente", "Dokumente", "#0f766e"),
       ("einstellungen", "Einstellungen", "#6b7280")]
GRUPPEN = {"uebersicht": "", "buchungen": "GELD", "vermoegen": "VERMÖGEN", "fahrzeuge": "FAHRZEUGE", "dokumente": "ABLAGE", "einstellungen": ""}
SYMBOLE = {"einkommen": "gehalt", "fixkosten": "wiederholen", "vermoegen": "verlauf", "sparen": "sparschwein", "fahrzeuge": "auto"}
SEITEN = dict(uebersicht=Uebersicht, buchungen=Buchungen, einkommen=Einkommen, fixkosten=Fixkosten, vermoegen=Vermoegen, sparen=Sparen, fahrzeuge=Fahrzeuge,
              dokumente=Dokumente, einstellungen=Einstellungen)


class MainWindow(QMainWindow):
    NAV = NAV

    def __init__(self, config, db, backup):
        super().__init__()
        self.config, self.db, self.backup = config, db, backup
        self.updater = Updater(config, self)
        self._zu = self._laedt_kurse = False
        self.resize(1400, 880)
        self._bauen()
        for taste, fn in (("Ctrl+K", self.suchen), ("Ctrl+S", self.jetzt_sichern), ("Ctrl+N", lambda: self.neue_buchung("ausgabe")),
                          ("Ctrl+T", self.neue_tankung), ("F5", self.geaendert)):
            QShortcut(QKeySequence(taste), self, activated=fn)
        self.updater.geaendert.connect(self._update_knopf)
        self.statusBar().showMessage(f"Daten: {db.data_dir}")

    def nach_start(self):
        """Alles, was nach dem Anzeigen im Hintergrund laufen darf (in Tests nicht aufgerufen)."""
        QTimer.singleShot(1500, self._auto_sicherung)
        QTimer.singleShot(2500, self.updater.beim_start)
        QTimer.singleShot(3000, lambda: self.kurse_laden(False))

    # ------------------------------------------------------------ Aufbau
    def _bauen(self):
        jahr = self.jahr_wahl.currentData() if hasattr(self, "jahr_wahl") else date.today().year
        jetzt = self.jetzt if hasattr(self, "jetzt") else "uebersicht"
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
        sl.addWidget(self.nav, 1)
        self.b_update = knopf("", self._update_klick, "import", "primary")
        self.b_update.hide()
        sl.addWidget(self.b_update)
        for t, s, fn, tip in (("  Suchen", "suche", self.suchen, "Überall suchen (Strg+K)"), ("  Importieren …", "import", self.importieren, "Auto-Kosten-Excel übernehmen"),
                              ("  Exportieren …", "export", self.exportieren, "Alle Daten als Excel-Datei")):
            sl.addWidget(knopf(t, fn, s, tip=tip))
        v = QLabel(f"Version {VERSION}")
        v.setObjectName("brandSub")
        sl.addWidget(v)
        self.stapel = QStackedWidget()
        self.stapel.setObjectName("content")
        self.seiten, self.zeilen, aus = {}, {}, self.config.get("nav_aus") or []
        for k, n, _c in NAV:
            self.seiten[k] = SEITEN[k](self)
            self.seiten[k].faerben()
            self.stapel.addWidget(self.seiten[k])
            if GRUPPEN.get(k):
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
        self.nav.setCurrentRow(self.zeilen[jetzt])
        self._sicher_tip()
        self._update_knopf()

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

    def go(self, ziel):
        """Zu einem Bereich springen: 'fixkosten' oder (Bereich, Zusatz)."""
        k, x = ziel if isinstance(ziel, tuple) else (ziel, None)
        if k == "buchung":
            return self.buchung_oeffnen(x)
        if k == "fix":
            return self.dialog(D.FixDialog(self, self.db, x))
        if k == "wert":
            return self.dialog(D.WertDialog(self, self.db, id_=x))
        s = self.seiten[k]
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
        R.verlauf_merken(self.db)
        self.refresh()

    # ------------------------------------------------------------ Aktionen
    def dialog(self, d):
        if d.exec():
            self.geaendert()
            return True
        return False

    def neu_menue(self):
        return [("Ausgabe", "ausgaben", lambda: self.neue_buchung("ausgabe")), ("Einnahme", "einnahmen", lambda: self.neue_buchung("einnahme")),
                ("Tanken", "zapfsaeule", self.neue_tankung), ("Sparen", "sparschwein", lambda: self.neue_buchung("sparen")),
                ("Umbuchung zwischen Konten", "tauschen", lambda: self.neue_buchung("umbuchung"))]

    def neue_buchung(self, art, vorgabe=None, service=False):
        self.dialog(D.BuchungDialog(self, self.db, art, vorgabe=vorgabe, service=service))

    def neue_tankung(self, fz=None):
        if not self.db.wert("SELECT COUNT(*) FROM fahrzeuge WHERE archiv=0"):
            QMessageBox.information(self, "Noch kein Fahrzeug", "Lege zuerst ein Fahrzeug an.")
            if not self.dialog(D.FahrzeugDialog(self, self.db)):
                return
        self.dialog(D.TankDialog(self, self.db, fz))

    def buchung_oeffnen(self, i):
        t = self.db.wert("SELECT id FROM tankungen WHERE buchung_id=?", (i,))
        if t:
            self.dialog(D.TankDialog(self, self.db, id_=t))
        elif self.db.wert("SELECT 1 FROM buchungen WHERE id=?", (i,)):
            self.dialog(D.BuchungDialog(self, self.db, id_=i))

    def buchung_menue(self, m, ids):
        q = ",".join("?" * len(ids))
        if len(ids) == 1:
            m.addAction(icons.icon("stift", "#6b7280", 16), "Bearbeiten …", lambda: self.buchung_oeffnen(ids[0]))
            if not self.db.wert("SELECT 1 FROM tankungen WHERE buchung_id=?", (ids[0],)):
                m.addAction(icons.icon("kopieren", "#6b7280", 16), "Als Vorlage für neue Buchung …", lambda: self._kopie(ids[0]))
        arten = {r["art"] for r in self.db.all(f"SELECT DISTINCT art FROM buchungen WHERE id IN ({q})", ids)}
        if len(arten) == 1 and arten <= {"ausgabe", "einnahme"}:
            art = arten.pop()
            u = QMenu("Kategorie", m)
            u.setIcon(icons.icon("tag", "#6b7280", 16))
            for i, n, s, f in liste_aus(self.db, "kategorien", None, "art=?", (art,)):
                u.addAction(icons.icon(s, f, 16), n.replace("&", "&&")).triggered.connect(lambda _=0, i=i: self._setzen(ids, "kategorie_id", i))
            m.addMenu(u)
        if arten <= {"ausgabe", "einnahme"} and not self.db.wert(f"SELECT 1 FROM tankungen WHERE buchung_id IN ({q})", ids):
            u = QMenu("Fahrzeug", m)
            u.setIcon(icons.icon("auto", "#6b7280", 16))
            u.addAction("Kein Fahrzeug").triggered.connect(lambda: self._setzen(ids, "fahrzeug_id", None))
            for i, n, s, f in liste_aus(self.db, "fahrzeuge"):
                u.addAction(icons.icon(s or "auto", f, 16), n.replace("&", "&&")).triggered.connect(lambda _=0, i=i: self._setzen(ids, "fahrzeug_id", i))
            m.addMenu(u)
        m.addAction(icons.icon("kalender", "#6b7280", 16), "Datum setzen …", lambda: self._datum(ids))
        m.addSeparator()
        m.addAction(icons.icon("papierkorb", "#dc2626", 16), "Löschen …", lambda: self.buchungen_loeschen(ids))

    def _kopie(self, i):
        r = dict(self.db.one("SELECT * FROM buchungen WHERE id=?", (i,)))
        for k in ("id", "datum", "km", "fixkosten_id"):
            r.pop(k)
        self.neue_buchung(r["art"], r)

    def _setzen(self, ids, spalte, wert):
        with self.db.con:
            for i in ids:
                self.db._save("buchungen", {spalte: wert}, i)
                if spalte == "fahrzeug_id":                       # verknüpfte Service-Arbeit zieht mit um
                    if wert is None:
                        self.db.con.execute("DELETE FROM service WHERE buchung_id=?", (i,))
                    else:
                        self.db.con.execute("UPDATE service SET fahrzeug_id=? WHERE buchung_id=?", (wert, i))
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
                    self.db.con.execute("UPDATE service SET datum=? WHERE buchung_id=?", (f.iso(), i))
            self.geaendert()

    def buchungen_loeschen(self, ids):
        q = ",".join("?" * len(ids))
        n = self.db.wert(f"SELECT COUNT(*) FROM dateien WHERE buchung_id IN ({q})", ids)
        s = self.db.wert(f"SELECT COUNT(*) FROM service WHERE buchung_id IN ({q})", ids)
        dazu = [x for x in (f"{n} angehängte Dateien" if n else "", f"{s} verknüpfte Service-Einträge" if s else "") if x]
        if fragen(self, "Löschen", f"{len(ids)} Buchung(en) löschen?" + (f"\n\nDabei verschwinden auch {' und '.join(dazu)}." if dazu else "")):
            self.db.buchung_loeschen(ids)
            self.geaendert()

    def suchen(self):
        D.SucheDialog(self).exec()

    def importieren(self):
        f = D.datei_waehlen(self)
        if f:
            try:
                d = D.ImportDialog(self, f)
            except Exception as e:  # noqa: BLE001
                QMessageBox.warning(self, "Excel importieren", f"Diese Datei lässt sich nicht lesen:\n{e}")
                return
            if self.dialog(d):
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
        r = self.db.all("SELECT id, kuerzel FROM werte WHERE archiv=0 AND kuerzel IS NOT NULL")
        if self._zu or self._laedt_kurse or not r:
            return
        z = self.config.get("kurse_zuletzt")
        if not von_hand and z and (datetime.now() - datetime.fromisoformat(z)).total_seconds() < 6 * 3600:
            return
        liste = [(x["id"], x["kuerzel"]) for x in r]
        self._laedt_kurse = True
        self.statusBar().showMessage("Kurse werden geladen …")

        def da(erg):
            self._laedt_kurse = False
            if self._zu:
                return
            gut, schlecht = erg
            for i, k in gut.items():
                self.db.save("werte", k, i)
            if gut:
                self.config.set("kurse_zuletzt", datetime.now().isoformat(timespec="seconds"))
            self.statusBar().showMessage(f"{len(gut)} Kurse aktualisiert" + (f", nicht erreichbar: {', '.join(schlecht)}" if schlecht else ""), 10000)
            if self.jetzt in ("vermoegen", "uebersicht"):
                self.geaendert()
            else:
                R.verlauf_merken(self.db)

        def panne(t):
            self._laedt_kurse = False
            self.statusBar().showMessage(t, 10000)
        kurse.im_hintergrund(self, lambda: kurse.alle_laden(liste), da, panne)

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
        if not fragen(self, "Update installieren", f"Monetly sichert deine Daten, schließt sich, installiert Version {self.updater.info['version']} und "
                      "startet danach neu.", "Jetzt installieren"):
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
        self.b_sich.setToolTip(f"Jetzt sichern (Strg+S)\nLetzte Sicherung: {t.replace('T', ' ')[:16] if t else 'noch keine'}\n\n"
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


def run():
    app = app_vorbereiten()
    sys.excepthook = _absturz
    config = Config()
    stil_setzen(app, config)
    try:
        db = Database(config.get("data_dir"))
    except Exception as e:  # noqa: BLE001
        QMessageBox.critical(None, "Monetly", f"Die Daten lassen sich nicht öffnen:\n\n{e}\n\nOrdner: {config.get('data_dir')}")
        return 1
    win = MainWindow(config, db, BackupManager(db, config.get("backup_dir")))
    app.commitDataRequest.connect(lambda _m: win._sichern_still())      # Windows wird heruntergefahren
    win.show()
    win.nach_start()
    return app.exec()
