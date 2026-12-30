"""Alle Eingabefenster."""
import json

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from . import rechnen as R
from .core import ARTEN, FAHRZEUGARTEN, RHYTHMEN, WERTARTEN, datum, euro, zahl
from .widgets import (DateienFeld, DatumFeld, Dlg, GeldFeld, SymbolFeld, ZahlFeld, auswahl, fragen, icons, knopf, label,
                      liste_aus)

ART_SYMBOL = {"ausgabe": ("ausgaben", "#dc2626"), "einnahme": ("einnahmen", "#16a34a"), "sparen": ("sparschwein", "#7c3aed"),
              "umbuchung": ("tauschen", "#2563eb")}


def notizfeld(text):
    n = QPlainTextEdit(text or "")
    n.setFixedHeight(58)
    n.setTabChangesFocus(True)
    return n


def text(w):
    t = w.toPlainText() if isinstance(w, QPlainTextEdit) else w.text()
    return t.strip() or None


def fahrzeugwahl(db, wert, leer="Kein Fahrzeug / allgemein"):
    return auswahl(liste_aus(db, "fahrzeuge", wert), wert, leer)


def chips(eintraege, fn):
    """Zeile mit Vorschlägen, die erst beim Anklicken etwas eintragen."""
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.addWidget(label("Zuletzt:", "hint"))
    for t, d in eintraege:
        b = QPushButton((t if len(t) < 34 else t[:32] + "…").replace("&", "&&"))
        b.setObjectName("suggestChip")
        b.setToolTip("Klick übernimmt den Vorschlag")
        b.clicked.connect(lambda _=0, d=d: fn(d))
        h.addWidget(b)
    h.addStretch()
    return w


