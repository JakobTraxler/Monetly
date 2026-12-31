"""Einstellungen: Darstellung, Kategorien, Daten & Sicherung, Versionen."""
import threading
from pathlib import Path

from PySide6.QtCore import QObject, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (QApplication, QCheckBox, QColorDialog, QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QListWidget, QListWidgetItem,
                               QMessageBox, QProgressBar, QTabWidget, QTextBrowser, QToolButton, QVBoxLayout, QWidget)

from . import dialoge as D
from . import handy, icons, ki, umzug
from . import theme as T
from .changelog import VERSIONEN
from .core import VERSION, euro
from .widgets import Liste, Seite, SymbolDialog, farbpunkt, fragen, karte, knopf, label, leeren, neu_knopf, rollflaeche


class Einstellungen(Seite):
    def __init__(self, main):
        super().__init__(main, "einstellungen", "Einstellungen", "Alles hier gilt sofort.")
        self.t = QTabWidget()
        self.v.addWidget(self.t, 1)
        for n, fn in (("Darstellung", self._darstellung), ("Kategorien", self._kategorien), ("Belege lesen", self._belege), ("Daten & Sicherung", self._daten), ("Versionen", self._versionen)):
            w = QWidget()
            v = QVBoxLayout(w)
            v.setContentsMargins(0, 12, 8, 0)
            v.setSpacing(10)
            fn(v)
            self.t.addTab(rollflaeche(w) if n != "Kategorien" else w, n.replace("&", "&&"))
        main.updater.geaendert.connect(self._update_stand)

    # ------------------------------------------------------------ Darstellung
    def _darstellung(self, v):
        c = self.main.config
        f, k = karte("Farbe")
        h = QHBoxLayout()
        for n, farbe in T.SCHEMES:
            b = QToolButton()
            b.setObjectName("swatch")
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setIcon(farbpunkt(farbe, 26))
            b.setIconSize(QSize(26, 26))
            b.setText(n)
            b.clicked.connect(lambda _=0, x=farbe: self._akzent(x))
            h.addWidget(b)
        h.addWidget(knopf("Eigene …", self._eigene))
        h.addStretch()
        k.addLayout(h)
        v.addWidget(f)
        f, k = karte("Hell oder dunkel")
        self.modus = QComboBox()
        for a, t in (("hell", "Hell"), ("dunkel", "Dunkel"), ("system", "Wie am Computer eingestellt")):
            self.modus.addItem(t, a)
        self.modus.setCurrentIndex(max(0, self.modus.findData(c.get("darstellung", "hell"))))
        self.modus.setMaximumWidth(300)
        self.modus.activated.connect(lambda _: (c.set("darstellung", self.modus.currentData()), self.main.aussehen()))
        k.addWidget(self.modus)
        v.addWidget(f)
        f, k = karte("Menü")
        k.addWidget(label("Klick auf einen Bereich ändert Symbol und Farbe. Ein- und ausblenden und ordnen kannst du alles mit „Bearbeiten“ links in der Seitenleiste.", "hint", True))
        self.g_nav = QGridLayout()
        k.addLayout(self.g_nav)
        h = QHBoxLayout()
        h.addWidget(knopf("Seitenleiste bearbeiten …", self.main.leiste_bearbeiten, "stift"))
        h.addWidget(knopf("Menü zurücksetzen", self._nav_standard))
        h.addStretch()
        k.addLayout(h)
        v.addWidget(f)
        f, k = karte("Fotos")
        q = QCheckBox("Fotos beim Hinzufügen verkleinern (empfohlen, sonst werden die Sicherungen sehr groß)")
        q.setChecked(bool(c.get("fotos_klein", True)))
        q.toggled.connect(lambda an: c.set("fotos_klein", an))
        k.addWidget(q)
        k.addWidget(label("Die Originale auf deinem Computer oder Handy bleiben unverändert.", "hint"))
        self.l_handy = label("", umbruch=True)
        k.addWidget(self.l_handy)
        h = QHBoxLayout()
        h.addWidget(knopf("Handy-Ordner einrichten …", lambda: self.main.go(("handy", None)), "ordner"))
        self.b_handy = knopf("Nicht mehr verwenden", lambda: (c.set("handy_ordner", None), self.refresh()))
        h.addWidget(self.b_handy)
        h.addStretch()
        k.addLayout(h)
        v.addWidget(f)
        v.addStretch()

    # ------------------------------------------------------------ Belege lesen
    def _belege(self, v):
        c = self.main.config
        f, k = karte("Tankbelege und Tachofotos", "bild")
        k.addWidget(label("Hängst du beim Tanken ein Foto an, liest Monetly Datum, Liter, Preis, Betrag und Tankstelle oder den km-Stand und schlägt sie vor. Eingetragen wird erst mit "
                          "„Übernehmen“. Dafür reicht die Texterkennung, die dein Computer schon mitbringt.", umbruch=True))
        q = QCheckBox("Fotos beim Tanken lesen")
        q.setChecked(bool(c.get("belege_lesen", True)))
        q.toggled.connect(lambda an: c.set("belege_lesen", an))
        k.addWidget(q)
        v.addWidget(f)
        f, k = karte("KI für schwierige Fotos und Kontoauszüge (freiwillig)", "blitz")
        k.addWidget(label("Zerknitterte Belege und Tachos liest eine KI besser. Sie läuft nur auf diesem Computer, deine Fotos und Umsätze bleiben hier. Gefragt wird sie nur, wenn die normale "
                          "Texterkennung nicht sicher ist. Beim Kontoauszug schlägt sie Kategorien für Unbekanntes und lesbare Namen vor. Monetly funktioniert auch ohne sie.", umbruch=True))
        self.l_ki = label("", "infoText", True)
        k.addWidget(self.l_ki)
        h = QHBoxLayout()
        self.b_ki = knopf("KI einrichten …", self._ki)
        self.q_ki = QCheckBox("KI verwenden")
        self.q_ki.toggled.connect(lambda an: ki.eingerichtet() and ki.merken(an=an))
        self.b_ki_weg = knopf("KI löschen …", self._ki_weg, "papierkorb")
        self.b_quittly = knopf("KI von Quittly verwenden", self._ki_quittly, "haken")
        for w in (self.b_ki, self.b_quittly, self.q_ki, self.b_ki_weg):
            h.addWidget(w)
        h.addStretch()
        k.addLayout(h)
        v.addWidget(f)
        v.addStretch()
        self.main.ki_lauf.geaendert.connect(self._ki_stand)
        self._ki_stand()

    def _ki_stand(self):
        da, fremd, laeuft = ki.eingerichtet(), ki.von_quittly(), self.main.ki_lauf.laeuft
        name = next((m[1] for m in ki.MODELLE if m[0] == ki.modell()), ki.modell() or "")
        self.l_ki.setText("Die KI wird im Hintergrund geladen. Du kannst normal weiterarbeiten." if laeuft else
                          f"Monetly verwendet die KI von Quittly, Modell „{name}“." if da and fremd else f"Eingerichtet, Modell „{name}“." if da else
                          "Die KI von Quittly ist nicht mehr da. Monetly arbeitet ohne KI weiter." if fremd else
                          "Nicht eingerichtet, es wird nichts geladen." + (" Die KI von Quittly ist schon auf diesem Computer, Monetly kann sie ohne Download mitbenutzen." if ki.quittly_modell() else ""))
        self.b_ki.setText("Download anzeigen …" if laeuft else "Eigene KI einrichten …" if fremd else "Anderes Modell …" if da else "KI einrichten …")
        self.b_quittly.setVisible(not fremd and not laeuft and bool(ki.quittly_modell()))
        self.q_ki.setVisible(da and not laeuft)
        self.q_ki.setChecked(ki.aktiv())
        self.b_ki_weg.setText(" Nicht mehr verwenden" if fremd else " KI löschen …")
        self.b_ki_weg.setVisible(not laeuft and ki.ordner().exists())

    def _ki(self):
        KiDialog(self.main).exec()
        self._ki_stand()

    def _ki_quittly(self):
        quittly_verwenden(self)
        self._ki_stand()

    def _ki_weg(self):
        if ki.von_quittly():                    # nur die Verbindung lösen, in Quittly bleibt alles
            ki.entfernen()
            self._ki_stand()
        elif fragen(self, "KI löschen", "Programm und Modell von diesem Computer löschen? Deine Daten in Monetly bleiben unverändert."):
            QApplication.setOverrideCursor(Qt.WaitCursor)
            ok = ki.entfernen()
            QApplication.restoreOverrideCursor()
            if not ok:
                QMessageBox.warning(self, "KI löschen", f"Ein Teil ließ sich nicht löschen. Starte den Computer neu und versuche es nochmal.\nOrdner: {ki.ordner()}")
            self._ki_stand()

    def _akzent(self, x):
        self.main.config.set("akzent", x)
        self.main.aussehen()

    def _eigene(self):
        c = QColorDialog.getColor(QColor(T.accent()), self, "Eigene Farbe")
        if c.isValid():
            self._akzent(c.name())

    def _nav_knoepfe(self):
        leeren(self.g_nav)
        for i, (k, n, _c) in enumerate(self.main.NAV):
            b = knopf("  " + n, lambda k=k: self._nav_symbol(k))
            b.setIcon(icons.icon(self.main.nav_symbol(k), self.main.nav_farbe(k), 18))
            b.setStyleSheet("text-align:left")
            self.g_nav.addWidget(b, i // 4, i % 4)

    def _nav_symbol(self, k):
        d = SymbolDialog(self, self.db, self.main.nav_symbol(k), self.main.nav_farbe(k))
        if d.exec():
            alle = dict(self.main.config.get("nav") or {})
            alle[k] = [d.symbol, d.farbe]
            self.main.config.set("nav", alle)
            self.main.aussehen()

    def _nav_standard(self):
        for k in ("nav", "nav_aus", "nav_reihe"):
            self.main.config.set(k, None)
        self.main.aussehen()

    # ------------------------------------------------------------ Kategorien
    def _kategorien(self, v):
        h = QHBoxLayout()
        h.addWidget(neu_knopf([("Ausgaben-Kategorie", "ausgaben", lambda: self.main.dialog(D.KategorieDialog(self, self.db))),
                               ("Einnahmen-Kategorie", "einnahmen", lambda: self.main.dialog(D.KategorieDialog(self, self.db, art="einnahme")))]))
        h.addWidget(label("Eigene Symbole, Farben und Budgets. Konten legst du unter „Vermögen“ an.", "hint"))
        h.addStretch()
        v.addLayout(h)
        h = QHBoxLayout()
        self.l_auf = label("Die alte Kategorie „Fahrzeug: Fixkosten“ passt besser aufgeteilt in Versicherung, Mitgliedschaften und Vignette.", "infoText", True)
        self.b_auf = knopf("Vorschlag ansehen …", lambda: self.main.dialog(AufteilenDialog(self, self.db)))
        h.addWidget(self.l_auf, 1)
        h.addWidget(self.b_auf)
        v.addLayout(h)
        self.l_kat = Liste(self.main.config, "kategorien", [("name", "Name", 280), ("art", "Für", 120), ("budget", "Budget pro Monat", 150), ("n", "Buchungen", 110),
                                                            ("an", "Status", 140)], self._katmenue, dehnen="name")
        self.l_kat.sortiere("name", False)
        self.l_kat.geoeffnet.connect(lambda i: self.main.dialog(D.KategorieDialog(self, self.db, i)))
        v.addWidget(self.l_kat, 1)

    def _katmenue(self, m, ids):
        if len(ids) == 1:
            m.addAction("Bearbeiten …", lambda: self.l_kat.geoeffnet.emit(ids[0]))
            m.addAction("Löschen …", lambda: self._kat_weg(ids[0]))

    def _kat_weg(self, i):
        n = self.db.wert("SELECT (SELECT COUNT(*) FROM buchungen WHERE kategorie_id=?) + (SELECT COUNT(*) FROM fixkosten WHERE kategorie_id=?)", (i, i))
        if n:
            QMessageBox.information(self, "Kategorie wird verwendet", f"Diese Kategorie steckt in {n} Einträgen. Du kannst sie unter „Bearbeiten“ aus der Auswahl "
                                    "nehmen, dann bleiben die alten Einträge richtig zugeordnet.")
        elif fragen(self, "Kategorie löschen", "Diese Kategorie löschen?"):
            self.db.run("DELETE FROM kategorien WHERE id=?", (i,))
            self.main.geaendert()

    # ------------------------------------------------------------ Daten & Sicherung
    def _daten(self, v):
        f, k = karte("Sicherung")
        k.addWidget(label("Beim Schließen und einmal am Tag wird automatisch eine ZIP mit allem erstellt: Daten, Belege, Fotos und eigene Symbole. "
                          "Aufgehoben werden die letzten 3 und ein Stand pro Monat (12 Monate).", umbruch=True))
        self.l_ort = label("", "hint", True)
        k.addWidget(self.l_ort)
        h = QHBoxLayout()
        h.addWidget(knopf("Jetzt sichern", self.main.jetzt_sichern, "speichern"))
        h.addWidget(knopf("Ordner öffnen", lambda: self._ordner(self.main.backup.dir), "ordner"))
        h.addWidget(knopf("Anderer Ordner …", self._backup_ordner))
        h.addStretch()
        k.addLayout(h)
        v.addWidget(f)
        f, k = karte("Wiederherstellen")
        k.addWidget(label("Der jetzige Stand wird vorher gesichert, es geht also nichts verloren.", "hint"))
        self.l_back = QListWidget()
        self.l_back.setMinimumHeight(190)
        k.addWidget(self.l_back)
        h = QHBoxLayout()
        h.addWidget(knopf("Ausgewählte wiederherstellen …", self._zurueck, "zurueck"))
        h.addWidget(knopf("Aus anderer ZIP …", self._andere_zip, "ordner"))
        h.addStretch()
        k.addLayout(h)
        v.addWidget(f)
        f, k = karte("Datenordner")
        self.l_daten = label("", umbruch=True)
        k.addWidget(self.l_daten)
        h = QHBoxLayout()
        h.addWidget(knopf("Ordner öffnen", lambda: self._ordner(self.db.data_dir), "ordner"))
        h.addWidget(knopf("Anderer Ordner …", self._daten_ordner))
        h.addStretch()
        k.addLayout(h)
        k.addWidget(label("Beim Wechseln kopiert Monetly alles in den neuen Ordner. Der alte bleibt stehen, bis du ihn selbst löschst.", "hint", True))
        v.addWidget(f)
        v.addStretch()

    def _ordner(self, p):
        Path(p).mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))

    def _daten_ordner(self):
        p = QFileDialog.getExistingDirectory(self, "Neuer Ordner für deine Daten", str(self.db.data_dir.parent))
        if p:
            self.daten_nach(p)

    def daten_nach(self, p):
        """Datenordner wechseln: vorhandene Monetly-Daten öffnen oder die jetzigen dorthin kopieren. → True, wenn umgestellt wurde"""
        main, alt = self.main, self.db.data_dir
        try:
            ziel, art = umzug.ziel_pruefen(p, alt, main.backup.dir)
        except (umzug.UmzugFehler, OSError) as e:
            QMessageBox.warning(self, "Ordner nicht geeignet", str(e))
            return False
        wolke = ("\n\nAchtung, das ist ein Cloud-Ordner: Ist Monetly auf zwei Computern gleichzeitig offen, können Daten verloren gehen. Für die Cloud ist der Ordner für Sicherungen besser."
                 if umzug.in_wolke(ziel) else "")
        if art == "vorhanden":
            text, ja = f"In diesem Ordner sind schon Monetly-Daten:\n{ziel}\n\nSollen sie geöffnet werden? Deine jetzigen Daten bleiben unverändert im alten Ordner.", "Diese Daten öffnen"
        else:
            text, ja = f"Alle Daten, Belege und Fotos kommen nach:\n{ziel}\n\nVorher wird eine Sicherung gemacht. Der alte Ordner bleibt stehen.", "Dorthin wechseln"
        if not fragen(self, "Datenordner wechseln", text + wolke, ja):
            return False
        QApplication.setOverrideCursor(Qt.WaitCursor)
        fehler = None
        try:
            if main.backup.has_data():
                main.backup.run()
            if art == "leer":
                umzug.kopieren(self.db, ziel)
            main.daten_wechseln(ziel)
        except Exception as e:  # noqa: BLE001 – hier darf nichts verloren gehen, der alte Ordner bleibt in Verwendung
            fehler = str(e)
        QApplication.restoreOverrideCursor()
        if fehler:
            QMessageBox.warning(main, "Datenordner wechseln", f"{fehler}\n\nEs wurde nichts umgestellt, deine Daten liegen weiter hier:\n{main.db.data_dir}")
            return False
        QMessageBox.information(main, "Datenordner gewechselt", f"Monetly verwendet jetzt:\n{ziel}\n\nDer alte Ordner ist noch da:\n{alt}")
        return True

    def _backup_ordner(self):
        p = QFileDialog.getExistingDirectory(self, "Ordner für Sicherungen", str(self.main.backup.dir))
        if not p:
            return
        if Path(p).resolve() == self.db.data_dir.resolve() or self.db.data_dir.resolve() in Path(p).resolve().parents:
            QMessageBox.warning(self, "Ordner nicht geeignet", "Die Sicherung soll nicht im Datenordner selbst liegen. Bitte einen anderen Ordner wählen.")
            return
        self.main.config.set("backup_dir", p)
        self.main.backup.set_dir(p)
        self.refresh()

    def _zurueck(self):
        it = self.l_back.currentItem()
        if it:
            self._einspielen(it.data(Qt.UserRole), it.text())

    def _andere_zip(self):
        f, _ = QFileDialog.getOpenFileName(self, "Sicherung wählen", str(self.main.backup.dir), "Monetly-Sicherung (*.zip)")
        if f:
            self._einspielen(f, Path(f).name)

    def _einspielen(self, pfad, name):
        if not fragen(self, "Wiederherstellen", f"Alle Daten durch die Sicherung „{name}“ ersetzen?", "Wiederherstellen"):
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            n = self.main.backup.restore(pfad)
            fehler = None
        except Exception as e:  # noqa: BLE001
            fehler = str(e)
        QApplication.restoreOverrideCursor()
        self.main.geaendert()
        if fehler:
            QMessageBox.critical(self, "Wiederherstellen fehlgeschlagen", fehler)
        else:
            QMessageBox.information(self, "Wiederhergestellt", f"Alles ist wieder da, dazu {n} Dateien.")

    # ------------------------------------------------------------ Versionen
    def _versionen(self, v):
        f, k = karte("Updates")
        self.l_upd = label("", umbruch=True)
        k.addWidget(self.l_upd)
        h = QHBoxLayout()
        self.b_such = knopf("Jetzt nach Updates suchen", self.main.updater.suchen, "wiederholen")
        self.b_inst = knopf("Jetzt installieren", self.main.update_installieren, "import", "primary")
        self.b_web = knopf("Auf GitHub öffnen", self.main.updater.seite_oeffnen, "link")
        for b in (self.b_such, self.b_inst, self.b_web):
            h.addWidget(b)
        h.addStretch()
        k.addLayout(h)
        q = QCheckBox("Neue Versionen automatisch von GitHub herunterladen")
        q.setChecked(self.main.updater.automatisch())
        q.toggled.connect(lambda an: self.main.config.set("update_auto", an))
        k.addWidget(q)
        k.addWidget(label("Installiert wird erst, wenn du es bestätigst. Deine Daten bleiben dabei unverändert.", "hint"))
        v.addWidget(f)
        f, k = karte("Versionsverlauf")
        b = QTextBrowser()
        b.setMinimumHeight(300)
        b.setHtml("".join(f"<h3>{ve} · {t}</h3><p>{d}</p><ul>{''.join(f'<li>{p}</li>' for p in pk)}</ul>" for ve, d, t, pk in VERSIONEN))
        k.addWidget(b)
        v.addWidget(f)
        v.addStretch()
        self._update_stand()

    def _update_stand(self):
        u = self.main.updater
        neu = (u.info or {}).get("version", "")
        self.l_upd.setText({"": f"Du hast Version {VERSION}.", "suche": "Suche läuft …", "aktuell": f"Du hast die neueste Version ({VERSION}).",
                            "laedt": f"Version {neu} wird heruntergeladen: {u.prozent} %", "bereit": f"Version {neu} ist geladen und geprüft.",
                            "neu": f"Version {neu} ist auf GitHub verfügbar. Dieses Monetly ist nicht installiert, darum bitte dort laden.",
                            "fehler": u.text}[u.stand])
        self.b_such.setEnabled(u.stand not in ("suche", "laedt"))
        self.b_inst.setVisible(u.stand == "bereit")

    # ------------------------------------------------------------
    def refresh(self):
        self._nav_knoepfe()
        p = handy.ordner(self.main.config)
        self.l_handy.setText(f"Fotos vom Handy: {p}" if p else "Fotos vom Handy: Noch kein Ordner gewählt. In einen Cloud-Ordner gelegte Fotos kannst du hier am Computer zuordnen.")
        self.b_handy.setVisible(bool(p))
        for w in (self.l_auf, self.b_auf):
            w.setVisible(bool(AufteilenDialog.offen(self.db)))
        self.l_kat.fuellen([(r["id"], dict(
            name=(r["name"], r["name"].lower(), r["farbe"], r["symbol"]), art="Einnahme" if r["art"] == "einnahme" else "Ausgabe", n=(str(r["n"]), r["n"]),
            budget=(euro(r["budget"]) if r["budget"] else "", r["budget"] or 0), an="ausgeblendet" if r["archiv"] else "aktiv"))
            for r in self.db.all("SELECT k.*, (SELECT COUNT(*) FROM buchungen b WHERE b.kategorie_id=k.id) n FROM kategorien k")])
        t = self.main.backup.last_backup_time()
        self.l_ort.setText(f"Ordner: {self.main.backup.dir}\nLetzte Sicherung: {t.replace('T', ' ')[:16] if t else 'noch keine'}")
        self.l_daten.setText(str(self.db.data_dir))
        self.l_back.clear()
        for z, p, art in self.main.backup.list_backups():
            mb = f"{max(p.stat().st_size / 1e6, 0.1):.1f}".replace(".", ",")
            it = QListWidgetItem(icons.icon("speichern", "#6b7280", 16),
                                 f"{z:%d.%m.%Y}   ·   {'Monatsstand' if art == 'Monat' else 'Tagesstand'}   ·   {mb} MB")
            it.setData(Qt.UserRole, str(p))
            self.l_back.addItem(it)


