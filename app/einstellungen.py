"""Einstellungen: Darstellung, Kategorien, Daten & Sicherung, Versionen."""
import threading
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (QApplication, QCheckBox, QColorDialog, QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QListWidget, QListWidgetItem,
                               QMessageBox, QProgressBar, QTabWidget, QTextBrowser, QToolButton, QVBoxLayout, QWidget)

from . import dialoge as D
from . import handy, icons, ki
from . import theme as T
from .changelog import VERSIONEN
from .core import VERSION, euro
from .widgets import Liste, OrdnenDialog, Seite, SymbolDialog, farbpunkt, fragen, karte, knopf, label, leeren, neu_knopf, rollflaeche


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
        k.addWidget(label("Klick auf einen Bereich ändert Symbol und Farbe. Nicht benötigte Bereiche kannst du ausblenden.", "hint", True))
        self.g_nav = QGridLayout()
        k.addLayout(self.g_nav)
        h = QHBoxLayout()
        h.addWidget(knopf("Bereiche ein- und ausblenden …", self._bereiche, "spalten"))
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
                          "Texterkennung nicht sicher ist. Beim Kontoauszug schlägt sie Kategorien für Unbekanntes und lesbare Namen vor. Einmalig werden mehrere Gigabyte geladen (Programm von GitHub, Modell von Ollama).", umbruch=True))
        self.l_ki = label("", "infoText", True)
        k.addWidget(self.l_ki)
        h = QHBoxLayout()
        self.b_ki = knopf("KI einrichten …", self._ki, "import", "primary")
        self.q_ki = QCheckBox("KI verwenden")
        self.q_ki.toggled.connect(lambda an: ki.eingerichtet() and ki.merken(an=an))
        self.b_ki_weg = knopf("KI löschen …", self._ki_weg, "papierkorb")
        for w in (self.b_ki, self.q_ki, self.b_ki_weg):
            h.addWidget(w)
        h.addStretch()
        k.addLayout(h)
        v.addWidget(f)
        v.addStretch()
        self._ki_stand()

    def _ki_stand(self):
        da = ki.eingerichtet()
        name = next((m[1] for m in ki.MODELLE if m[0] == ki.stand().get("modell")), "")
        self.l_ki.setText(f"Eingerichtet, Modell „{name}“." if da else "Noch nicht eingerichtet.")
        self.b_ki.setText(" Anderes Modell …" if da else " KI einrichten …")
        self.q_ki.setVisible(da)
        self.q_ki.setChecked(ki.aktiv())
        self.b_ki_weg.setVisible(da or ki.ordner().exists())

    def _ki(self):
        KiDialog(self).exec()
        self._ki_stand()

    def _ki_weg(self):
        if fragen(self, "KI löschen", "Programm und Modell von diesem Computer löschen? Deine Daten in Monetly bleiben unverändert."):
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
        for k in ("nav", "nav_aus"):
            self.main.config.set(k, None)
        self.main.aussehen()

    def _bereiche(self):
        alle = [(k, n) for k, n, _c in self.main.NAV]
        aus = self.main.config.get("nav_aus") or []
        fest = ("uebersicht", "einstellungen")
        n = OrdnenDialog.fragen(self, "Bereiche im Menü", alle, [k for k, _n in alle if k not in aus], [k for k, _n in alle], fest)
        if n:
            self.main.config.set("nav_aus", [k for k, _t in alle if k not in n and k not in fest])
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
        k.addWidget(knopf("Ordner öffnen", lambda: self._ordner(self.db.data_dir), "ordner"), 0, Qt.AlignLeft)
        v.addWidget(f)
        v.addStretch()

    def _ordner(self, p):
        Path(p).mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))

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


class KiDialog(D.Dlg):
    """Modell wählen, laden, Fortschritt zeigen. Abbrechen geht jederzeit, später wird dort weitergeladen."""
    _melden = Signal(str, object)
    _ende = Signal(str)

    def __init__(self, parent):
        super().__init__(parent, "KI einrichten", "blitz", breite=600)
        h = ki.hardware()
        self.stopp, self.laeuft = False, False
        gr = f"{h['grafik']} mit {h['vram']:.0f} GB" if h["grafik"] else "keine passende Grafikkarte gefunden"
        self.aussen.addWidget(label(f"Dein Computer: {h['ram']:.0f} GB Arbeitsspeicher, {gr}, {h['platte']:.0f} GB frei.", umbruch=True))
        self.modell = QComboBox()
        for k, n, g, t, _v in ki.MODELLE:
            self.modell.addItem(f"{n} ({g} GB): {t}".replace(".", ","), k)
        self.modell.setCurrentIndex(self.modell.findData(ki.empfehlung(h)))
        self.form.addRow("Modell", self.modell)
        self.aussen.addWidget(label("Vorausgewählt ist, was zu deinem Computer passt. Dazu kommt einmalig das Programm (rund 2 GB)." + ("" if h["grafik"] else
                                    " Ohne Grafikkarte dauert ein Foto etwa ein bis drei Minuten."), "hint", True))
        self.balken = QProgressBar()
        self.balken.setTextVisible(False)
        self.balken.hide()
        self.text = label(h["grund"], "warnBox" if h["grund"] else "hint", True)
        self.aussen.addWidget(self.balken)
        self.aussen.addWidget(self.text)
        r = QHBoxLayout()
        r.addStretch()
        self.los = knopf("Laden und einrichten", self._start, "import", "primary")
        self.los.setEnabled(not h["grund"] and h["platte"] > 8)
        if h["platte"] <= 8 and not h["grund"]:
            self.text.setText("Es sind zu wenig Gigabyte frei (mindestens 8).")
        self.zu = knopf("Schließen", self.reject)
        r.addWidget(self.los)
        r.addWidget(self.zu)
        self.aussen.addLayout(r)
        self._melden.connect(self._fortschritt)
        self._ende.connect(self._fertig)

    def _start(self):
        m = self.modell.currentData()
        self.stopp, self.laeuft = False, True
        self.los.setEnabled(False)
        self.modell.setEnabled(False)
        self.zu.setText("Abbrechen")
        self.balken.show()

        def lauf():
            try:
                ki.einrichten(m, lambda t, a: self._sicher(self._melden, t, a), lambda: self.stopp)
                self._sicher(self._ende, "")
            except ki.Abbruch:
                self._sicher(self._ende, "Abgebrochen. Beim nächsten Mal geht es dort weiter.")
            except Exception as e:  # noqa: BLE001
                self._sicher(self._ende, str(e))
        threading.Thread(target=lauf, daemon=True).start()

    @staticmethod
    def _sicher(signal, *a):
        try:
            signal.emit(*a)
        except RuntimeError:                    # Fenster schon zu
            pass

    def _fortschritt(self, t, a):
        self.text.setText(t)
        self.balken.setRange(0, 0 if a is None else 1000)
        if a is not None:
            self.balken.setValue(round(a * 1000))

    def _fertig(self, fehler):
        self.laeuft = False
        self.balken.hide()
        self.zu.setText("Schließen")
        self.modell.setEnabled(True)
        self.los.setEnabled(bool(fehler))
        self.text.setText(fehler or "Fertig. Die KI hilft ab jetzt bei schwierigen Fotos und beim Kontoauszug.")

    def reject(self):
        if self.laeuft:
            self.stopp = True
            self.text.setText("Wird abgebrochen …")
            return
        super().reject()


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