class BuchungDialog(Dlg):
    """Einnahme, Ausgabe, Sparen oder Umbuchung. Bei Ausgaben für ein Fahrzeug auf Wunsch gleich mit Service-Eintrag."""

    def __init__(self, parent, db, art="ausgabe", id_=None, vorgabe=None, service=False):
        r = dict(db.one("SELECT * FROM buchungen WHERE id=?", (id_,))) if id_ else dict(vorgabe or {})
        self.db, self.id_, self.r, self.art = db, id_, r, r.get("art", art)
        titel = "Reparatur / Service" if service else ARTEN[self.art]
        super().__init__(parent, titel + (" bearbeiten" if id_ else ""), *ART_SYMBOL[self.art], breite=580)
        g = r.get
        if not id_:
            zuletzt = db.all("""SELECT * FROM (SELECT * FROM buchungen WHERE art=? AND id NOT IN (SELECT buchung_id FROM tankungen)
                AND fixkosten_id IS NULL AND (?=0 OR fahrzeug_id IS NOT NULL) ORDER BY id DESC) GROUP BY text ORDER BY id DESC LIMIT 3""",
                             (self.art, int(service)))
            if zuletzt:
                self.aussen.insertWidget(1, chips([(f"{z['text']} · {euro(z['betrag'])}", z) for z in zuletzt if z["text"]], self._vorschlag))
        self.betrag = GeldFeld(abs(g("betrag")) if g("betrag") is not None else None)
        self.text = QLineEdit(g("text", ""))
        self.text.setPlaceholderText({"ausgabe": "z. B. Einkauf, Zahnriemen …", "einnahme": "z. B. Gehalt Dezember",
                                      "sparen": "z. B. Sparrate", "umbuchung": "z. B. Bargeld abgehoben"}[self.art])
        self.datum = DatumFeld(g("datum"), optional=True, neu=not id_)
        self.form.addRow("Betrag", self.betrag)
        self.form.addRow("Bezeichnung", self.text)
        self.form.addRow("Datum", self.datum)
        self.kat = self.fz = self.km = self.ziel = self.zielkonto = self.svc = self.anteil = None
        self.entnahme = self.einmalig = None
        if self.art in ("ausgabe", "einnahme"):
            self.kat = auswahl(liste_aus(db, "kategorien", g("kategorie_id"), "art=?", (self.art,)), g("kategorie_id"), "Ohne Kategorie")
            self.form.addRow("Kategorie", self.kat)
            self.fz = fahrzeugwahl(db, g("fahrzeug_id"))
            self.fz.currentIndexChanged.connect(self._fahrzeug)
            self.km = ZahlFeld(g("km"))
            self.km.textChanged.connect(self._km_pruefen)
            self.datum.geaendert.connect(self._km_pruefen)
            self.km_hinweis = label("", "warnBox", True)
            self.form.addRow("Fahrzeug", self.fz)
            self.form.addRow("km-Stand", self.km)
            self.form.addRow("", self.km_hinweis)
        if self.art == "sparen":
            self.ziel = auswahl(liste_aus(db, "sparziele", g("sparziel_id")), g("sparziel_id"), "Ohne Ziel")
            self.form.addRow("Sparziel", self.ziel)
            self.entnahme = QCheckBox("Entnahme (Geld kommt aus dem Ersparten zurück)")
            self.entnahme.setChecked((g("betrag") or 0) < 0)
            self.form.addRow("", self.entnahme)
        hat_konten = db.wert("SELECT COUNT(*) FROM konten")
        self.konto = auswahl(liste_aus(db, "konten", g("konto_id")), g("konto_id"), "Kein Konto")
        if hat_konten or self.art == "umbuchung":
            self.form.addRow("Von Konto" if self.art in ("umbuchung", "sparen") else "Konto", self.konto)
        if self.art in ("umbuchung", "sparen") and (hat_konten or self.art == "umbuchung"):
            self.zielkonto = auswahl(liste_aus(db, "konten", g("ziel_konto_id")), g("ziel_konto_id"), "Kein Konto")
            self.form.addRow("Auf Konto", self.zielkonto)
        if self.art == "ausgabe":
            self.anteil = GeldFeld(g("anteil"), "nur bei geteilten Kosten")
            self.anteil.setToolTip("Bei gemeinsamen Kosten: Was davon zahlst du? In Auswertungen zählt dein Anteil, am Konto der volle Betrag.")
            self.form.addRow("Mein Anteil", self.anteil)
            self.einmalig = QCheckBox("Große Anschaffung (extra ausweisen, z. B. Autokauf)")
            self.einmalig.setChecked(bool(g("einmalig")))
            self.form.addRow("", self.einmalig)
            s = db.one("SELECT * FROM service WHERE buchung_id=?", (id_,)) if id_ else None
            self.svc_alt = s
            self.svc = QCheckBox("Auch in die Service-Liste eintragen")
            self.svc.setChecked(bool(s) or service)
            self.iv_km = ZahlFeld(s["intervall_km"] if s else None, "z. B. 15.000")
            self.iv_mo = ZahlFeld(s["intervall_monate"] if s else None, "z. B. 12")
            self.iv = QWidget()
            h = QHBoxLayout(self.iv)
            h.setContentsMargins(0, 0, 0, 0)
            self.iv_text = label("km oder alle")
            h.addWidget(label("alle"))
            h.addWidget(self.iv_km)
            h.addWidget(self.iv_text)
            h.addWidget(self.iv_mo)
            h.addWidget(label("Monate"))
            self.form.addRow("", self.svc)
            self.form.addRow("Wieder fällig", self.iv)
            self.svc.toggled.connect(self._fahrzeug)
        self.notiz = notizfeld(g("notiz"))
        self.form.addRow("Notiz", self.notiz)
        self.dateien = DateienFeld(db, "buchung_id", id_)
        self.form.addRow("Fotos und Belege", self.dateien)
        self.fertig()
        self._fahrzeug()
        self.betrag.setFocus()

    def _vorschlag(self, z):
        self.text.setText(z["text"])
        self.betrag.setText(euro(abs(z["betrag"])))
        for w, k in ((self.kat, "kategorie_id"), (self.konto, "konto_id"), (self.ziel, "sparziel_id"), (self.zielkonto, "ziel_konto_id"),
                     (self.fz, "fahrzeug_id")):
            if w is not None:
                w.setCurrentIndex(max(0, w.findData(z[k])))

    def _fahrzeug(self, *_):
        if self.fz is None:
            return
        f = self.fz.currentData()
        self.form.setRowVisible(self.km, f is not None)
        if f is not None:
            r = self.db.one("SELECT einheit FROM fahrzeuge WHERE id=?", (f,))
            stand = R.aktueller_km(self.db, f)
            self.form.labelForField(self.km).setText("Betriebsstunden" if r["einheit"] == "h" else "km-Stand")
            self.km.setPlaceholderText(f"zuletzt {zahl(stand)}" if stand else "")
        if self.svc is not None:
            self.form.setRowVisible(self.svc, f is not None)
            self.form.setRowVisible(self.iv, f is not None and self.svc.isChecked())
            if f is not None:
                self.iv_text.setText(("Stunden" if r["einheit"] == "h" else "km") + " oder alle")
        self._km_pruefen()
        QTimer.singleShot(0, self.adjustSize)

    def _km_pruefen(self, *_):
        p = R.km_problem(self.db, self.fz.currentData(), self.datum.iso(), self.km.ganz(), self.id_) if self.fz.currentData() else None
        self.km_hinweis.setText(f"Passt der km-Stand? {p}" if p else "")
        self.form.setRowVisible(self.km_hinweis, bool(p))

    def speichern(self):
        b = self.betrag.cent()
        if not b:
            return "Bitte einen Betrag eingeben."
        b = abs(b)
        if self.entnahme is not None and self.entnahme.isChecked():
            b = -b
        w = dict(art=self.art, betrag=b, datum=self.datum.iso(), text=self.text.text().strip(), konto_id=self.konto.currentData(),
                 notiz=text(self.notiz))
        if self.kat is not None:
            f = self.fz.currentData()
            w.update(kategorie_id=self.kat.currentData(), fahrzeug_id=f, km=self.km.ganz() if f else None)
            w["text"] = w["text"] or (self.kat.currentText() if w["kategorie_id"] else ARTEN[self.art])
        if self.ziel is not None:
            w["sparziel_id"] = self.ziel.currentData()
        if self.zielkonto is not None:
            w["ziel_konto_id"] = self.zielkonto.currentData()
            if self.art == "umbuchung" and (not w["konto_id"] or not w["ziel_konto_id"] or w["konto_id"] == w["ziel_konto_id"]):
                return "Bitte zwei verschiedene Konten wählen (anlegen unter Einstellungen → Konten)."
        w["text"] = w["text"] or ARTEN[self.art]
        if self.anteil is not None:
            a = self.anteil.cent()
            if a is not None and not 0 <= a <= b:
                return "Dein Anteil muss zwischen 0 und dem Betrag liegen."
            w.update(anteil=a, einmalig=int(self.einmalig.isChecked()))
        with self.db.con:
            i = self.db._save("buchungen", w, self.id_)
            if self.svc is not None:
                if w["fahrzeug_id"] and self.svc.isChecked():
                    self.db._save("service", dict(fahrzeug_id=w["fahrzeug_id"], buchung_id=i, datum=w["datum"], km=w["km"], arbeit=w["text"],
                                                  intervall_km=self.iv_km.ganz(), intervall_monate=self.iv_mo.ganz()),
                                  self.svc_alt["id"] if self.svc_alt else None)
                elif self.svc_alt:
                    self.db.con.execute("DELETE FROM service WHERE id=?", (self.svc_alt["id"],))
        self.id_ = i
        self.dateien.uebernehmen(i)
        return None