def quittly_verwenden(parent):
    """Auf die KI von Quittly umstellen. → True, wenn es geklappt hat"""
    if ki.eingerichtet() and not ki.von_quittly() and not fragen(parent, "KI von Quittly verwenden", "Die eigene KI von Monetly wird dabei gelöscht, das spart Platz. Weiter?", "Verwenden"):
        return False
    try:
        ki.quittly_nutzen()
        return True
    except (ki.KiFehler, OSError) as e:
        QMessageBox.warning(parent, "KI von Quittly verwenden", str(e))
        return False


class KiLauf(QObject):
    """Der Download der KI. Gehört zum Hauptfenster und läuft weiter, wenn das Einrichten-Fenster zu ist; Anzeige unten in der Statusleiste."""
    fortschritt = Signal(str, object)
    fertig = Signal(str)                        # Fehlertext oder leer
    geaendert = Signal()

    def __init__(self, main):
        super().__init__(main)
        self.main, self.laeuft, self.stopp, self.text, self.anteil = main, False, False, "", None
        self.leiste = QWidget()
        h = QHBoxLayout(self.leiste)
        h.setContentsMargins(0, 0, 8, 0)
        self.l_text = label("", "hint")
        self.balken = QProgressBar()
        self.balken.setTextVisible(False)
        self.balken.setFixedWidth(140)
        self.b_auf = knopf("Anzeigen", lambda: KiDialog(main).exec())
        self.b_zu = knopf("Abbrechen", self._knopf)
        for w in (self.l_text, self.balken, self.b_auf, self.b_zu):
            h.addWidget(w)
        main.statusBar().addPermanentWidget(self.leiste)
        self.leiste.hide()
        self.fortschritt.connect(self._fortschritt)
        self.fertig.connect(self._fertig)

    def start(self, modell):
        if self.laeuft:
            return
        self.stopp, self.laeuft = False, True
        self.b_zu.setText("Abbrechen")
        self.b_zu.setEnabled(True)
        self.balken.show()
        self.leiste.show()
        self._fortschritt("Download startet …", None)
        self.geaendert.emit()

        def lauf():
            try:
                ki.einrichten(modell, lambda t, a: self._sicher(self.fortschritt, t, a), lambda: self.stopp)
                fehler = ""
            except ki.Abbruch:
                fehler = "Abgebrochen. Beim nächsten Mal geht es dort weiter."
            except Exception as e:  # noqa: BLE001
                fehler = str(e) or "Das hat nicht geklappt."
            self._sicher(self.fertig, fehler)
        threading.Thread(target=lauf, daemon=True).start()

    def abbrechen(self):
        if self.laeuft:
            self.stopp = True
            self.b_zu.setEnabled(False)
            self.fortschritt.emit("Wird abgebrochen …", None)

    def _knopf(self):
        if self.laeuft:
            self.abbrechen()
        else:
            self.leiste.hide()

    @staticmethod
    def _sicher(signal, *a):
        try:
            signal.emit(*a)
        except RuntimeError:                    # Monetly schon beendet
            pass

    def _fortschritt(self, t, a):
        if self.stopp:
            t, a = "Wird abgebrochen …", None
        self.text, self.anteil = t, a
        self.l_text.setText("KI: " + t)
        self.balken.setRange(0, 0 if a is None else 1000)
        if a is not None:
            self.balken.setValue(round(a * 1000))

    def _fertig(self, fehler):
        self.laeuft = False
        self.text = fehler or "Fertig. Die KI hilft ab jetzt bei schwierigen Fotos und beim Kontoauszug."
        self.l_text.setText("KI: " + self.text)
        self.balken.hide()
        self.b_zu.setText("Schließen")
        self.b_zu.setEnabled(True)
        self.geaendert.emit()


