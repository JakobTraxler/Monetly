"""Alle Eingabefenster."""
import json
from datetime import date
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton,
                               QVBoxLayout, QWidget)

from . import rechnen as R
from .core import ARTEN, Config, FAHRZEUGARTEN, cent_lesen, datum, euro, zahl
from .widgets import (WAEHRUNGEN, DateienFeld, DatumFeld, Dlg, GeldFeld, KursFeld, MitzahlerFeld, SymbolFeld, ZahlFeld, auswahl, fragen, geld, icons, knopf, label,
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


def fahrzeugwahl(db, wert, gruppe=None, leer="Kein Fahrzeug / allgemein"):
    """Fahrzeuge und darunter Wechselkennzeichen / gemeinsame Kosten. currentData: id oder „g<id>“ – mit zuordnung() lesen."""
    g = [(f"g{i}", n, s or "tauschen", f) for i, n, s, f in liste_aus(db, "gruppen", gruppe)]
    return auswahl(liste_aus(db, "fahrzeuge", wert) + g, f"g{gruppe}" if gruppe else wert, leer)


def zahlwahl(db, karte=None, konto=None, neu=True):
    """„Bezahlt mit“: Tankkarten und Konten. currentData: „t<id>“, „k<id>“, None oder „neu“ – mit zahlmittel() lesen."""
    c = QComboBox()
    zahlwahl_fuellen(c, db, f"t{karte}" if karte else f"k{konto}" if konto else None, neu)
    return c


def zahlwahl_fuellen(c, db, wert, neu=True):
    i = int(wert[1:]) if wert else None
    c.blockSignals(True)
    c.clear()
    c.addItem("Keine Angabe", None)
    for j, n, s, f in liste_aus(db, "tankkarten", i if wert and wert[0] == "t" else None):
        firma = db.wert("SELECT firma FROM tankkarten WHERE id=?", (j,))
        c.addItem(icons.icon(s or "zapfsaeule", f or "#b45309", 16), n + (" (Firma zahlt)" if firma else ""), f"t{j}")
    for j, n, s, f in liste_aus(db, "konten", i if wert and wert[0] == "k" else None):
        c.addItem(icons.icon(s or "bank", f, 16), n, f"k{j}")
    if neu:
        c.addItem(icons.icon("plus", "#6b7280", 16), "Neue Tankkarte …", "neu")
    c.setCurrentIndex(max(0, c.findData(wert)))
    c.blockSignals(False)


def zahlmittel(c):
    """(karte_id, konto_id) aus zahlwahl()"""
    d = c.currentData()
    if not d or d == "neu":
        return None, None
    return (int(d[1:]), None) if d[0] == "t" else (None, int(d[1:]))


def neue_tankkarte(parent, db, c):
    """Wurde „Neue Tankkarte …“ gewählt: anlegen und auswählen. → True, wenn das so war"""
    if c.currentData() != "neu":
        return False
    from .dialoge_fahrzeug import KarteDialog
    d = KarteDialog(parent, db)
    zahlwahl_fuellen(c, db, f"t{d.id_}" if d.exec() else None)
    return True


def zuordnung(combo):
    """dict(fahrzeug_id, gruppe_id) aus fahrzeugwahl()"""
    d = combo.currentData()
    return dict(fahrzeug_id=None, gruppe_id=int(d[1:])) if isinstance(d, str) else dict(fahrzeug_id=d, gruppe_id=None)


def stichworte(t):
    """„Rom,  urlaub, Rom“ → „Rom, urlaub“"""
    out = {}
    for x in (t or "").replace(";", ",").split(","):
        if x.strip():
            out.setdefault(x.strip().lower(), x.strip())
    return ", ".join(out.values()) or None


def alle_stichworte(db):
    out = {}
    for r in db.all("SELECT DISTINCT stichworte s FROM buchungen WHERE stichworte IS NOT NULL"):
        for x in r["s"].split(", "):
            out.setdefault(x.lower(), x)
    return sorted(out.values(), key=str.lower)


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
    """Einnahme, Ausgabe, Sparen oder Umbuchung. Seltenes steckt hinter „Mehr“."""

    def __init__(self, parent, db, art="ausgabe", id_=None, vorgabe=None):
        r = dict(db.one("SELECT * FROM buchungen WHERE id=?", (id_,))) if id_ else dict(vorgabe or {})
        self.db, self.id_, self.r, self.art = db, id_, r, r.get("art", art)
        super().__init__(parent, ARTEN[self.art] + (" bearbeiten" if id_ else ""), *ART_SYMBOL[self.art], breite=600)
        g = r.get
        if not id_:
            zuletzt = db.all("""SELECT * FROM (SELECT * FROM buchungen WHERE art=? AND id NOT IN (SELECT buchung_id FROM tankungen)
                AND fixkosten_id IS NULL AND reparatur_id IS NULL ORDER BY id DESC) GROUP BY text ORDER BY id DESC LIMIT 3""", (self.art,))
            if zuletzt:
                self.aussen.insertWidget(1, chips([(f"{z['text']} · {euro(z['betrag'])}", z) for z in zuletzt if z["text"]], self._vorschlag))
        self.betrag = GeldFeld(abs(g("betrag")) if g("betrag") is not None else None)
        self.text = QLineEdit(g("text", ""))
        self.text.setPlaceholderText({"ausgabe": "z. B. Einkauf, Kinokarten …", "einnahme": "z. B. Gehalt Dezember",
                                      "sparen": "z. B. Extra gespart", "umbuchung": "z. B. Bargeld abgehoben"}[self.art])
        self.datum = DatumFeld(g("datum"), optional=True, neu=not id_)
        self.form.addRow("Netto (am Konto)" if self.art == "einnahme" else "Betrag", self.betrag)
        self.form.addRow("Bezeichnung", self.text)
        self.form.addRow("Datum", self.datum)
        self.kat = self.fz = self.km = self.ziel = self.zielkonto = self.entnahme = self.einmalig = self.mit = self.erspart = None
        self.brutto = self.sonder = self.wert = self.stueck = self.stich = self.fremd_w = None
        self.mehr = []                          # Felder, die erst „Mehr“ zeigt
        if self.art in ("ausgabe", "einnahme"):
            self.kat = auswahl(liste_aus(db, "kategorien", g("kategorie_id"), "art=?", (self.art,)), g("kategorie_id"), "Ohne Kategorie")
            self.form.addRow("Kategorie", self.kat)
        if self.art == "einnahme":
            self.brutto = GeldFeld(g("brutto"), "freiwillig, nur zur Information")
            self.sonder = QCheckBox("Sonderzahlung (Urlaubsgeld, Weihnachtsgeld, Prämie …)")
            self.sonder.setChecked(bool(g("sonder")))
            self.abzug = label("", "hint")
            self.details = QPlainTextEdit("\n".join(f"{a}: {euro(b)}" for a, b in json.loads(g("details") or "[]")))
            self.details.setPlaceholderText("Je Zeile ein Teil vom Brutto, z. B.\nGrundgehalt: 1.000\nÜberstunden: 120")
            self.details.setFixedHeight(72)
            self.form.addRow("Brutto", self.brutto)
            self.form.addRow("", self.abzug)
            self.form.addRow("", self.sonder)
            self.form.addRow("Aufgeteilt in", self.details)
            self.brutto.textChanged.connect(self._abzug)
            self.betrag.textChanged.connect(self._abzug)
            self.kat.currentIndexChanged.connect(self._abzug)
        if self.kat is not None and db.wert("SELECT COUNT(*) FROM fahrzeuge"):
            self.fz = fahrzeugwahl(db, g("fahrzeug_id"), g("gruppe_id"))
            self.fz.currentIndexChanged.connect(self._fahrzeug)
            self.km = ZahlFeld(g("km"), "freiwillig")
            self.km.textChanged.connect(self._km_pruefen)
            self.datum.geaendert.connect(self._km_pruefen)
            self.km_hinweis = label("", "warnBox", True)
            self.form.addRow("Fahrzeug", self.fz)
            self.form.addRow("km-Stand", self.km)
            self.form.addRow("", self.km_hinweis)
        if self.art == "sparen":
            self.ziel = auswahl(liste_aus(db, "sparziele", g("sparziel_id")), g("sparziel_id"), "Ohne Ziel")
            self.form.addRow("Sparziel", self.ziel)
        hat_konten = db.wert("SELECT COUNT(*) FROM konten")
        self.konto = auswahl(liste_aus(db, "konten", g("konto_id")), g("konto_id"), "Kein Konto")
        if hat_konten or self.art == "umbuchung":
            self.form.addRow("Von Konto" if self.art in ("umbuchung", "sparen") else "Konto", self.konto)
        if self.art in ("umbuchung", "sparen") and (hat_konten or self.art == "umbuchung"):
            self.zielkonto = auswahl(liste_aus(db, "konten", g("ziel_konto_id")), g("ziel_konto_id"), "Kein Konto")
            self.form.addRow("Auf Konto", self.zielkonto)
        if self.art == "sparen":
            w = liste_aus(db, "werte", g("wert_id"), "menge IS NOT NULL")
            if w:
                self.wert = auswahl(w, g("wert_id"), "Kein Wertpapier")
                self.stueck = ZahlFeld(None, "wird aus Betrag und Kurs berechnet")
                self.stueck.setText(stueck_text(g("stueck")))
                self.form.addRow("Wertpapier gekauft", self.wert)
                self.form.addRow("Stück", self.stueck)
                self.wert.currentIndexChanged.connect(lambda _: self.form.setRowVisible(self.stueck, self.wert.currentData() is not None))
                self.form.setRowVisible(self.stueck, self.wert.currentData() is not None)
            self.entnahme = QCheckBox("Entnahme (Geld kommt aus dem Ersparten zurück)")
            self.entnahme.setChecked((g("betrag") or 0) < 0)
            self.form.addRow("", self.entnahme)
        if self.art == "ausgabe":
            alt = db.all("SELECT p.name, m.betrag FROM mitzahler m JOIN personen p ON p.id=m.person_id WHERE buchung_id=?", (id_ or 0,))
            self.mit = MitzahlerFeld(db, [(x["name"], x["betrag"]) for x in alt])
            self.anteil = GeldFeld(g("anteil") if not alt else None, "ganzer Betrag")
            self.anteil.setToolTip("In Auswertungen zählt dein Anteil, am Konto der volle Betrag. Mit „Wer zahlt mit?“ wird er ausgerechnet.")
            self.erspart = QCheckBox("Aus Erspartem bezahlt (belastet „Übrig“ in diesem Monat nicht)")
            self.erspart.setChecked(bool(g("erspart")))
            self.einmalig = QCheckBox("Große Anschaffung (extra ausweisen, z. B. Autokauf)")
            self.einmalig.setChecked(bool(g("einmalig")))
            self._mehr("Wer zahlt mit?", self.mit, alt)
            self._mehr("Mein Anteil", self.anteil, alt or g("anteil") is not None)
            self._mehr("", self.erspart, g("erspart"))
            self.fremd_w = QComboBox()
            for w in WAEHRUNGEN:
                self.fremd_w.addItem("keine" if w == "EUR" else w, w)
            self.fremd_w.setCurrentIndex(max(0, self.fremd_w.findData(g("fremd_waehrung") or "EUR")))
            self.fremd_b = GeldFeld(g("fremd"), "Betrag in Fremdwährung", g("fremd_waehrung") or "EUR")
            z = QWidget()
            h = QHBoxLayout(z)
            h.setContentsMargins(0, 0, 0, 0)
            h.addWidget(self.fremd_w)
            h.addWidget(self.fremd_b, 1)
            self.kurs = KursFeld(self.datum.iso, g("fremd_kurs"), g("fremd_waehrung") or "CZK")
            self._mehr("Fremdwährung", z, g("fremd_waehrung"))
            self.form.addRow("Wechselkurs", self.kurs)
            self.fremd_w.currentIndexChanged.connect(self._fremd)
            self.fremd_b.textEdited.connect(self._umrechnen)
            self.kurs.geaendert.connect(self._umrechnen)
            self._fremd()
            self._mehr("", self.einmalig, g("einmalig"))
            self.mit.geaendert.connect(self._anteil)
            self.betrag.textChanged.connect(self._anteil)
        if self.art in ("ausgabe", "einnahme"):
            self.stich = QLineEdit(g("stichworte") or "")
            self.stich.setPlaceholderText("mit Beistrich trennen, z. B. Urlaub Rom, Garten")
            self.stich.setToolTip("Damit findest du Buchungen quer über alle Kategorien wieder.\nSchon verwendet: " + (", ".join(alle_stichworte(db)[:20]) or "noch keine"))
            self._mehr("Stichwörter", self.stich, g("stichworte"))
        self.notiz = notizfeld(g("notiz"))
        self.form.addRow("Notiz", self.notiz)
        self.dateien = DateienFeld(db, "buchung_id", id_)
        self.form.addRow("Fotos und Belege", self.dateien)
        if self.mehr:
            self.b_mehr = knopf("Mehr: " + ("Mitzahler, Stichwörter, Anschaffung …" if self.art == "ausgabe" else "Stichwörter"), self._mehr_zeigen, "spalten")
            self.b_mehr.setAutoDefault(False)
            self.aussen.addWidget(self.b_mehr, 0, Qt.AlignLeft)
            self.b_mehr.setVisible(not all(an for _w, an in self.mehr))
        self.fertig()
        self._fahrzeug()
        self._abzug()
        if self.mit:
            self._anteil()
        self.betrag.setFocus()

    def _mehr(self, titel, w, an):
        self.form.addRow(titel, w)
        self.form.setRowVisible(w, bool(an))
        self.mehr.append((w, bool(an)))

    def _mehr_zeigen(self):
        for w, _an in self.mehr:
            self.form.setRowVisible(w, True)
        self.b_mehr.hide()
        QTimer.singleShot(0, self.adjustSize)

    def _anteil(self, *_):
        s, b = self.mit.summe(), self.betrag.cent()
        if self.mit.zeilen:
            self.anteil.setText(euro(max(0, b - s)) if b is not None else "")
        elif not self.anteil.isEnabled():
            self.anteil.clear()
        self.anteil.setEnabled(not self.mit.zeilen)

    def _fremd(self, *_):
        w = self.fremd_w.currentData()
        self.fremd_b.setVisible(w != "EUR")
        self.form.setRowVisible(self.kurs, w != "EUR")
        if w != "EUR":
            self.fremd_b.setzen(self.fremd_b.cent(), w)
            self.kurs.setze_waehrung(w)

    def _umrechnen(self, *_):
        k, b = self.kurs.wert(), self.fremd_b.cent()
        if self.fremd_w.currentData() != "EUR" and k and b:
            self.betrag.setzen(round(b / k))

    def _abzug(self, *_):
        if self.brutto is None:
            return
        lohn = self.kat.currentText() in ("Gehalt", "Sonderzahlung", "Zivildienst / Bundesheer") or self.brutto.cent() or self.sonder.isChecked()
        b, n = self.brutto.cent(), self.betrag.cent()
        for w in (self.brutto, self.sonder, self.details):
            self.form.setRowVisible(w, bool(lohn))
        t = "" if not b or not n else f"Abzüge {euro(b - n)} ({zahl(100 * (b - n) / b, 1)} %)" if n <= b else "Netto ist höher als Brutto. Stimmt das so?"
        self.abzug.setText(t)
        self.form.setRowVisible(self.abzug, bool(t))

    def _vorschlag(self, z):
        self.text.setText(z["text"])
        self.betrag.setText(euro(abs(z["betrag"])))
        for w, k in ((self.kat, "kategorie_id"), (self.konto, "konto_id"), (self.ziel, "sparziel_id"), (self.zielkonto, "ziel_konto_id")):
            if w is not None:
                w.setCurrentIndex(max(0, w.findData(z[k])))
        if self.fz is not None:
            self.fz.setCurrentIndex(max(0, self.fz.findData(f"g{z['gruppe_id']}" if z["gruppe_id"] else z["fahrzeug_id"])))

    def _fahrzeug(self, *_):
        if self.fz is None:
            return
        f = zuordnung(self.fz)["fahrzeug_id"]
        self.form.setRowVisible(self.km, f is not None)
        if f is not None:
            r = self.db.one("SELECT einheit FROM fahrzeuge WHERE id=?", (f,))
            stand = R.aktueller_km(self.db, f)
            self.form.labelForField(self.km).setText("Betriebsstunden" if r["einheit"] == "h" else "km-Stand")
            self.km.setPlaceholderText(f"freiwillig, zuletzt {zahl(stand)}" if stand else "freiwillig")
        self._km_pruefen()
        QTimer.singleShot(0, self.adjustSize)

    def _km_pruefen(self, *_):
        f = zuordnung(self.fz)["fahrzeug_id"]
        p = R.km_problem(self.db, f, self.datum.iso(), self.km.ganz(), self.id_) if f else None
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
            w["kategorie_id"] = self.kat.currentData()
            w["text"] = w["text"] or (self.kat.currentText() if w["kategorie_id"] else ARTEN[self.art])
        if self.fz is not None:
            w.update(zuordnung(self.fz))
            w["km"] = self.km.ganz() if w["fahrzeug_id"] else None
        if self.stich is not None:
            w["stichworte"] = stichworte(self.stich.text())
        if self.brutto is not None:
            teile = []
            for z in self.details.toPlainText().splitlines():
                if z.strip():
                    n, _t, x = z.rpartition(":")
                    if not n.strip() or cent_lesen(x) is None:
                        return f"„{z.strip()}“: Bitte so schreiben: Überstunden: 120"
                    teile.append([n.strip(), cent_lesen(x)])
            w.update(brutto=self.brutto.cent(), sonder=int(self.sonder.isChecked()), details=json.dumps(teile, ensure_ascii=False) if teile else None)
        if self.ziel is not None:
            w["sparziel_id"] = self.ziel.currentData()
        if self.zielkonto is not None:
            w["ziel_konto_id"] = self.zielkonto.currentData()
            if self.art == "umbuchung" and (not w["konto_id"] or not w["ziel_konto_id"]):
                return "Bitte zwei Konten wählen (anlegen unter Vermögen → + Neu → Konto)."
            if w["konto_id"] and w["konto_id"] == w["ziel_konto_id"]:
                return "Bitte zwei verschiedene Konten wählen."
        if self.wert is not None:
            wid = self.wert.currentData()
            w.update(wert_id=wid, stueck=None)
            if wid:
                k = R.kurs_am(self.db, wid, w["datum"] or date.today().isoformat())
                st = self.stueck.wert() or (abs(b) / 100 / k if k else None)
                if not st:
                    return "Für dieses Wertpapier gibt es noch keinen Kurs. Bitte die Stückzahl eintragen."
                w["stueck"] = round(st if b > 0 else -st, 8)
        w["text"] = w["text"] or ARTEN[self.art]
        personen = []
        if self.mit is not None:
            try:
                personen = self.mit.wert()
            except ValueError as e:
                return str(e)
            a = b - sum(c for _n, c in personen) if personen else self.anteil.cent()
            if a is not None and not 0 <= a <= b:
                return "Die Mitzahler zahlen zusammen mehr als den ganzen Betrag." if personen else "Dein Anteil muss zwischen 0 und dem Betrag liegen."
            w.update(anteil=a, einmalig=int(self.einmalig.isChecked()), erspart=int(self.erspart.isChecked()))
            fw, fb = self.fremd_w.currentData(), self.fremd_b.cent()
            an = fw != "EUR" and fb
            w.update(fremd=fb if an else None, fremd_waehrung=fw if an else None, fremd_kurs=round(fb / b, 5) if an else None)
        with self.db.con:
            i = self.db._save("buchungen", w, self.id_)
            if self.mit is not None:
                self.db.con.execute("DELETE FROM mitzahler WHERE buchung_id=?", (i,))
                for n, c in personen:
                    self.db.con.execute("INSERT INTO mitzahler VALUES(?,?,?)", (i, R.person(self.db, n), c))
        self.id_ = i
        self.dateien.uebernehmen(i)
        return None


def stueck_text(m):
    return "" if m is None else f"{m:.8f}".rstrip("0").rstrip(".").replace(".", ",")


class TankDialog(Dlg):
    def __init__(self, parent, db, fahrzeug=None, id_=None):
        r = db.one("SELECT t.*, b.datum, b.betrag, b.notiz, b.konto_id, b.fremd, b.fremd_waehrung, b.fremd_kurs FROM tankungen t JOIN buchungen b ON b.id=t.buchung_id "
                   "WHERE t.id=?", (id_,)) if id_ else None
        super().__init__(parent, "Tankung bearbeiten" if id_ else "Tanken", "zapfsaeule", "#b45309", 600)
        self.db, self.id_, self.r = db, id_, r
        if not fahrzeug and not r:
            fahrzeug = db.wert("SELECT fahrzeug_id FROM tankungen ORDER BY id DESC LIMIT 1")
        fw = r["fahrzeug_id"] if r else fahrzeug
        wae = (r["fremd_waehrung"] if r else None) or "EUR"
        self.fz = auswahl(liste_aus(db, "fahrzeuge", fw), fw)
        self.datum = DatumFeld(r["datum"] if r else None)
        self.km = ZahlFeld(r["km"] if r else None)
        self.liter = ZahlFeld(r["ml"] / 1000 if r else None, "z. B. 45,20", 2)
        self.preis = ZahlFeld((r["fremd"] / 100 / (r["ml"] / 1000) if wae != "EUR" else r["preis"] / 1000) if r else None, "z. B. 1,639", 3)
        self.betrag = GeldFeld((r["fremd"] if wae != "EUR" else r["betrag"]) if r else None, "wird ausgerechnet", wae)
        self.w = QComboBox()
        for k, z in WAEHRUNGEN.items():
            self.w.addItem("Euro" if k == "EUR" else f"{k} ({z})" if z != k else k, k)
        self.w.setCurrentIndex(max(0, self.w.findData(wae)))
        self.kurs = KursFeld(self.datum.iso, r["fremd_kurs"] if r else None, wae if wae != "EUR" else "CZK")
        self.eur = GeldFeld(r["betrag"] if r and wae != "EUR" else None, "was am Konto abgebucht wird")
        self.voll = QCheckBox("Vollgetankt")
        self.voll.setChecked(bool(r["voll"]) if r else True)
        self.voll.setToolTip("Nur von Volltankung zu Volltankung lässt sich der Verbrauch genau rechnen.\nTeilbetankungen zählen beim nächsten Mal mit.")
        self.betreiber = QLineEdit(r["betreiber"] or "" if r else "")
        self.ort = QLineEdit(r["ort"] or "" if r else "")
        self.land = QComboBox()
        self.land.setEditable(True)
        self.land.addItems(["AT", "CZ", "DE", "IT", "SI", "HU", "SK", "CH"])
        self.land.setCurrentText((r["land"] or "") if r else "AT")
        letzte = r or db.one("SELECT t.karte_id, b.konto_id FROM tankungen t JOIN buchungen b ON b.id=t.buchung_id ORDER BY t.id DESC LIMIT 1")
        self.zahlt = zahlwahl(db, letzte["karte_id"] if letzte else None, letzte["konto_id"] if letzte else None)
        self.rabatt = GeldFeld(r["rabatt"] if r else None, "kein Rabatt")
        self.rabatt.setToolTip("Rabatt auf die ganze Tankung, inklusive Steuer.\nDer Betrag darunter ist das, was wirklich bezahlt wird.")
        self._rabatt_hand = bool(r)             # selbst eingetragene Rabatte werden nicht überschrieben
        self.notiz = notizfeld(r["notiz"] if r else "")
        self.info = label("", "bannerLocked", True)
        self.funde = QVBoxLayout()              # Vorschläge aus Fotos
        self.aussen.insertLayout(1, self.funde)
        self.dateien = DateienFeld(db, "buchung_id", r["buchung_id"] if r else None)
        self.dateien.neue_dateien.connect(self._lesen)
        self.form.addRow("Beleg und Tacho", self.dateien)
        for t, w in (("Fahrzeug", self.fz), ("Datum", self.datum), ("Bezahlt mit", self.zahlt), ("km-Stand", self.km), ("Liter", self.liter), ("Preis pro Liter", self.preis),
                     ("Rabatt", self.rabatt), ("Betrag", self.betrag), ("Währung", self.w), ("Wechselkurs", self.kurs), ("In Euro", self.eur), ("", self.voll), ("", self.info),
                     ("Tankstelle", self._wo())):
            self.form.addRow(t, w)
        self.form.addRow("Notiz", self.notiz)
        orte = db.all("SELECT betreiber, ort, land FROM tankungen WHERE ort IS NOT NULL OR betreiber IS NOT NULL "
                      "GROUP BY betreiber, ort ORDER BY MAX(id) DESC LIMIT 4") if not id_ else []
        if orte:
            self.aussen.insertWidget(1, chips([(" ".join(x for x in (o["betreiber"], o["ort"]) if x), o) for o in orte], self._ort))
        self._auto = None                       # welches Feld Monetly ausgerechnet hat
        self.liter.textEdited.connect(lambda *_: self._rechnen("liter"))
        self.preis.textEdited.connect(lambda *_: self._rechnen("preis"))
        self.betrag.textEdited.connect(lambda *_: self._rechnen("betrag"))
        self.rabatt.textEdited.connect(self._rabatt_geaendert)
        self.zahlt.activated.connect(self._karte)
        self.betreiber.textChanged.connect(self._rabatt_neu)
        self.datum.geaendert.connect(self._rabatt_neu)
        self.w.currentIndexChanged.connect(self._waehrung)
        self.kurs.geaendert.connect(self._umrechnen)
        self.eur.textEdited.connect(self._zeigen)
        for s in (self.km.textChanged, self.fz.currentIndexChanged, self.datum.geaendert, self.voll.toggled):
            s.connect(self._zeigen)
        self.fertig()
        self._waehrung()
        self._zeigen()
        self.km.setFocus()

    def _wo(self):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        self.betreiber.setPlaceholderText("Name")
        self.ort.setPlaceholderText("Ort")
        self.land.setToolTip("Land")
        for x, s in ((self.betreiber, 3), (self.ort, 3), (self.land, 1)):
            h.addWidget(x, s)
        return w

    def _ort(self, o):
        self.betreiber.setText(o["betreiber"] or "")
        self.ort.setText(o["ort"] or "")
        self.land.setCurrentText(o["land"] or "")

    # ------------------------------------------------------------ Fotos lesen
    def _lesen(self, dateien):
        """Neue Fotos im Hintergrund lesen. Eingetragen wird erst mit „Übernehmen“."""
        from . import belege, ki, kurse, texterkennung
        if not texterkennung.moeglich() or not Config().get("belege_lesen", True):
            return
        orte = belege.bekannte_orte(self.db)
        fz = [(f["id"], R.aktueller_km(self.db, f["id"])) for f in self.db.all("SELECT id FROM fahrzeuge WHERE archiv=0")]
        mit_ki = ki.aktiv()
        for d in [x for x in dateien if belege.lesbar(x)][:6]:
            zeile = QWidget()
            h = QHBoxLayout(zeile)
            h.setContentsMargins(0, 0, 0, 0)
            t = label(f"„{Path(d).name}“ wird gelesen" + (", die KI kann beim ersten Mal eine Minute brauchen …" if mit_ki else " …"), "infoText", True)
            h.addWidget(t, 1)
            self.funde.addWidget(zeile)

            def da(f, t=t, h=h, d=d):
                if f["art"] is None:
                    t.setText(f"„{Path(d).name}“: Weder Tankbeleg noch Tacho erkannt." + ("" if mit_ki else " Mit der freiwilligen KI (Einstellungen → Belege lesen) klappt es öfter."))
                    return
                t.setText(self._fundtext(f))
                b = knopf("Übernehmen", lambda: (self._uebernehmen(f), b.setText("Übernommen"), b.setEnabled(False)), art="primary")
                b.setAutoDefault(False)
                h.addWidget(b)
            kurse.im_hintergrund(self, lambda d=d: belege.auswerten(d, orte, fz, mit_ki), da, lambda x, t=t: t.setText(x), eigener_text=True)

    def _fundtext(self, f):
        pr = "" if f["sicher"] else "  <b>Bitte prüfen.</b>"
        if f["art"] == "tacho":
            n = self.db.wert("SELECT name FROM fahrzeuge WHERE id=?", (f["fahrzeug_id"],)) if f["fahrzeug_id"] else None
            return f"Tacho: <b>{zahl(f['km'])} km</b>" + (f" ({n})" if n else "") + pr
        t = [datum(f["datum"]) if f["datum"] else "", f"<b>{zahl(f['liter'], 2)} l</b>", f"{zahl(f['preis'], 3)} pro Liter", f"<b>{geld(round(f['betrag'] * 100), f['waehrung'])}</b>",
             " ".join(x for x in (f["betreiber"], f["ort"]) if x)]
        return "Beleg: " + " · ".join(x for x in t if x) + pr

    def _uebernehmen(self, f):
        if f["art"] == "tacho":
            if f["fahrzeug_id"]:
                self.fz.setCurrentIndex(max(0, self.fz.findData(f["fahrzeug_id"])))
            self.km.setText(zahl(f["km"]))
            return
        self.w.setCurrentIndex(max(0, self.w.findData(f["waehrung"])))
        if f["datum"]:
            from PySide6.QtCore import QDate
            self.datum.d.setDate(QDate.fromString(f["datum"], "yyyy-MM-dd"))
        self.liter.setText(zahl(f["liter"], 2))
        self.preis.setText(zahl(f["preis"], 3))
        self.betrag.setzen(round(f["betrag"] * 100))
        # Am Beleg steht der Preis an der Säule. Passt Liter × Preis, darf ein Rabatt der Tankkarte den Betrag noch senken
        self._auto = "betrag" if abs(f["liter"] * f["preis"] - f["betrag"]) < 0.02 else None
        for w, k in ((self.betreiber, "betreiber"), (self.ort, "ort")):
            if f[k]:
                w.setText(f[k])
        if f["land"]:
            self.land.setCurrentText(f["land"])
        self._rabatt_neu()
        self._umrechnen()
        self._zeigen()

    # ------------------------------------------------------------ Rechnen
    def _waehrung(self, *_):
        w = self.w.currentData()
        self.betrag.setzen(self.betrag.cent(), w)
        self.preis.setPlaceholderText("z. B. 1,639" if w == "EUR" else f"in {w}")
        for x in (self.kurs, self.eur):
            self.form.setRowVisible(x, w != "EUR")
        self._rabatt_neu()
        if w != "EUR":
            self.kurs.setze_waehrung(w)
        QTimer.singleShot(0, self.adjustSize)

    def _umrechnen(self, *_):
        k, b = self.kurs.wert(), self.betrag.cent()
        if self.w.currentData() != "EUR" and k and b:
            self.eur.setzen(round(b / k))

    # ------------------------------------------------------------ Tankkarte und Rabatt
    def _karte(self, *_):
        neue_tankkarte(self, self.db, self.zahlt)
        self._rabatt_neu()

    def _rabatt_geaendert(self, *_):
        self._rabatt_hand = True
        self._rechnen("rabatt")

    def _rab(self):
        return max(0, self.rabatt.cent() or 0) if self.w.currentData() == "EUR" else 0

    def _rabatt_neu(self, *_):
        """Rabatt der gewählten Karte vorschlagen, solange er nicht selbst eingetragen wurde."""
        karte, _k = zahlmittel(self.zahlt)
        je = R.karten_rabatt(self.db, karte, self.betreiber.text(), self.datum.iso()) if karte and self.w.currentData() == "EUR" else 0
        alt = self.rabatt.cent()
        if not self._rabatt_hand:
            li = self.liter.wert()
            neu = round(li * je / 10) if je and li and li > 0 else None
            if neu != alt:
                self.rabatt.setzen(neu)
                if self._auto == "betrag":
                    self._rechnen("rabatt")
                elif self._auto == "preis":
                    self._rechnen("betrag")
        self.form.setRowVisible(self.rabatt, self.w.currentData() == "EUR" and bool(karte or self.rabatt.text().strip()))
        self._zeigen()

    def _rechnen(self, feld):
        """Aus zwei Werten den dritten ausrechnen; selbst Eingetipptes wird nie überschrieben, außer der Betrag folgt Liter × Preis."""
        if self._auto == feld:
            self._auto = None
        if feld == "liter" and not self._rabatt_hand:
            karte, _k = zahlmittel(self.zahlt)
            je, x = R.karten_rabatt(self.db, karte, self.betreiber.text(), self.datum.iso()) if karte and self.w.currentData() == "EUR" else 0, self.liter.wert()
            self.rabatt.setzen(round(x * je / 10) if je and x and x > 0 else None)
        li, p, b, r = self.liter.wert(), self.preis.wert(), self.betrag.cent(), self._rab()
        if feld == "betrag" and li and b and (not p or self._auto == "preis"):
            self.preis.setText(zahl((b + r) / 100 / li, 3))
            self._auto = "preis"
        elif feld != "betrag" and li and p and self._auto != "preis":
            self.betrag.setzen(round(li * p * 100 + 1e-7) - r)
            self._auto = "betrag"
        elif feld in ("liter", "rabatt") and self._auto == "preis" and li and b:
            self.preis.setText(zahl((b + r) / 100 / li, 3))
        self._umrechnen()
        self._zeigen()

    def _zeigen(self, *_):
        f, km, d = self.fz.currentData(), self.km.ganz(), self.datum.iso()
        if f is None:
            return
        stand = R.aktueller_km(self.db, f)
        self.km.setPlaceholderText(f"zuletzt {zahl(stand)}" if stand else "")
        teile = []
        if self.w.currentData() != "EUR" and self.eur.cent() and self.liter.wert():
            teile.append(f"{zahl(self.eur.cent() / 100 / self.liter.wert(), 3)} € pro Liter")
        if self._rab() and self.betrag.cent():
            teile.append(f"An der Säule {euro(self.betrag.cent() + self._rab())}, abzüglich {euro(self._rab())} Rabatt")
        karte, _k = zahlmittel(self.zahlt)
        if karte and self.db.wert("SELECT firma FROM tankkarten WHERE id=?", (karte,)):
            teile.append("Die Firma zahlt: zählt beim Fahrzeug, aber nicht zu deinen Ausgaben")
        if km is None and self.liter.wert():
            teile.append("Ohne km-Stand wird die Tankung mit „km fehlt“ markiert")
        if km is not None:
            bid = self.r["buchung_id"] if self.r else None
            p = R.km_problem(self.db, f, d, km, bid)
            if p:
                teile.append(f"<b>Passt der km-Stand?</b> {p}")
            else:
                v = self.db.one("SELECT MAX(km) km FROM tankungen WHERE fahrzeug_id=? AND km<? AND id IS NOT ?", (f, km, self.id_))
                if v["km"]:
                    teile.append(f"{zahl(km - v['km'])} km gefahren")
                    vb = R.verbrauch_bis(self.db, f, d, km, self.liter.wert(), self.id_) if self.voll.isChecked() else None
                    if vb:
                        teile.append(f"<b>{zahl(vb, 2)} l/100 km</b>")
        self.info.setText(" · ".join(teile))
        self.form.setRowVisible(self.info, bool(teile))

    def speichern(self):
        km, li, p, b, w = self.km.ganz(), self.liter.wert(), self.preis.wert(), self.betrag.cent(), self.w.currentData()
        if self.fz.currentData() is None:
            return "Bitte zuerst ein Fahrzeug anlegen."
        if km is not None and km <= 0:
            return "Bitte den km-Stand prüfen."
        if km is None and not self.datum.iso():
            return "Bitte den km-Stand oder das Datum eingeben."
        if not li or li <= 0 or not p or p <= 0 or not b or b <= 0:
            return "Bitte Liter und Preis (oder Betrag) eingeben."
        if km and self.db.one("SELECT 1 FROM tankungen WHERE fahrzeug_id=? AND km=? AND id IS NOT ?", (self.fz.currentData(), km, self.id_)):
            return "Bei diesem km-Stand gibt es schon eine Tankung."
        rab, (karte, konto) = self._rab(), zahlmittel(self.zahlt)
        if abs(li * p * 100 - rab - b) > (5 if w == "EUR" else 100) and not fragen(
                self, "Betrag prüfen", f"{zahl(li, 2)} l × {zahl(p, 3)}{f' abzüglich {geld(rab, w)} Rabatt' if rab else ''} ergibt {geld(round(li * p * 100) - rab, w)}, eingetragen sind {geld(b, w)}.",
                "Trotzdem speichern"):
            return "Liter, Preis und Betrag passen nicht zusammen."
        fremd = {}
        preis, eur = round(p * 1000), b
        if w != "EUR":
            eur = self.eur.cent()
            if not eur or eur < 0:
                return "Bitte den Wechselkurs oder den Betrag in Euro eingeben."
            fremd, preis = dict(fremd=b, fremd_waehrung=w, fremd_kurs=round(b / eur, 5)), round(eur * 10 / li)
        bid = self.db.tankung_speichern(dict(
            fahrzeug_id=self.fz.currentData(), datum=self.datum.iso(), km=km, ml=round(li * 1000), preis=preis, betrag=eur,
            voll=self.voll.isChecked(), ort=text(self.ort), land=self.land.currentText().strip().upper() or None, betreiber=text(self.betreiber),
            rabatt=rab or None, karte_id=karte, konto_id=konto, notiz=text(self.notiz), **fremd), self.id_)
        self.dateien.uebernehmen(bid)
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
        self.sorte = QComboBox()
        for k, t in (("diesel", "Diesel"), ("super95", "Super 95"), ("andere", "Andere / keine")):
            self.sorte.addItem(t, k)
        self.sorte.setCurrentIndex(max(0, self.sorte.findData(g("sorte") or "diesel")))
        self.sorte.setToolTip("Für den Vergleich mit den Spritpreisen")
        self.fin, self.lack, self.bj, self.motor = (QLineEdit(g(k) or "") for k in ("fin", "lack", "baujahr", "motor"))
        self.fin.setPlaceholderText("Fahrgestellnummer, steht im Zulassungsschein")
        self.lack.setPlaceholderText("Farbe")
        self.bj.setPlaceholderText("Baujahr, z. B. 2015")
        self.motor.setPlaceholderText("z. B. 2.0 TDI, 110 kW")
        self.kauf_d = DatumFeld(g("kauf_datum"), True, False, "unbekannt")
        k_ = db.wert("SELECT SUM(b.betrag) FROM buchungen b JOIN kategorien k ON k.id=b.kategorie_id WHERE b.fahrzeug_id=? AND b.art='ausgabe' AND k.name='Fahrzeug: Kauf'", (id_ or 0,))
        self.kauf_p = GeldFeld(g("kauf_preis"), f"aus deiner Buchung: {euro(k_)}" if k_ else "Kaufpreis")
        self.kauf_km = ZahlFeld(g("kauf_km"), "km beim Kauf")
        self.kauf_b = QCheckBox("Kaufpreis auch als Ausgabe eintragen")
        self.kauf_b.setToolTip("Nur nötig, wenn der Kauf in deinen Ausgaben aufscheinen soll")
        self.kauf_b.setVisible(not k_)
        self.verk_d, self.verk_p = DatumFeld(g("verkauf_datum"), True, False, "unbekannt"), GeldFeld(g("verkauf_preis"), "Verkaufspreis")
        self.felder = QPlainTextEdit("\n".join(f"{k}: {v}" for k, v in json.loads(g("felder") or "[]")))
        self.felder.setPlaceholderText("Je Zeile ein Eintrag, z. B.\nÖlsorte: 5W-30\nReifen: 225/45 R17")
        self.felder.setFixedHeight(92)
        self.notiz = notizfeld(g("notiz"))
        self.archiv = QCheckBox("Verkauft / nicht mehr anzeigen (Daten bleiben erhalten)")
        self.archiv.setChecked(bool(g("archiv")))
        for t, w in (("Name", self.name), ("Art", self.art), ("Symbol", self.sym), ("Kennzeichen", _neben(self.kz, self.lack, self.bj)), ("FIN", self.fin), ("Motor", self.motor),
                     ("Gekauft am", self.kauf_d), ("Kaufpreis", _neben(self.kauf_p, self.kauf_km)), ("", self.kauf_b), ("Zählt und tankt", _neben(self.einheit, self.sorte, self.tank)),
                     ("Eigene Felder", self.felder), ("Notiz", self.notiz), ("", self.archiv), ("Verkauft am", self.verk_d), ("Verkaufspreis", self.verk_p)):
            self.form.addRow(t, w)
        self.archiv.toggled.connect(self._verkauft)
        self._verkauft(self.archiv.isChecked())
        self.fertig()

    def _verkauft(self, an):
        self.form.setRowVisible(self.verk_d, an)
        self.form.setRowVisible(self.verk_p, an)
        if self.isVisible():
            self.adjustSize()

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
        for w, t in ((self.kauf_p, "Der Kaufpreis"), (self.verk_p, "Der Verkaufspreis")):
            if w.text().strip() and w.cent() is None:
                return f"{t} ist keine Zahl."
            if (w.cent() or 0) < 0:
                return f"{t} darf nicht negativ sein."
        if self.kauf_km.text().strip() and self.kauf_km.ganz() is None:
            return "Die km beim Kauf sind keine Zahl."
        buchen = not self.kauf_b.isHidden() and self.kauf_b.isChecked() and self.kauf_p.cent()
        weg = self.archiv.isChecked()
        f = [[t.strip() for t in z.split(":", 1)] if ":" in z else [z.strip(), ""] for z in self.felder.toPlainText().splitlines() if z.strip()]
        self.id_ = self.db.save("fahrzeuge", dict(
            name=n, art=self.art.currentText().strip() or None, symbol=self.sym.symbol, farbe=self.sym.farbe, kennzeichen=text(self.kz),
            einheit=self.einheit.currentData(), tank=self.tank.ganz(), sorte=self.sorte.currentData(), felder=json.dumps(f, ensure_ascii=False), notiz=text(self.notiz),
            archiv=int(weg), fin=text(self.fin), lack=text(self.lack), baujahr=text(self.bj), motor=text(self.motor), kauf_datum=self.kauf_d.iso(), kauf_km=self.kauf_km.ganz(),
            kauf_preis=None if buchen else self.kauf_p.cent(),        # als Buchung steht der Betrag nur dort, nie doppelt
            verkauf_datum=self.verk_d.iso() if weg else None, verkauf_preis=self.verk_p.cent() if weg else None), self.id_)
        if buchen:
            with self.db.con:
                self.db._save("buchungen", dict(art="ausgabe", datum=self.kauf_d.iso(), betrag=self.kauf_p.cent(), text=f"Kauf {n}", kategorie_id=self.db.kategorie("Fahrzeug: Kauf"),
                                                fahrzeug_id=self.id_, km=self.kauf_km.ganz(), einmalig=1))
        return None


def _neben(*ws):
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    for x in ws:
        h.addWidget(x, 1)
    return w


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


class SucheDialog(QDialog):
    """Überall suchen (Strg+K)."""

    def __init__(self, main):
        super().__init__(main)
        self.main, self.db = main, main.db
        self.setWindowTitle("Suchen")
        self.resize(640, 460)
        v = QVBoxLayout(self)
        self.e = QLineEdit()
        self.e.setPlaceholderText("Bezeichnung, Notiz, Kategorie, Stichwort, Teilenummer oder Betrag …")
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
        q = "%" + t.replace("%", "").replace("_", "") + "%"
        for r in self.db.all("""SELECT b.*, k.name kat, k.symbol, k.farbe, f.name fz FROM buchungen b LEFT JOIN kategorien k ON k.id=b.kategorie_id
                LEFT JOIN fahrzeuge f ON f.id=b.fahrzeug_id WHERE b.text LIKE ? OR b.notiz LIKE ? OR k.name LIKE ? OR f.name LIKE ? OR b.stichworte LIKE ? OR ABS(b.betrag)=?
                ORDER BY b.datum DESC LIMIT 80""", (q, q, q, q, q, cent_lesen(t) if t[0].isdigit() else -1)):
            it = QListWidgetItem(icons.icon(r["symbol"] or ART_SYMBOL[r["art"]][0], r["farbe"] or ART_SYMBOL[r["art"]][1], 16),
                                 f"{datum(r['datum'])}   {r['text']}   {euro(r['betrag'])}" + (f"   · {r['kat']}" if r["kat"] else ""))
            it.setData(Qt.UserRole, ("buchung", r["id"]))
            self.l.addItem(it)
        for tab, sym, ziel in (("fahrzeuge", "auto", "fahrzeuge"), ("fixkosten", "wiederholen", "fix"), ("werte", "verlauf", "wert")):
            for r in self.db.all(f"SELECT id, name FROM {tab} WHERE name LIKE ? OR notiz LIKE ?", (q, q)):
                it = QListWidgetItem(icons.icon(sym, "#6b7280", 16), r["name"])
                it.setData(Qt.UserRole, (ziel, r["id"]))
                self.l.addItem(it)
        for r in self.db.all("""SELECT DISTINCT r.id, r.name, r.datum, f.name fz FROM reparaturen r JOIN fahrzeuge f ON f.id=r.fahrzeug_id LEFT JOIN teile t ON t.reparatur_id=r.id
                WHERE r.name LIKE ? OR r.notiz LIKE ? OR t.name LIKE ? OR t.nummer LIKE ? OR t.haendler LIKE ? ORDER BY r.datum DESC LIMIT 60""", (q,) * 5):
            it = QListWidgetItem(icons.icon("werkzeug", "#dc2626", 16), f"{datum(r['datum'])}   {r['fz']}: {r['name']}   · Reparatur/Service")
            it.setData(Qt.UserRole, ("reparatur", r["id"]))
            self.l.addItem(it)
        if self.l.count():
            self.l.setCurrentRow(0)

    def _auf(self, it):
        self.accept()
        self.main.go(it.data(Qt.UserRole))


class ImportDialog(Dlg):
    """Auto-Kosten-Excel übernehmen: Vorschau → bestätigen."""

    def __init__(self, main, daten):
        super().__init__(main, "Excel importieren", "import", breite=620)
        from . import excelimport
        self.main, self.x = main, excelimport
        self.d = d = daten
        gefunden = len(d["tanken"]) + len(d["kosten"]) + len(d["service"])
        ohne = sum(1 for k in d["kosten"] if not k["datum"])
        self.aussen.addWidget(label(
            f"<b>Gefunden:</b> {len(d['fahrzeuge'])} Fahrzeuge ({', '.join(d['fahrzeuge']) or '–'}), {len(d['tanken'])} Tankungen, "
            f"{len(d['kosten'])} Kosten und {len(d['service'])} Service-Arbeiten." if gefunden else
            "In dieser Datei wurden keine passenden Tabellen gefunden. Erkannt werden Blätter „Tanken <Fahrzeug>“ (Datum, km-Stand, Liter, "
            "Preis/l), Kosten (Fahrzeug, Kategorie, Bezeichnung, Betrag), Service (Fahrzeug, Arbeit, km-Stand) und Finanz-Tabellen mit Gehalt "
            "(Datum, Brutto, Netto) und „Fix Kosten“.", umbruch=True))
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
    f, _ = QFileDialog.getOpenFileName(main, "Excel, Kontoauszug oder Tankkarten-Abrechnung wählen", "", "Excel, Kontoauszug und Tankkarte (*.xlsx *.xlsm *.csv *.xml *.ofx *.pdf);;Alle Dateien (*)")
    return f