class TankDialog(Dlg):
    def __init__(self, parent, db, fahrzeug=None, id_=None):
        r = db.one("SELECT t.*, b.datum, b.betrag, b.notiz, b.konto_id FROM tankungen t JOIN buchungen b ON b.id=t.buchung_id "
                   "WHERE t.id=?", (id_,)) if id_ else None
        super().__init__(parent, "Tankung bearbeiten" if id_ else "Tanken", "zapfsaeule", "#b45309", 560)
        self.db, self.id_, self.r = db, id_, r
        if not fahrzeug and not r:
            fahrzeug = db.wert("SELECT fahrzeug_id FROM tankungen ORDER BY id DESC LIMIT 1")
        fw = r["fahrzeug_id"] if r else fahrzeug
        self.fz = auswahl(liste_aus(db, "fahrzeuge", fw), fw)
        self.datum = DatumFeld(r["datum"] if r else None)
        self.km = ZahlFeld(r["km"] if r else None)
        self.liter = ZahlFeld(r["ml"] / 1000 if r else None, "z. B. 45,20", 2)
        self.preis = ZahlFeld(r["preis"] / 1000 if r else None, "z. B. 1,639", 3)
        self.betrag = GeldFeld(r["betrag"] if r else None, "wird ausgerechnet")
        self.voll = QCheckBox("Vollgetankt")
        self.voll.setChecked(bool(r["voll"]) if r else True)
        self.voll.setToolTip("Nur von Volltankung zu Volltankung lässt sich der Verbrauch genau rechnen.\nTeilbetankungen zählen beim nächsten Mal mit.")
        self.betreiber = QLineEdit(r["betreiber"] or "" if r else "")
        self.ort = QLineEdit(r["ort"] or "" if r else "")
        self.land = QComboBox()
        self.land.setEditable(True)
        self.land.addItems(["AT", "CZ", "DE", "IT", "SI", "HU", "SK", "CH"])
        self.land.setCurrentText((r["land"] or "") if r else "AT")
        self.konto = auswahl(liste_aus(db, "konten", r["konto_id"] if r else None), r["konto_id"] if r else None, "Kein Konto")
        self.notiz = notizfeld(r["notiz"] if r else "")
        self.info = label("", "bannerLocked", True)
        for t, w in (("Fahrzeug", self.fz), ("Datum", self.datum), ("km-Stand", self.km), ("Liter", self.liter), ("Preis pro Liter", self.preis),
                     ("Betrag", self.betrag), ("", self.voll), ("", self.info), ("Tankstelle", self.betreiber), ("Ort", self.ort), ("Land", self.land)):
            self.form.addRow(t, w)
        if db.wert("SELECT COUNT(*) FROM konten"):
            self.form.addRow("Konto", self.konto)
        self.form.addRow("Notiz", self.notiz)
        self.dateien = DateienFeld(db, "buchung_id", r["buchung_id"] if r else None)
        self.form.addRow("Beleg", self.dateien)
        orte = db.all("SELECT betreiber, ort, land FROM tankungen WHERE ort IS NOT NULL OR betreiber IS NOT NULL "
                      "GROUP BY betreiber, ort ORDER BY MAX(id) DESC LIMIT 4") if not id_ else []
        if orte:
            self.aussen.insertWidget(1, chips([(" ".join(x for x in (o["betreiber"], o["ort"]) if x), o) for o in orte], self._ort))
        self._auto = None                       # welches Feld Monetly ausgerechnet hat
        self.liter.textEdited.connect(lambda *_: self._rechnen("liter"))
        self.preis.textEdited.connect(lambda *_: self._rechnen("preis"))
        self.betrag.textEdited.connect(lambda *_: self._rechnen("betrag"))
        for s in (self.km.textChanged, self.fz.currentIndexChanged, self.datum.geaendert, self.voll.toggled):
            s.connect(self._zeigen)
        self.fertig()
        self._zeigen()
        self.km.setFocus()

    def _ort(self, o):
        self.betreiber.setText(o["betreiber"] or "")
        self.ort.setText(o["ort"] or "")
        self.land.setCurrentText(o["land"] or "")

    def _rechnen(self, feld):
        """Aus zwei Werten den dritten ausrechnen; selbst Eingetipptes wird nie überschrieben, außer der Betrag folgt Liter × Preis."""
        if self._auto == feld:
            self._auto = None
        li, p, b = self.liter.wert(), self.preis.wert(), self.betrag.cent()
        if feld == "betrag" and li and b and (not p or self._auto == "preis"):
            self.preis.setText(zahl(b / 100 / li, 3))
            self._auto = "preis"
        elif feld != "betrag" and li and p and self._auto != "preis":
            self.betrag.setText(euro(round(li * p * 100 + 1e-7)))
            self._auto = "betrag"
        elif feld == "liter" and self._auto == "preis" and li and b:
            self.preis.setText(zahl(b / 100 / li, 3))
        self._zeigen()

    def _zeigen(self, *_):
        f, km, d = self.fz.currentData(), self.km.ganz(), self.datum.iso()
        if f is None:
            return
        stand = R.aktueller_km(self.db, f)
        self.km.setPlaceholderText(f"zuletzt {zahl(stand)}" if stand else "")
        teile = []
        if km is not None:
            bid = self.r["buchung_id"] if self.r else None
            p = R.km_problem(self.db, f, d, km, bid)
            if p:
                teile.append(f"<b>Passt der km-Stand?</b> {p}")
            else:
                v = self.db.one("SELECT MAX(km) km FROM tankungen WHERE fahrzeug_id=? AND km<? AND id IS NOT ?", (f, km, self.id_))
                if v["km"]:
                    teile.append(f"{zahl(km - v['km'])} km gefahren")
                    vv = self.db.wert("SELECT MAX(km) FROM tankungen WHERE fahrzeug_id=? AND km<? AND voll=1 AND id IS NOT ?", (f, km, self.id_))
                    if self.voll.isChecked() and vv and self.liter.wert():
                        dazu = self.db.wert("SELECT COALESCE(SUM(ml),0) FROM tankungen WHERE fahrzeug_id=? AND km>? AND km<? AND id IS NOT ?",
                                            (f, vv, km, self.id_)) / 1000
                        teile.append(f"<b>{zahl((self.liter.wert() + dazu) / (km - vv) * 100, 2)} l/100 km</b>")
        self.info.setText(" · ".join(teile))
        self.form.setRowVisible(self.info, bool(teile))

    def speichern(self):
        km, li, p, b = self.km.ganz(), self.liter.wert(), self.preis.wert(), self.betrag.cent()
        if self.fz.currentData() is None:
            return "Bitte zuerst ein Fahrzeug anlegen."
        if not km or km < 0:
            return "Bitte den km-Stand eingeben."
        if not li or li <= 0 or not p or p <= 0 or not b or b <= 0:
            return "Bitte Liter und Preis (oder Betrag) eingeben."
        if self.db.one("SELECT 1 FROM tankungen WHERE fahrzeug_id=? AND km=? AND id IS NOT ?", (self.fz.currentData(), km, self.id_)):
            return "Bei diesem km-Stand gibt es schon eine Tankung."
        if abs(li * p * 100 - b) > 5 and not fragen(self, "Betrag prüfen", f"{zahl(li, 2)} l × {zahl(p, 3)} € ergibt "
                                                    f"{euro(round(li * p * 100))}, eingetragen sind {euro(b)}.", "Trotzdem speichern"):
            return "Liter, Preis und Betrag passen nicht zusammen."
        bid = self.db.tankung_speichern(dict(
            fahrzeug_id=self.fz.currentData(), datum=self.datum.iso(), km=km, ml=round(li * 1000), preis=round(p * 1000), betrag=b,
            voll=self.voll.isChecked(), ort=text(self.ort), land=self.land.currentText().strip().upper() or None, betreiber=text(self.betreiber),
            konto_id=self.konto.currentData(), notiz=text(self.notiz)), self.id_)
        self.dateien.uebernehmen(bid)
        return None