class KiDialog(D.Dlg):
    """Vor dem Laden klar zeigen, was kommt. Der Download selbst läuft in KiLauf, das Fenster darf dabei zugehen."""

    def __init__(self, main):
        super().__init__(main, "KI einrichten (freiwillig)", "blitz", breite=620)
        h, self.lauf = ki.hardware(), main.ki_lauf
        self.geht = not h["grund"] and h["platte"] > 8
        self.aussen.addWidget(label("Monetly funktioniert auch ohne KI. Sie hilft nur bei schwer lesbaren Fotos und beim Sortieren vom Kontoauszug. Geladen wird erst, wenn du unten auf "
                                    "„Laden“ klickst, und du kannst sie jederzeit wieder löschen.", umbruch=True))
        self.quittly = knopf("KI von Quittly verwenden (kein Download)", self._quittly, "haken", "primary")
        self.quittly.setVisible(bool(ki.quittly_modell()) and not ki.von_quittly() and not self.lauf.laeuft)
        self.aussen.addWidget(self.quittly)
        gr = f"{h['grafik']} mit {h['vram']:.0f} GB" if h["grafik"] else "keine passende Grafikkarte gefunden"
        self.aussen.addWidget(label(f"Dein Computer: {h['ram']:.0f} GB Arbeitsspeicher, {gr}, {h['platte']:.0f} GB frei.", "hint", True))
        self.modell = QComboBox()
        for k, n, _g, t, _v in ki.MODELLE:
            self.modell.addItem(f"{n}: {t}", k)
        self.modell.setCurrentIndex(self.modell.findData(ki.empfehlung(h)))
        self.modell.currentIndexChanged.connect(self._groesse)
        self.form.addRow("Modell", self.modell)
        self.gross = label("", umbruch=True)
        self.aussen.addWidget(self.gross)
        if not h["grafik"]:
            self.aussen.addWidget(label("Ohne Grafikkarte dauert ein Foto etwa ein bis drei Minuten.", "hint", True))
        self.balken = QProgressBar()
        self.balken.setTextVisible(False)
        self.text = label(h["grund"] or ("" if self.geht else "Es sind zu wenig Gigabyte frei (mindestens 8)."), "hint" if self.geht else "warnBox", True)
        self.text.setVisible(bool(self.text.text()))
        self.aussen.addWidget(self.balken)
        self.aussen.addWidget(self.text)
        r = QHBoxLayout()
        r.addStretch()
        self.los = knopf("Laden", self._start, "export", "" if self.quittly.isVisibleTo(self) else "primary")
        self.ab = knopf("Abbrechen", self.lauf.abbrechen)
        self.zu = knopf("Nicht einrichten", self.reject)
        for w in (self.los, self.ab, self.zu):
            r.addWidget(w)
        self.aussen.addLayout(r)
        self.lauf.fortschritt.connect(self._fortschritt)
        self.lauf.fertig.connect(self._fertig)
        self._groesse()
        self._sicht()
        if self.lauf.laeuft:
            self._fortschritt(self.lauf.text, self.lauf.anteil)

    def _groesse(self, *_):
        gb = next(m[2] for m in ki.MODELLE if m[0] == self.modell.currentData()) + (0 if ki.programm() and not ki.von_quittly() else 1.8)
        self.gross.setText(f"<b>Einmaliger Download: rund {gb:.1f} GB</b>".replace(".", ",") + ". Das kann je nach Internet einige Minuten bis über eine Stunde dauern. Du kannst dabei weiterarbeiten.")

    def _sicht(self):
        an = self.lauf.laeuft
        self.los.setVisible(not an)
        self.los.setEnabled(self.geht)
        self.ab.setVisible(an)
        self.ab.setEnabled(not self.lauf.stopp)
        self.balken.setVisible(an)
        self.modell.setEnabled(not an)
        self.zu.setText("Im Hintergrund weiter" if an else "Schließen" if ki.eingerichtet() else "Nicht einrichten")

    def _quittly(self):
        if quittly_verwenden(self):
            self.accept()

    def _start(self):
        self.quittly.hide()
        self.lauf.start(self.modell.currentData())
        self._sicht()

    def _fortschritt(self, t, a):
        self.text.show()
        self.text.setText("Wird abgebrochen …" if self.lauf.stopp else t)
        self.ab.setEnabled(not self.lauf.stopp)
        self.balken.setRange(0, 0 if a is None else 1000)
        if a is not None:
            self.balken.setValue(round(a * 1000))

    def _fertig(self, _fehler):
        self._sicht()
        self.text.setText(self.lauf.text)