class ServiceDialog(Dlg):
    """Service-Arbeit ohne Kosten (mit Kosten: BuchungDialog mit Häkchen)."""

    def __init__(self, parent, db, fahrzeug, id_=None):
        r = db.one("SELECT * FROM service WHERE id=?", (id_,)) if id_ else None
        super().__init__(parent, "Service-Arbeit bearbeiten" if id_ else "Service-Arbeit ohne Kosten", "werkzeug", "#0f766e")
        self.db, self.id_, self.fahrzeug = db, id_, fahrzeug
        g = (lambda k: r[k]) if r else (lambda k: None)
        einheit = db.wert("SELECT einheit FROM fahrzeuge WHERE id=?", (fahrzeug,))
        self.arbeit = QLineEdit(g("arbeit") or "")
        self.arbeit.setPlaceholderText("z. B. Ölwechsel, Pickerl, Zahnriemen")
        self.datum = DatumFeld(g("datum"), True, not id_)
        self.km = ZahlFeld(g("km"), f"zuletzt {zahl(R.aktueller_km(db, fahrzeug))}")
        self.ikm, self.imo = ZahlFeld(g("intervall_km"), "z. B. 15.000"), ZahlFeld(g("intervall_monate"), "z. B. 12 (Pickerl)")
        self.erl = QCheckBox("Nicht mehr erinnern")
        self.erl.setChecked(bool(g("erledigt")))
        self.notiz = notizfeld(g("notiz"))
        for t, w in (("Arbeit", self.arbeit), ("Gemacht am", self.datum), ("Bei Stunden" if einheit == "h" else "Bei km", self.km),
                     (f"Wieder nach {einheit}", self.ikm), ("Wieder nach Monaten", self.imo), ("", self.erl), ("Notiz", self.notiz)):
            self.form.addRow(t, w)
        self.dateien = DateienFeld(db, "service_id", id_)
        self.form.addRow("Fotos und Belege", self.dateien)
        self.fertig()

    def speichern(self):
        a = self.arbeit.text().strip()
        if not a:
            return "Bitte die Arbeit eintragen."
        if self.imo.ganz() and not self.datum.iso():
            return "Für ein Intervall in Monaten wird ein Datum gebraucht."
        if self.ikm.ganz() and self.km.ganz() is None:
            return "Für dieses Intervall wird der Stand gebraucht, bei dem die Arbeit gemacht wurde."
        i = self.db.save("service", dict(fahrzeug_id=self.fahrzeug, arbeit=a, datum=self.datum.iso(), km=self.km.ganz(), intervall_km=self.ikm.ganz(),
                                         intervall_monate=self.imo.ganz(), erledigt=int(self.erl.isChecked()), notiz=text(self.notiz)), self.id_)
        self.dateien.uebernehmen(i)
        return None


class FixDialog(Dlg):
    def __init__(self, parent, db, id_=None, fahrzeug=None):
        r = db.one("SELECT * FROM fixkosten WHERE id=?", (id_,)) if id_ else None
        super().__init__(parent, "Fixkosten bearbeiten" if id_ else "Neue Fixkosten", "wiederholen", "#db2777")
        self.db, self.id_ = db, id_
        g = (lambda k: r[k]) if r else (lambda k: {"fahrzeug_id": fahrzeug}.get(k))
        self.name = QLineEdit(g("name") or "")
        self.name.setPlaceholderText("z. B. Miete, Kfz-Versicherung, ÖAMTC")
        self.art = QComboBox()
        for k, t in (("ausgabe", "Ausgabe"), ("einnahme", "Einnahme (z. B. Gehalt)"), ("sparen", "Sparrate")):
            self.art.addItem(icons.icon(*ART_SYMBOL[k], 16), t, k)
        self.art.setCurrentIndex(max(0, self.art.findData(g("art"))))
        self.betrag = GeldFeld(g("betrag"))
        self.anteil = GeldFeld(g("anteil"), "nur bei geteilten Kosten")
        self.rh = QComboBox()
        for m, t in RHYTHMEN:
            self.rh.addItem(t, m)
        if g("rhythmus") and self.rh.findData(g("rhythmus")) < 0:
            self.rh.addItem(f"alle {g('rhythmus')} Monate", g("rhythmus"))
        self.rh.setCurrentIndex(max(0, self.rh.findData(g("rhythmus"))))
        self.naechste = DatumFeld(g("naechste"))
        self.ende = DatumFeld(g("ende"), True, False, "läuft weiter")
        self.kat = QComboBox()
        self.fz = fahrzeugwahl(db, g("fahrzeug_id"))
        self.ziel = auswahl(liste_aus(db, "sparziele", g("sparziel_id")), g("sparziel_id"), "Ohne Ziel")
        self.konto = auswahl(liste_aus(db, "konten", g("konto_id")), g("konto_id"), "Kein Konto")
        self.notiz = notizfeld(g("notiz"))
        for t, w in (("Name", self.name), ("Art", self.art), ("Betrag", self.betrag), ("Mein Anteil", self.anteil), ("Wie oft", self.rh),
                     ("Nächste Zahlung", self.naechste), ("Endet am", self.ende), ("Kategorie", self.kat), ("Fahrzeug", self.fz),
                     ("Sparziel", self.ziel)):
            self.form.addRow(t, w)
        if db.wert("SELECT COUNT(*) FROM konten"):
            self.form.addRow("Konto", self.konto)
        self.form.addRow("Notiz", self.notiz)
        self._kat = g("kategorie_id")
        self.art.currentIndexChanged.connect(self._art)
        self._art()
        self.fertig()

    def _art(self, *_):
        a = self.art.currentData()
        self.kat.clear()
        self.kat.addItem("Ohne Kategorie", None)
        for i, n, s, f in liste_aus(self.db, "kategorien", self._kat, "art=?", (a,)):
            self.kat.addItem(icons.icon(s, f, 16), n, i)
        self.kat.setCurrentIndex(max(0, self.kat.findData(self._kat)))
        for w, an in ((self.kat, a != "sparen"), (self.fz, a == "ausgabe"), (self.ziel, a == "sparen"), (self.anteil, a == "ausgabe")):
            self.form.setRowVisible(w, an)

    def speichern(self):
        b, n, a = self.betrag.cent(), self.name.text().strip(), self.art.currentData()
        if not n or not b or b < 0:
            return "Bitte Name und Betrag eingeben."
        ant = self.anteil.cent() if a == "ausgabe" else None
        if ant is not None and not 0 <= ant <= b:
            return "Dein Anteil muss zwischen 0 und dem Betrag liegen."
        d = self.naechste.iso()
        w = dict(name=n, art=a, betrag=b, anteil=ant, rhythmus=self.rh.currentData(), naechste=d, ende=self.ende.iso(),
                 kategorie_id=self.kat.currentData() if a != "sparen" else None, fahrzeug_id=self.fz.currentData() if a == "ausgabe" else None,
                 sparziel_id=self.ziel.currentData() if a == "sparen" else None, konto_id=self.konto.currentData(), notiz=text(self.notiz))
        alt = self.db.one("SELECT naechste FROM fixkosten WHERE id=?", (self.id_,)) if self.id_ else None
        if not alt or alt["naechste"] != d:
            w["tag"] = int(d[8:])
        self.db.save("fixkosten", w, self.id_)
        return None