class AufteilenDialog(D.Dlg):
    """Einmaliger Vorschlag nach 0.1: „Fahrzeug: Fixkosten“ in Versicherung, Mitgliedschaft und Vignette aufteilen."""
    ALT = "Fahrzeug: Fixkosten"

    @classmethod
    def offen(cls, db):
        return [(t, r["id"], r[s]) for t, s in (("buchungen", "text"), ("fixkosten", "name"))
                for r in db.all(f"SELECT x.id, x.{s} FROM {t} x JOIN kategorien k ON k.id=x.kategorie_id WHERE k.name=? AND k.art='ausgabe'", (cls.ALT,))]

    def __init__(self, parent, db):
        super().__init__(parent, "Kategorie aufteilen", "tag", breite=640)
        from .excelimport import fixkosten_kategorie
        self.db = db
        self.aussen.addWidget(label("Beim Fahrzeug bleibt alles gleich zugeordnet, nur die Kategorie wird genauer.", "hint", True))
        w = QWidget()
        g = QGridLayout(w)
        self.felder = {}
        for z, n in enumerate(sorted({x[2] for x in self.offen(db)}, key=str.lower)):
            c = QComboBox()
            c.addItems(["Versicherung", "Vignette & Maut", "Abos & Mitgliedschaften", "Fahrzeug: Gebühren", self.ALT])
            c.setCurrentText(fixkosten_kategorie(n))
            g.addWidget(label(n), z, 0)
            g.addWidget(c, z, 1)
            self.felder[n] = c
        g.setColumnStretch(0, 1)
        s = rollflaeche(w)
        s.setMinimumHeight(260)
        self.aussen.addWidget(s)
        self.fertig("Übernehmen")

    def speichern(self):
        with self.db.con:
            for t, i, n in self.offen(self.db):
                self.db._save(t, dict(kategorie_id=self.db.kategorie(self.felder[n].currentText())), i)
            if not self.offen(self.db):         # leer: nicht mehr zur Auswahl anbieten
                self.db.con.execute("UPDATE kategorien SET archiv=1 WHERE name=? AND art='ausgabe'", (self.ALT,))
        return None