class FaelligDialog(Dlg):
    """Fällige Fixkosten gesammelt bestätigen; Beträge vorher änderbar."""

    def __init__(self, parent, db):
        super().__init__(parent, "Fällige Fixkosten bestätigen", "wiederholen", "#db2777", 640)
        self.db = db
        self.zeilen = R.faellige(db)
        self.aussen.addWidget(label("Angehakte Zahlungen werden als Buchung übernommen. Den Betrag kannst du vorher ändern.", "hint", True))
        t = self.t = QTableWidget(len(self.zeilen), 4)
        t.setHorizontalHeaderLabels(["Datum", "Name", "Betrag", "Was tun?"])
        t.verticalHeader().hide()
        t.verticalHeader().setDefaultSectionSize(40)
        t.setShowGrid(False)
        t.setSelectionMode(QTableWidget.NoSelection)
        t.setMinimumHeight(min(420, 60 + 40 * len(self.zeilen)))
        self.felder = []
        for i, (f, d) in enumerate(self.zeilen):
            it = QTableWidgetItem(datum(d))
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked)
            t.setItem(i, 0, it)
            n = QTableWidgetItem(icons.icon(*ART_SYMBOL[f["art"]], 16), f["name"])
            n.setFlags(Qt.ItemIsEnabled)
            t.setItem(i, 1, n)
            g, c = GeldFeld(f["betrag"]), QComboBox()
            c.addItems(["Buchen", "Auslassen"])
            t.setCellWidget(i, 2, g)
            t.setCellWidget(i, 3, c)
            self.felder.append((g, c))
        t.setColumnWidth(0, 130)
        t.setColumnWidth(2, 120)
        t.setColumnWidth(3, 120)
        t.horizontalHeader().setSectionResizeMode(1, t.horizontalHeader().ResizeMode.Stretch)
        self.aussen.addWidget(t)
        self.fertig("Übernehmen")

    def speichern(self):
        offen = set()                   # nicht Angehaktes bleibt fällig – spätere Termine desselben Eintrags dann auch
        plan = []
        for i, (f, d) in enumerate(self.zeilen):
            g, c = self.felder[i]
            if self.t.item(i, 0).checkState() != Qt.Checked:
                offen.add(f["id"])
                continue
            if f["id"] in offen:
                return f"„{f['name']}“: Bitte zuerst den älteren Termin bestätigen oder auslassen."
            if c.currentIndex() == 0 and not g.cent():
                return f"„{f['name']}“: Der Betrag fehlt."
            plan.append((f, d, g.cent(), c.currentIndex()))
        for f, d, b, aus in plan:
            R.fix_ueberspringen(self.db, f, d) if aus else R.fix_buchen(self.db, f, d, b)
        return None


class FahrzeugDialog(Dlg):
    def __init__(self, parent, db, id_=None):
        r = db.one("SELECT * FROM fahrzeuge WHERE id=?", (id_,)) if id_ else None
        super().__init__(parent, "Fahrzeug bearbeiten" if id_ else "Neues Fahrzeug", "auto", "#0891b2")
        self.db, self.id_ = db, id_
        g = (lambda k: r[k]) if r else (lambda k: None)
        self.name = QLineEdit(g("name") or "")
        self.name.setPlaceholderText("z. B. Audi A3")
        self.art = QComboBox()
        self.art.setEditable(True)
        arten = [a for a, _s in FAHRZEUGARTEN] + [x["art"] for x in db.all("SELECT DISTINCT art FROM fahrzeuge WHERE art IS NOT NULL")
                                                  if x["art"] not in dict(FAHRZEUGARTEN)]
        self.art.addItems(arten)
        self.art.setCurrentText(g("art") or "Auto")
        self.art.setToolTip("Eigene Arten einfach eintippen")
        self.sym = SymbolFeld(db, g("symbol") or "auto", g("farbe"))
        self.art.currentTextChanged.connect(self._art)
        self.kz = QLineEdit(g("kennzeichen") or "")
        self.einheit = QComboBox()
        self.einheit.addItem("Kilometer", "km")
        self.einheit.addItem("Betriebsstunden", "h")
        self.einheit.setCurrentIndex(max(0, self.einheit.findData(g("einheit"))))
        self.tank = ZahlFeld(g("tank"), "Liter, für die Reichweite")
        self.felder = QPlainTextEdit("\n".join(f"{k}: {v}" for k, v in json.loads(g("felder") or "[]")))
        self.felder.setPlaceholderText("Je Zeile ein Eintrag, z. B.\nÖlsorte: 5W-30\nReifen: 225/45 R17")
        self.felder.setFixedHeight(92)
        self.notiz = notizfeld(g("notiz"))
        self.archiv = QCheckBox("Verkauft / nicht mehr anzeigen (Daten bleiben erhalten)")
        self.archiv.setChecked(bool(g("archiv")))
        for t, w in (("Name", self.name), ("Art", self.art), ("Symbol", self.sym), ("Kennzeichen", self.kz), ("Zählt", self.einheit),
                     ("Tankvolumen", self.tank), ("Eigene Felder", self.felder), ("Notiz", self.notiz), ("", self.archiv)):
            self.form.addRow(t, w)
        self.fertig()

    def _art(self, t):
        s = dict(FAHRZEUGARTEN).get(t)
        if s and not self.sym.symbol.startswith("bild:"):
            self.sym.symbol = s
            self.sym._zeigen()

    def speichern(self):
        n = self.name.text().strip()
        if not n:
            return "Bitte einen Namen eingeben."
        if self.db.one("SELECT 1 FROM fahrzeuge WHERE name=? COLLATE NOCASE AND id IS NOT ?", (n, self.id_)):
            return "Diesen Namen gibt es schon."
        f = [[t.strip() for t in z.split(":", 1)] if ":" in z else [z.strip(), ""] for z in self.felder.toPlainText().splitlines() if z.strip()]
        self.id_ = self.db.save("fahrzeuge", dict(
            name=n, art=self.art.currentText().strip() or None, symbol=self.sym.symbol, farbe=self.sym.farbe, kennzeichen=text(self.kz),
            einheit=self.einheit.currentData(), tank=self.tank.ganz(), felder=json.dumps(f, ensure_ascii=False), notiz=text(self.notiz),
            archiv=int(self.archiv.isChecked())), self.id_)
        return None


class ZielDialog(Dlg):
    def __init__(self, parent, db, id_=None):
        r = db.one("SELECT * FROM sparziele WHERE id=?", (id_,)) if id_ else None
        super().__init__(parent, "Sparziel bearbeiten" if id_ else "Neues Sparziel", "ziel", "#7c3aed")
        self.db, self.id_ = db, id_
        g = (lambda k: r[k]) if r else (lambda k: None)
        self.name = QLineEdit(g("name") or "")
        self.name.setPlaceholderText("z. B. Notgroschen, Urlaub, neue Maschine")
        self.ziel = GeldFeld(g("ziel"), "leer = ohne Zielbetrag")
        self.start = GeldFeld(g("start") or 0)
        self.bis = DatumFeld(g("bis"), True, False, "ohne Termin")
        self.sym = SymbolFeld(db, g("symbol") or "sparschwein", g("farbe") or "#7C3AED")
        self.archiv = QCheckBox("Abgeschlossen / nicht mehr anzeigen")
        self.archiv.setChecked(bool(g("archiv")))
        for t, w in (("Name", self.name), ("Zielbetrag", self.ziel), ("Schon gespart", self.start), ("Bis wann", self.bis), ("Symbol", self.sym),
                     ("", self.archiv)):
            self.form.addRow(t, w)
        self.fertig()

    def speichern(self):
        if not self.name.text().strip():
            return "Bitte einen Namen eingeben."
        self.db.save("sparziele", dict(name=self.name.text().strip(), ziel=self.ziel.cent() or None, start=self.start.cent() or 0, bis=self.bis.iso(),
                                       symbol=self.sym.symbol, farbe=self.sym.farbe, archiv=int(self.archiv.isChecked())), self.id_)
        return None


class KategorieDialog(Dlg):
    def __init__(self, parent, db, id_=None, art="ausgabe"):
        r = db.one("SELECT * FROM kategorien WHERE id=?", (id_,)) if id_ else None
        super().__init__(parent, "Kategorie bearbeiten" if id_ else "Neue Kategorie", "tag")
        self.db, self.id_ = db, id_
        self.name = QLineEdit(r["name"] if r else "")
        self.art = QComboBox()
        self.art.addItem("Ausgabe", "ausgabe")
        self.art.addItem("Einnahme", "einnahme")
        self.art.setCurrentIndex(self.art.findData(r["art"] if r else art))
        self.art.setEnabled(not r)
        self.sym = SymbolFeld(db, r["symbol"] if r else "tag", r["farbe"] if r else None)
        self.budget = GeldFeld(r["budget"] if r else None, "leer = kein Budget")
        self.archiv = QCheckBox("Nicht mehr zur Auswahl anbieten")
        self.archiv.setChecked(bool(r and r["archiv"]))
        for t, w in (("Name", self.name), ("Für", self.art), ("Symbol", self.sym), ("Budget pro Monat", self.budget), ("", self.archiv)):
            self.form.addRow(t, w)
        self.fertig()

    def speichern(self):
        n, a = self.name.text().strip(), self.art.currentData()
        if not n:
            return "Bitte einen Namen eingeben."
        if self.db.one("SELECT 1 FROM kategorien WHERE name=? AND art=? AND id IS NOT ?", (n, a, self.id_)):
            return "Diese Kategorie gibt es schon."
        self.db.save("kategorien", dict(name=n, art=a, symbol=self.sym.symbol, farbe=self.sym.farbe, budget=self.budget.cent() or None,
                                        archiv=int(self.archiv.isChecked())), self.id_)
        return None


class KontoDialog(Dlg):
    def __init__(self, parent, db, id_=None):
        r = db.one("SELECT * FROM konten WHERE id=?", (id_,)) if id_ else None
        super().__init__(parent, "Konto bearbeiten" if id_ else "Neues Konto", "bank", "#2563eb")
        self.db, self.id_ = db, id_
        self.name = QLineEdit(r["name"] if r else "")
        self.name.setPlaceholderText("z. B. Girokonto, Sparkonto, Bargeld")
        self.start = GeldFeld(r["start"] if r else 0)
        self.start.setToolTip("Kontostand vor der ersten Buchung in Monetly")
        self.sym = SymbolFeld(db, r["symbol"] if r else "bank", r["farbe"] if r else "#2563EB")
        self.archiv = QCheckBox("Nicht mehr verwendet")
        self.archiv.setChecked(bool(r and r["archiv"]))
        for t, w in (("Name", self.name), ("Anfangsstand", self.start), ("Symbol", self.sym), ("", self.archiv)):
            self.form.addRow(t, w)
        self.fertig()

    def speichern(self):
        if not self.name.text().strip():
            return "Bitte einen Namen eingeben."
        self.db.save("konten", dict(name=self.name.text().strip(), start=self.start.cent() or 0, symbol=self.sym.symbol, farbe=self.sym.farbe,
                                    archiv=int(self.archiv.isChecked())), self.id_)
        return None


class WertDialog(Dlg):
    """Aktie/ETF (im Internet suchen, Stückzahl eingeben) oder ein Wert mit festem Betrag."""

    def __init__(self, parent, db, art="aktie", id_=None):
        r = db.one("SELECT * FROM werte WHERE id=?", (id_,)) if id_ else None
        self.art_ = r["art"] if r else art
        name, sym, farbe, self.stueck = WERTARTEN[self.art_]
        super().__init__(parent, name + (" bearbeiten" if id_ else ""), sym, farbe, 580)
        self.db, self.id_, self.r = db, id_, r
        g = (lambda k: r[k]) if r else (lambda k: None)
        self.kurs = {k: g(k) for k in ("kuerzel", "boerse", "kurs", "waehrung", "kurs_eur", "kurs_zeit")}
        self.name = QLineEdit(g("name") or "")
        if self.stueck:
            h = QHBoxLayout()
            self.such = QLineEdit()
            self.such.setPlaceholderText("Name, Kürzel oder ISIN, z. B. voestalpine")
            icons.search_icon(self.such)
            self.b_such = knopf("Suchen", self._suchen)
            self.b_such.setAutoDefault(False)
            self.such.returnPressed.connect(self._suchen)
            h.addWidget(self.such, 1)
            h.addWidget(self.b_such)
            self.form.addRow("Im Internet suchen", h)
            self.treffer = QListWidget()
            self.treffer.setFixedHeight(130)
            self.treffer.itemClicked.connect(lambda it: self._gewaehlt(it.data(Qt.UserRole)))
            self.form.addRow("", self.treffer)
            self.form.setRowVisible(self.treffer, False)
            self.info = label("", "hint", True)
            self.form.addRow("", self.info)
            self.menge = ZahlFeld(None, "z. B. 25 oder 3,5")
            self.menge.setText("" if g("menge") is None else f"{g('menge'):.8f}".rstrip("0").rstrip(".").replace(".", ","))
            self.ein = GeldFeld(g("einstand"), "freiwillig, für Gewinn/Verlust")
            self.hand = ZahlFeld(g("kurs_eur"), "wird aus dem Internet geholt", 4 if (g("kurs_eur") or 9) < 1 else 2)
            self.hand.textEdited.connect(self._von_hand)
            self.menge.textChanged.connect(self._zeigen)
            zeilen = [("Name", self.name), ("Stückzahl", self.menge), ("Insgesamt bezahlt", self.ein), ("Kurs pro Stück in €", self.hand)]
        else:
            self.name.setPlaceholderText("z. B. Bausparkredit" if self.art_ == "schuld" else "z. B. Kameraausrüstung, Genossenschaftsanteil")
            self.wert = GeldFeld(g("wert"))
            zeilen = [("Name", self.name), ("Noch offen" if self.art_ == "schuld" else "Aktueller Wert", self.wert)]
        for t, w in zeilen:
            self.form.addRow(t, w)
        self.sym = SymbolFeld(db, g("symbol") or sym, g("farbe") or farbe)
        self.form.addRow("Symbol", self.sym)
        self.notiz = notizfeld(g("notiz"))
        self.form.addRow("Notiz", self.notiz)
        self.fertig()
        if self.stueck:
            self._zeigen()
            self.such.setFocus()

    def _von_hand(self, *_):
        self.kurs.update(kurs=self.hand.wert(), waehrung="EUR", kurs_eur=self.hand.wert(), kurs_zeit=None)
        self._zeigen()

    def _zeigen(self, *_):
        k, m, e = self.kurs, self.menge.wert(), self.kurs["kurs_eur"]
        t = []
        if k["kuerzel"]:
            t.append(" ".join(x for x in (k["kuerzel"], k["boerse"]) if x))
        if e is not None and k["waehrung"] not in (None, "EUR"):
            t.append(f"{zahl(k['kurs'], 2)} {k['waehrung']}")
        if e is not None and m:
            t.append(f"<b>Wert jetzt: {euro(round(e * m * 100))}</b>")
        self.info.setText(" · ".join(t))

    def _suchen(self):
        from . import kurse
        q = self.such.text().strip()
        if len(q) < 2:
            return
        self.b_such.setEnabled(False)
        self.info.setText("Suche läuft …")

        def da(liste):
            self.b_such.setEnabled(True)
            self.treffer.clear()
            for x in liste:
                it = QListWidgetItem(f"{x['name']}   ·   {x['kuerzel']}   ·   {x['boerse']}" + (f"   ·   {x['typ']}" if x["typ"] else ""))
                it.setData(Qt.UserRole, x)
                self.treffer.addItem(it)
            self.form.setRowVisible(self.treffer, bool(liste))
            self.info.setText("Den passenden Eintrag anklicken. Am besten einen mit Handel in Euro (Wien, Xetra)." if liste else
                              "Nichts gefunden. Du kannst Name und Kurs auch von Hand eintragen.")
        kurse.im_hintergrund(self, lambda: kurse.suchen(q), da, self._panne)

    def _panne(self, text_):
        self.b_such.setEnabled(True)
        self.info.setText(text_ + " Du kannst den Kurs auch von Hand eintragen.")

    def _gewaehlt(self, x):
        from . import kurse
        self.name.setText(x["name"])
        self.info.setText("Kurs wird geladen …")

        def da(k):
            self.kurs.update(k, kuerzel=x["kuerzel"], boerse=x["boerse"])
            self.hand.setText(zahl(k["kurs_eur"], 4 if k["kurs_eur"] < 1 else 2))
            self._zeigen()
        kurse.im_hintergrund(self, lambda: kurse.kurs(x["kuerzel"]), da, self._panne)

    def speichern(self):
        n = self.name.text().strip()
        if not n:
            return "Bitte einen Namen eingeben."
        w = dict(name=n, art=self.art_, symbol=self.sym.symbol, farbe=self.sym.farbe, notiz=text(self.notiz))
        if self.stueck:
            m = self.menge.wert()
            if m is None or m < 0:
                return "Bitte die Stückzahl eingeben."
            w.update(self.kurs, menge=m, einstand=self.ein.cent())
        else:
            if self.wert.cent() is None:
                return "Bitte einen Betrag eingeben."
            w["wert"] = abs(self.wert.cent())
        self.db.save("werte", w, self.id_)
        return None


class NachkaufDialog(Dlg):
    def __init__(self, parent, db, id_):
        r = db.one("SELECT * FROM werte WHERE id=?", (id_,))
        super().__init__(parent, f"{r['name']}: Kauf oder Verkauf", "tauschen")
        self.db, self.id_ = db, id_
        self.was = QComboBox()
        self.was.addItems(["Gekauft", "Verkauft"])
        self.menge, self.betrag = ZahlFeld(None, "Stück"), GeldFeld(None)
        self.form.addRow("Was", self.was)
        self.form.addRow("Stückzahl", self.menge)
        self.form.addRow("Bezahlt", self.betrag)
        self.was.currentIndexChanged.connect(lambda i: self.form.setRowVisible(self.betrag, i == 0))
        self.aussen.addWidget(label("Ändert nur Stückzahl und Einstand. Die Zahlung am Konto trägst du bei Bedarf als Buchung ein.", "hint", True))
        self.fertig()

    def speichern(self):
        m, v = self.menge.wert(), self.was.currentIndex() == 1
        if not m or m <= 0 or (not v and self.betrag.cent() is None):
            return "Bitte Stückzahl und Betrag eingeben."
        return R.nachkauf(self.db, self.id_, m, self.betrag.cent() or 0, v)


class SucheDialog(QDialog):
    """Überall suchen (Strg+K)."""

    def __init__(self, main):
        super().__init__(main)
        self.main, self.db = main, main.db
        self.setWindowTitle("Suchen")
        self.resize(640, 460)
        v = QVBoxLayout(self)
        self.e = QLineEdit()
        self.e.setPlaceholderText("Bezeichnung, Notiz, Kategorie, Fahrzeug, Service oder Betrag …")
        icons.search_icon(self.e)
        self.l = QListWidget()
        v.addWidget(self.e)
        v.addWidget(self.l)
        self.e.textChanged.connect(self._suchen)
        self.e.returnPressed.connect(lambda: self.l.count() and self._auf(self.l.currentItem() or self.l.item(0)))
        self.l.itemActivated.connect(self._auf)

    def _suchen(self, t):
        self.l.clear()
        t = t.strip()
        if len(t) < 2:
            return
        from .core import cent_lesen
        q = "%" + t.replace("%", "").replace("_", "") + "%"
        for r in self.db.all("""SELECT b.*, k.name kat, k.symbol, k.farbe, f.name fz FROM buchungen b LEFT JOIN kategorien k ON k.id=b.kategorie_id
                LEFT JOIN fahrzeuge f ON f.id=b.fahrzeug_id WHERE b.text LIKE ? OR b.notiz LIKE ? OR k.name LIKE ? OR f.name LIKE ? OR ABS(b.betrag)=?
                ORDER BY b.datum DESC LIMIT 80""", (q, q, q, q, cent_lesen(t) if t[0].isdigit() else -1)):
            it = QListWidgetItem(icons.icon(r["symbol"] or ART_SYMBOL[r["art"]][0], r["farbe"] or ART_SYMBOL[r["art"]][1], 16),
                                 f"{datum(r['datum'])}   {r['text']}   {euro(r['betrag'])}" + (f"   · {r['kat']}" if r["kat"] else ""))
            it.setData(Qt.UserRole, ("buchung", r["id"]))
            self.l.addItem(it)
        for tab, sym, ziel in (("fahrzeuge", "auto", "fahrzeuge"), ("fixkosten", "wiederholen", "fix"), ("werte", "verlauf", "wert")):
            for r in self.db.all(f"SELECT id, name FROM {tab} WHERE name LIKE ? OR notiz LIKE ?", (q, q)):
                it = QListWidgetItem(icons.icon(sym, "#6b7280", 16), r["name"])
                it.setData(Qt.UserRole, (ziel, r["id"]))
                self.l.addItem(it)
        for r in self.db.all("SELECT s.arbeit, s.fahrzeug_id, s.km, f.name FROM service s JOIN fahrzeuge f ON f.id=s.fahrzeug_id "
                             "WHERE s.buchung_id IS NULL AND (s.arbeit LIKE ? OR s.notiz LIKE ?)", (q, q)):
            it = QListWidgetItem(icons.icon("werkzeug", "#6b7280", 16), f"{r['name']}: {r['arbeit']} (Service)")
            it.setData(Qt.UserRole, ("fahrzeuge", r["fahrzeug_id"]))
            self.l.addItem(it)
        if self.l.count():
            self.l.setCurrentRow(0)

    def _auf(self, it):
        self.accept()
        self.main.go(it.data(Qt.UserRole))


class ImportDialog(Dlg):
    """Auto-Kosten-Excel übernehmen: Datei wählen → Vorschau → bestätigen."""

    def __init__(self, main, pfad):
        super().__init__(main, "Excel importieren", "import", breite=620)
        from . import excelimport
        self.main, self.x = main, excelimport
        self.d = excelimport.lesen(pfad)
        d = self.d
        gefunden = len(d["tanken"]) + len(d["kosten"]) + len(d["service"])
        ohne = sum(1 for k in d["kosten"] if not k["datum"])
        self.aussen.addWidget(label(
            f"<b>Gefunden:</b> {len(d['fahrzeuge'])} Fahrzeuge ({', '.join(d['fahrzeuge']) or '–'}), {len(d['tanken'])} Tankungen, "
            f"{len(d['kosten'])} Kosten und {len(d['service'])} Service-Arbeiten." if gefunden else
            "In dieser Datei wurden keine passenden Tabellen gefunden. Erkannt werden Blätter „Tanken <Fahrzeug>“ (Datum, km-Stand, Liter, "
            "Preis/l), Kosten (Fahrzeug, Kategorie, Bezeichnung, Betrag) und Service (Fahrzeug, Arbeit, km-Stand).", umbruch=True))
        if d["kosten"] or d["tanken"]:
            s_t, s_k = sum(t["betrag"] for t in d["tanken"]), sum(k["betrag"] for k in d["kosten"])
            self.aussen.addWidget(label(f"Sprit {euro(s_t)}, übrige Kosten {euro(s_k)}, zusammen {euro(s_t + s_k)}. Vergleiche die Summe am besten "
                                        "mit deiner Excel.", umbruch=True))
        if ohne:
            self.aussen.addWidget(label(f"{ohne} Kosten haben kein Datum. Sie zählen beim Fahrzeug mit, fehlen aber in den Monatszahlen, bis du ein "
                                        "Datum einträgst.", "warnBox", True))
        if d["fehler"]:
            self.aussen.addWidget(label("Nicht übernommen werden:\n" + "\n".join(d["fehler"][:8]) + ("\n…" if len(d["fehler"]) > 8 else ""),
                                        "warnBox", True))
        self.aussen.addWidget(label("Schon vorhandene Einträge werden übersprungen. Vorher wird eine Sicherung gemacht, deine Excel bleibt "
                                    "unverändert.", "hint", True))
        self.fertig("Importieren")
        if not gefunden:
            self.findChild(QPushButton, "primary").setEnabled(False)

    def speichern(self):
        try:
            if self.main.backup.has_data():
                self.main.backup._safety_backup()
            n = self.x.uebernehmen(self.main.db, self.d)
        except Exception as e:  # noqa: BLE001
            return f"Der Import hat nicht geklappt, es wurde nichts übernommen: {e}"
        QMessageBox.information(self, "Import fertig", f"{n['tanken']} Tankungen, {n['kosten']} Kosten und {n['service']} Service-Arbeiten übernommen."
                                + (f"\n{n['vorhanden']} waren schon da." if n["vorhanden"] else ""))
        return None


def datei_waehlen(main):
    f, _ = QFileDialog.getOpenFileName(main, "Excel wählen", "", "Excel (*.xlsx *.xlsm)")
    return f


