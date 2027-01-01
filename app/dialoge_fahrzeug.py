"""Eingabefenster für Reparaturen/Service, gemeinsame Kosten (Wechselkennzeichen), Intervalle und Tankkarten-Abrechnungen."""
import html

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QHeaderView, QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox, QSpinBox, QTableWidget, QTableWidgetItem, QToolButton, QWidget)

from . import rechnen as R
from .core import REPARATURARTEN, cent_lesen, datum, euro, zahl, zahl_lesen
from .dialoge import neue_tankkarte, notizfeld, text, zahlmittel, zahlwahl
from .tabelle import Tabelle
from .widgets import DateienFeld, DatumFeld, Dlg, GeldFeld, SymbolFeld, ZahlFeld, auswahl, icons, knopf, label, liste_aus

STATUS = {"fertig": "Fertig", "arbeit": "In Arbeit", "geplant": "Geplant"}
KATEGORIE = {"reparatur": "Fahrzeug: Reparatur", "service": "Fahrzeug: Wartung", "sonstiges": "Fahrzeug: Zubehör"}
SPALTEN = [("Teil oder Arbeit", 0), ("Menge", 62), ("Preis", 84), ("Wieder nach km", 112), ("oder Monaten", 104), ("Teilenummer", 116), ("Händler", 110)]


def _z(n):
    return "" if n is None else zahl(n)


class ReparaturDialog(Dlg):
    """Reparatur oder Service als Mappe. Pflicht ist nur der Name; es zählt immer der eingetragene Gesamtpreis."""

    def __init__(self, parent, db, fahrzeug=None, id_=None, art="reparatur", dateien=()):
        r = db.one("SELECT * FROM reparaturen WHERE id=?", (id_,)) if id_ else None
        self.db, self.id_, self.r = db, id_, r
        art = r["art"] if r else art
        super().__init__(parent, REPARATURARTEN[art][0] + (" bearbeiten" if id_ else " eintragen"), *REPARATURARTEN[art][1:], breite=860)
        g = (lambda k: r[k]) if r else (lambda k: None)
        fz = r["fahrzeug_id"] if r else fahrzeug or db.wert("SELECT fahrzeug_id FROM tankungen ORDER BY id DESC LIMIT 1") or db.wert("SELECT id FROM fahrzeuge WHERE archiv=0")
        if not id_ and db.wert("SELECT COUNT(*) FROM reparaturen"):
            self.b_vor = knopf("Aus Vorlage …", self._vorlagen, "kopieren")
            self.b_vor.setAutoDefault(False)
            self.kopf.addWidget(self.b_vor)
        self.name = QLineEdit(g("name") or "")
        self.name.setPlaceholderText("z. B. Fahrwerk vorne, Ölservice, Pickerl")
        self.fz = auswahl(liste_aus(db, "fahrzeuge", fz), fz)
        self.art, self.status = QComboBox(), QComboBox()
        for k, (t, s, f) in REPARATURARTEN.items():
            self.art.addItem(icons.icon(s, f, 16), t, k)
        for k, t in STATUS.items():
            self.status.addItem(t, k)
        self.art.setCurrentIndex(self.art.findData(art))
        self.status.setCurrentIndex(self.status.findData(g("status") or "fertig"))
        self.datum = DatumFeld(g("datum"), True, not id_)
        self.km = ZahlFeld(g("km"))
        self.hinweis = label("", "hint", True)
        self.form.addRow("Name", self.name)
        self.form.addRow("Fahrzeug", self._neben(self.fz, self.art, self.status))
        self.form.addRow("Datum", self.datum)
        self.form.addRow("km-Stand", self.km)
        self.form.addRow("", self.hinweis)
        teile = db.all("SELECT * FROM teile WHERE reparatur_id=? ORDER BY id", (id_ or 0,))
        self.erledigt = {t["name"].lower(): t["erledigt"] for t in teile}
        self.t = Tabelle(SPALTEN, [self._teilzeile(t) for t in teile])
        self.form.addRow("Teile und\nArbeiten", self.t)
        self.summe = label("", "hint")
        self.b_summe = knopf("Als Gesamtpreis übernehmen", self._summe_nehmen)
        self.b_summe.setAutoDefault(False)
        self.form.addRow("", self._neben(self.summe, self.b_summe, None))
        zahl_ = db.all("SELECT * FROM buchungen WHERE reparatur_id=? ORDER BY datum, id", (id_ or 0,))
        self.zahlungen = [dict(z) for z in zahl_]
        konto = zahl_[0]["konto_id"] if zahl_ else None
        self.preis = GeldFeld(sum(z["betrag"] for z in zahl_) if zahl_ else None, "leer = noch keine Kosten")
        self.konto = auswahl(liste_aus(db, "konten", konto), konto, "Kein Konto")
        self.konto.setVisible(bool(db.wert("SELECT COUNT(*) FROM konten")))
        self.b_teilen = knopf("Mehrere Zahlungen …", self._teilen)
        self.b_teilen.setAutoDefault(False)
        self.form.addRow("Gesamtpreis", self._neben(self.preis, self.konto, self.b_teilen))
        self.tz = Tabelle([("Bezahlt am (leer = ohne Datum)", 220), ("Betrag", 110), ("Wofür", 0)], [], 120)
        self.form.addRow("Zahlungen", self.tz)
        self.geteilt = False
        self.form.setRowVisible(self.tz, False)
        if len(zahl_) > 1:
            self._teilen()
        self.notiz = notizfeld(g("notiz"))
        self.form.addRow("Notiz", self.notiz)
        self.dateien = DateienFeld(db, "reparatur_id", id_)
        self.dateien.dazu(list(dateien))
        self.form.addRow("Fotos und\nRechnungen", self.dateien)
        self.t.itemChanged.connect(self._zeigen)
        self.tz.itemChanged.connect(self._zahlung_neu)
        for s in (self.km.textChanged, self.datum.geaendert, self.fz.currentIndexChanged, self.preis.textChanged):
            s.connect(self._zeigen)
        self.fertig()
        self._zeigen()
        self.name.setFocus()

    @staticmethod
    def _neben(*ws):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        for x in ws:
            h.addStretch() if x is None else h.addWidget(x, 0 if isinstance(x, QToolButton) else 1)
        return w

    @staticmethod
    def _teilzeile(t):
        return [t["name"], t["menge"], euro(t["preis"]) if t["preis"] is not None else "", _z(t["intervall_km"]), _z(t["intervall_monate"]), t["nummer"], t["haendler"]]

    def _vorlagen(self):
        m = QMenu(self)
        for r in self.db.all("SELECT r.*, f.name fz FROM (SELECT * FROM reparaturen ORDER BY id) r JOIN fahrzeuge f ON f.id=r.fahrzeug_id GROUP BY r.name, r.fahrzeug_id "
                             "ORDER BY MAX(r.id) DESC LIMIT 25"):
            m.addAction(icons.icon(*REPARATURARTEN[r["art"]][1:], 16), f"{r['name']}  ({r['fz']})".replace("&", "&&")).triggered.connect(lambda _=0, i=r["id"]: self.vorlage(i))
        m.exec(self.b_vor.mapToGlobal(self.b_vor.rect().bottomLeft()))

    def vorlage(self, i):
        r = self.db.one("SELECT * FROM reparaturen WHERE id=?", (i,))
        self.name.setText(r["name"])
        self.art.setCurrentIndex(self.art.findData(r["art"]))
        self.fz.setCurrentIndex(max(0, self.fz.findData(r["fahrzeug_id"])))
        self.t.setzen([self._teilzeile(t) for t in self.db.all("SELECT * FROM teile WHERE reparatur_id=? ORDER BY id", (i,))])
        self._zeigen()

    def _teile(self):
        """[(Teil als dict)] oder ValueError mit verständlichem Text"""
        out = []
        for n, menge, preis, km, mo, nr, hd in self.t.werte():
            if not n:
                raise ValueError("Bei einem Teil fehlt der Name.")
            for w, t in ((preis, "Preis"), (km, "Intervall in km"), (mo, "Intervall in Monaten")):
                if w and zahl_lesen(w) is None:
                    raise ValueError(f"„{n}“: {t} „{w}“ ist keine Zahl.")
            out.append(dict(name=n, menge=menge or None, preis=cent_lesen(preis), intervall_km=round(zahl_lesen(km)) if zahl_lesen(km) else None,
                            intervall_monate=round(zahl_lesen(mo)) if zahl_lesen(mo) else None, nummer=nr or None, haendler=hd or None))
        return out

    def _summe_nehmen(self):
        self.preis.setText(euro(self._teilsumme()))

    def _teilsumme(self):
        return sum(cent_lesen(z[2]) or 0 for z in self.t.werte())

    def _zeigen(self, *_):
        f, km, d = self.fz.currentData(), self.km.ganz(), self.datum.iso()
        stand = R.aktueller_km(self.db, f)
        self.km.setPlaceholderText(f"freiwillig, zuletzt {zahl(stand)}" if stand else "freiwillig")
        t = []
        p = R.km_problem(self.db, f, d, km, *[z["id"] for z in self.zahlungen[:1]]) if km is not None else None
        if p:
            t.append(f"<b>Passt der km-Stand?</b> {p}")
        w = self.t.werte()
        if (any(z[3] for z in w) and km is None) or (any(z[4] for z in w) and not d):
            t.append("Ohne km-Stand oder Datum kann Monetly nicht ausrechnen, wann es wieder fällig ist. Speichern geht trotzdem.")
        self.hinweis.setText("<br>".join(t))
        self.form.setRowVisible(self.hinweis, bool(t))
        s = self._teilsumme()
        self.summe.setText(f"Teile zusammen: {euro(s)}" if s else "Teile zusammen: –")
        self.b_summe.setVisible(bool(s) and s != self.preis.cent() and not self.geteilt)

    def _teilen(self):
        self.geteilt = True
        z = [[datum(x["datum"], ""), euro(x["betrag"]), x["text"]] for x in self.zahlungen] or (
            [[datum(self.datum.iso(), ""), euro(self.preis.cent()), ""]] if self.preis.cent() else [])
        self.tz.setzen(z)
        self.form.setRowVisible(self.tz, True)
        self.b_teilen.hide()
        self.preis.setReadOnly(True)
        self.preis.setToolTip("Summe der Zahlungen darunter")
        QTimer.singleShot(0, self.adjustSize)

    def _zahlung_neu(self, *_):
        self.preis.setText(euro(sum(cent_lesen(z[1]) or 0 for z in self.tz.werte())))

    def _zahlplan(self, name):
        """[(datum, betrag, text)]"""
        if not self.geteilt:
            b = self.preis.cent()
            return [(self.datum.iso(), b, name)] if b else []
        from .excelimport import _datum
        out = []
        for d, b, t in self.tz.werte():
            if d and not _datum(d):
                raise ValueError(f"„{d}“ ist kein Datum. Bitte so schreiben: 05.01.2027")
            if not cent_lesen(b):
                raise ValueError("Bei einer Zahlung fehlt der Betrag.")
            out.append((_datum(d), cent_lesen(b), t or name))
        return out

    def speichern(self):
        n = self.name.text().strip()
        if not n:
            return "Bitte einen Namen eingeben."
        if self.fz.currentData() is None:
            return "Bitte zuerst ein Fahrzeug anlegen."
        if self.preis.text().strip() and self.preis.cent() is None:
            return "Der Gesamtpreis ist keine Zahl."
        if (self.preis.cent() or 0) < 0:
            return "Der Gesamtpreis darf nicht negativ sein."
        try:
            teile, plan = self._teile(), self._zahlplan(n)
        except ValueError as e:
            return str(e)
        f, art = self.fz.currentData(), self.art.currentData()
        with self.db.con:
            i = self.db._save("reparaturen", dict(fahrzeug_id=f, name=n, art=art, status=self.status.currentData(), datum=self.datum.iso(), km=self.km.ganz(),
                                                  notiz=text(self.notiz)), self.id_)
            self.db.con.execute("DELETE FROM teile WHERE reparatur_id=?", (i,))
            for t in teile:
                self.db._save("teile", dict(t, reparatur_id=i, erledigt=self.erledigt.get(t["name"].lower(), 0)))
            neue_art = not self.r or self.r["art"] != art
            kat = self.db.kategorie(KATEGORIE[art]) if plan else None
            for k, (d, b, t) in enumerate(plan):
                alt = self.zahlungen[k] if k < len(self.zahlungen) else None
                w = dict(art="ausgabe", datum=d, betrag=b, text=t, fahrzeug_id=f, km=self.km.ganz(), reparatur_id=i, konto_id=self.konto.currentData())
                if not alt or neue_art:
                    w["kategorie_id"] = kat
                if alt and self.geteilt and self.konto.currentData() == self.zahlungen[0]["konto_id"]:
                    w["konto_id"] = alt["konto_id"]
                if alt and alt["betrag"] != b:
                    w["anteil"] = None
                self.db._save("buchungen", w, alt["id"] if alt else None)
        weg = [z["id"] for z in self.zahlungen[len(plan):]]
        if weg:
            self.db.buchung_loeschen(weg)
        self.id_ = i
        self.dateien.uebernehmen(i)
        return None


class WertDialog(Dlg):
    """Geschätzter Verkaufspreis mit Datum; auf Wunsch aus den Preisen ähnlicher Fahrzeuge vorgeschlagen."""

    def __init__(self, parent, db, fz):
        f = db.one("SELECT * FROM fahrzeuge WHERE id=?", (fz,))
        super().__init__(parent, f"Geschätzter Verkaufspreis: {f['name']}", "verlauf", "#0891b2", breite=560)
        self.db, self.fz = db, fz
        w = R.fahrzeug_wert(db, fz)
        self.wert, self.datum = GeldFeld(w[0] if w else None), DatumFeld()
        self.form.addRow("Heute etwa wert", self.wert)
        self.form.addRow("Stand", self.datum)
        self.preise = QLineEdit()
        self.preise.setPlaceholderText("z. B. 7.900; 8.500; 8.200")
        self.ab = QSpinBox()
        self.ab.setRange(0, 50)
        self.ab.setSuffix(" % Abschlag")
        self.ab.setToolTip("Inserate sind meist etwas teurer als der Preis, der am Ende bezahlt wird")
        self.b_nehmen = knopf("", self._nehmen)
        self.b_nehmen.setAutoDefault(False)
        self.form.addRow("Ähnliche Inserate", self.preise)
        self.form.addRow("", ReparaturDialog._neben(self.ab, self.b_nehmen))
        self.aussen.addWidget(label("Als Hilfe: Schau z. B. auf willhaben nach gleichem Modell, Baujahr und km und trage ein paar Preise ein, getrennt mit Strichpunkt. Monetly schlägt den "
                                    "mittleren Preis vor.", "hint", True))
        self.verm = QCheckBox("Zum Vermögen zählen")
        self.verm.setChecked(bool(f["im_vermoegen"]))
        self.form.addRow("", self.verm)
        self.preise.textChanged.connect(self._zeigen)
        self.ab.valueChanged.connect(self._zeigen)
        self._zeigen()
        self.fertig()

    def _vorschlag(self):
        p = [c for c in (cent_lesen(x) for x in self.preise.text().split(";")) if c and c > 0]
        return R.aus_vergleich(p, self.ab.value()) if p else None

    def _zeigen(self, *_):
        v = self._vorschlag()
        self.b_nehmen.setEnabled(v is not None)
        self.b_nehmen.setText(f"{euro(v)} übernehmen" if v is not None else "Vorschlag")

    def _nehmen(self):
        self.wert.setText(euro(self._vorschlag()))

    def speichern(self):
        if self.wert.text().strip() and self.wert.cent() is None:
            return "Der Wert ist keine Zahl."
        if self.wert.cent() is None and not R.fahrzeug_wert(self.db, self.fz):
            return "Bitte einen Wert eingeben."
        if (self.wert.cent() or 0) < 0:
            return "Der Wert darf nicht negativ sein."
        with self.db.con:
            if self.wert.cent() is not None:
                self.db.con.execute("INSERT OR REPLACE INTO fahrzeug_werte VALUES(?,?,?)", (self.fz, self.datum.iso(), self.wert.cent()))
            self.db._save("fahrzeuge", dict(im_vermoegen=int(self.verm.isChecked())), self.fz)
        return None


class ZusammenfassenDialog(Dlg):
    def __init__(self, parent, db, buchungen, reparaturen):
        super().__init__(parent, "Zu einer Reparatur zusammenfassen", "werkzeug", "#dc2626")
        self.db, self.b, self.r = db, buchungen, reparaturen
        namen = [x["text"] for x in db.all(f"SELECT text FROM buchungen WHERE id IN ({','.join('?' * len(buchungen))})", buchungen)]
        namen += [x["name"] for x in db.all(f"SELECT name FROM reparaturen WHERE id IN ({','.join('?' * len(reparaturen))})", reparaturen)]
        self.name = QLineEdit()
        self.name.setPlaceholderText("z. B. Fahrwerk vorne")
        self.form.addRow("Name", self.name)
        self.aussen.addWidget(label("Zusammengefasst werden: " + ", ".join(namen[:12]) + (" …" if len(namen) > 12 else ""), umbruch=True))
        self.aussen.addWidget(label("Alle Beträge bleiben als einzelne Zahlungen erhalten, an den Summen ändert sich nichts.", "hint", True))
        self.fertig("Zusammenfassen")

    def speichern(self):
        if not self.name.text().strip():
            return "Bitte einen Namen eingeben."
        try:
            self.id_ = R.zusammenfassen(self.db, self.name.text().strip(), self.b, self.r)
        except ValueError as e:
            return str(e)
        return None


class GruppeDialog(Dlg):
    """Wechselkennzeichen oder andere Kosten, die mehrere Fahrzeuge betreffen."""

    def __init__(self, parent, db, id_=None):
        r = db.one("SELECT * FROM gruppen WHERE id=?", (id_,)) if id_ else None
        super().__init__(parent, "Gemeinsame Kosten bearbeiten" if id_ else "Wechselkennzeichen / gemeinsame Kosten", "tauschen", "#0891b2", 720)
        self.db, self.id_ = db, id_
        self.name = QLineEdit(r["name"] if r else "")
        self.name.setPlaceholderText("z. B. Wechselkennzeichen, ÖAMTC beide Autos")
        self.wechsel = QCheckBox("Das ist ein Wechselkennzeichen")
        self.wechsel.setChecked(bool(r["wechsel"]) if r else True)
        self.modus = QComboBox()
        for k, t in (("km", "nach gefahrenen km"), ("prozent", "nach festen Prozenten"), ("gleich", "zu gleichen Teilen"), ("keine", "gar nicht aufteilen")):
            self.modus.addItem(t, k)
        self.modus.setCurrentIndex(max(0, self.modus.findData(r["modus"] if r else "km")))
        self.sym = SymbolFeld(db, r["symbol"] if r else "tauschen", r["farbe"] if r else "#0891B2")
        self.archiv = QCheckBox("Nicht mehr verwendet")
        self.archiv.setChecked(bool(r and r["archiv"]))
        for t, w in (("Name", self.name), ("", self.wechsel), ("Aufteilen", self.modus), ("Symbol", self.sym)):
            self.form.addRow(t, w)
        self.fahrzeuge = db.all("SELECT * FROM fahrzeuge ORDER BY archiv, name")
        mit = {x["fahrzeug_id"]: x for x in db.all("SELECT * FROM gruppe_fahrzeuge WHERE gruppe_id=?", (id_ or 0,))}
        t = self.t = QTableWidget(len(self.fahrzeuge), 4)
        t.setHorizontalHeaderLabels(["Fahrzeug", "Prozent", "Dabei ab", "Dabei bis"])
        t.verticalHeader().hide()
        t.verticalHeader().setDefaultSectionSize(40)
        t.setShowGrid(False)
        t.setSelectionMode(QTableWidget.NoSelection)
        t.setMinimumHeight(min(300, 50 + 40 * len(self.fahrzeuge)))
        self.felder = []
        for i, f in enumerate(self.fahrzeuge):
            m = mit.get(f["id"])
            it = QTableWidgetItem(icons.icon(f["symbol"] or "auto", f["farbe"] or "#2563eb", 16), f["name"])
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if m else Qt.Unchecked)
            t.setItem(i, 0, it)
            p, a, b = ZahlFeld(m["prozent"] if m else None, "%"), DatumFeld(m["ab"] if m else None, True, False, "immer"), DatumFeld(m["bis"] if m else None, True, False, "offen")
            for s, w in ((1, p), (2, a), (3, b)):
                t.setCellWidget(i, s, w)
            self.felder.append((p, a, b))
        for s, b in ((1, 80), (2, 210), (3, 210)):
            t.setColumnWidth(s, b)
        t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.form.addRow("Fahrzeuge", t)
        self.info = label("", "hint", True)
        self.form.addRow("", self.info)
        self.form.addRow("", self.archiv)
        self.archiv.setVisible(bool(id_))
        self.modus.currentIndexChanged.connect(self._sicht)
        self.fertig()
        self._sicht()

    def _sicht(self, *_):
        m = self.modus.currentData()
        self.t.setColumnHidden(1, m != "prozent")
        self.info.setText({"km": "Der Anteil richtet sich nach den km aus dem Tankbuch im Jahr der Zahlung. Gezählt wird nur der Zeitraum, in dem alle Fahrzeuge erfasst sind; "
                                 "im laufenden Jahr verschiebt er sich noch.",
                           "prozent": "Fehlen Prozente auf 100, bleibt der Rest beim Kennzeichen.", "gleich": "", "keine": "Die Kosten bleiben beim Kennzeichen und zählen bei keinem Fahrzeug."}[m])

    def speichern(self):
        n = self.name.text().strip()
        an = [i for i in range(len(self.fahrzeuge)) if self.t.item(i, 0).checkState() == Qt.Checked]
        if not n:
            return "Bitte einen Namen eingeben."
        if len(an) < 2:
            return "Bitte mindestens zwei Fahrzeuge anhaken."
        if self.modus.currentData() == "prozent" and sum(self.felder[i][0].wert() or 0 for i in an) > 100:
            return "Zusammen sind das mehr als 100 %."
        with self.db.con:
            g = self.db._save("gruppen", dict(name=n, wechsel=int(self.wechsel.isChecked()), modus=self.modus.currentData(), symbol=self.sym.symbol, farbe=self.sym.farbe,
                                              archiv=int(self.archiv.isChecked())), self.id_)
            self.db.con.execute("DELETE FROM gruppe_fahrzeuge WHERE gruppe_id=?", (g,))
            for i in an:
                p, a, b = self.felder[i]
                self.db._save("gruppe_fahrzeuge", dict(gruppe_id=g, fahrzeug_id=self.fahrzeuge[i]["id"], prozent=p.wert(), ab=a.iso(), bis=b.iso()))
        self.id_ = g
        return None


class IntervallDialog(Dlg):
    """Intervall für mehrere Teile auf einmal."""

    def __init__(self, parent, db, ids):
        super().__init__(parent, "Wann wieder fällig?", "wiederholen")
        self.db, self.ids = db, ids
        t = [x["name"] for x in db.all(f"SELECT DISTINCT name FROM teile WHERE id IN ({','.join('?' * len(ids))})", ids)]
        self.km, self.mo = ZahlFeld(None, "z. B. 15.000"), ZahlFeld(None, "z. B. 12")
        self.form.addRow("Wieder nach km/Stunden", self.km)
        self.form.addRow("oder nach Monaten", self.mo)
        self.aussen.addWidget(label(f"Gilt für: {', '.join(t[:10])}{' …' if len(t) > 10 else ''}. Leer lassen heißt: nicht erinnern. Welche Abstände richtig sind, steht im "
                                    "Serviceheft.", "hint", True))
        self.fertig()

    def speichern(self):
        with self.db.con:
            for i in self.ids:
                self.db._save("teile", dict(intervall_km=self.km.ganz() or None, intervall_monate=self.mo.ganz() or None, erledigt=0), i)
        return None


__all__ = ["ReparaturDialog", "ZusammenfassenDialog", "GruppeDialog", "IntervallDialog"]


class KarteDialog(Dlg):
    """Eine Tankkarte: wer zahlt, welches Konto dahintersteht und welche Rabatte es gibt."""

    def __init__(self, parent, db, id_=None):
        r = db.one("SELECT * FROM tankkarten WHERE id=?", (id_,)) if id_ else None
        super().__init__(parent, "Tankkarte bearbeiten" if id_ else "Neue Tankkarte", "zapfsaeule", "#b45309", 600)
        self.db, self.id_ = db, id_
        self.name = QLineEdit(r["name"] if r else "")
        self.name.setPlaceholderText("z. B. Tankkarte, Firmentankkarte")
        self.firma = QComboBox()
        self.firma.addItem("Ich zahle", 0)
        self.firma.addItem("Firma zahlt", 1)
        self.firma.setCurrentIndex(r["firma"] if r else 0)
        self.konto = auswahl(liste_aus(db, "konten", r["konto_id"] if r else None), r["konto_id"] if r else None, "Kein Konto")
        self.konto.setToolTip("Freiwillig: ein eigenes Konto für die Karte. Die Abbuchung der Abrechnung ist dann eine Umbuchung auf dieses Konto.")
        self.sym = SymbolFeld(db, (r["symbol"] if r else None) or "zapfsaeule", (r["farbe"] if r else None) or "#b45309")
        self.archiv = QCheckBox("Nicht mehr verwendet")
        self.archiv.setChecked(bool(r and r["archiv"]))
        rab = db.all("SELECT * FROM karten_rabatte WHERE karte_id=? ORDER BY ab, id", (id_,)) if id_ else []
        self.t = Tabelle([("Cent pro Liter", 130), ("Nur bei Marke", 0), ("Gilt ab", 130)], [[zahl(x["je_liter"] / 10, 1), x["marke"] or "", datum(x["ab"]) if x["ab"] else ""] for x in rab], 130)
        for t, w in (("Name", self.name), ("Wer zahlt?", self.firma), ("Konto", self.konto), ("Symbol", self.sym), ("Rabatte", self.t), ("", self.archiv)):
            self.form.addRow(t, w)
        self.form.setRowVisible(self.archiv, bool(id_))
        self.info = label("", "hint", True)
        self.aussen.addWidget(self.info)
        self.firma.currentIndexChanged.connect(self._sicht)
        self.fertig()
        self._sicht()

    def _sicht(self, *_):
        f = bool(self.firma.currentData())
        self.form.setRowVisible(self.konto, not f and bool(self.konto.count() > 1))
        self.info.setText(("Liter, km und Verbrauch zählen beim Fahrzeug. In deinen Ausgaben zählen diese Tankungen mit 0 €. " if f else
                           "Wird die Abrechnung vom Bankkonto abgebucht, ist das eine Umbuchung auf das Konto der Karte, sonst zählt der Sprit doppelt. ")
                          + "Rabatte bitte inklusive Steuer, Marke und Datum sind freiwillig." + (" Änderungen gelten für neue Tankungen." if self.id_ else ""))
        QTimer.singleShot(0, self.adjustSize)

    def speichern(self):
        from .excelimport import _datum
        n, rab = self.name.text().strip(), []
        if not n:
            return "Bitte einen Namen eingeben."
        for c, marke, ab in self.t.werte():
            x = zahl_lesen(c)
            if x is None or not 0 < x < 100:
                return f"Rabatt „{c}“: Bitte Cent pro Liter eingeben, zum Beispiel 3 oder 3,5."
            if ab.strip() and not _datum(ab):
                return f"„{ab}“ ist kein Datum. Bitte als TT.MM.JJJJ eingeben."
            rab.append((round(x * 10), marke.strip() or None, _datum(ab)))
        f = self.firma.currentData()
        with self.db.con:
            self.id_ = self.db._save("tankkarten", dict(name=n, firma=f, konto_id=None if f else self.konto.currentData(), symbol=self.sym.symbol, farbe=self.sym.farbe,
                                                        archiv=int(self.archiv.isChecked())), self.id_)
            self.db.con.execute("DELETE FROM karten_rabatte WHERE karte_id=?", (self.id_,))
            for j, m, ab in rab:
                self.db._save("karten_rabatte", dict(karte_id=self.id_, je_liter=j, marke=m, ab=ab))
        return None


class KartenDialog(Dlg):
    """Alle Tankkarten. Doppelklick bearbeitet."""

    def __init__(self, parent, db):
        super().__init__(parent, "Tankkarten und Rabatte", "zapfsaeule", "#b45309", 560)
        self.db = db
        self.l = QListWidget()
        self.l.setMinimumHeight(180)
        self.l.itemDoubleClicked.connect(lambda it: self._auf(it.data(Qt.UserRole)))
        self.aussen.addWidget(self.l, 1)
        h = QHBoxLayout()
        h.addWidget(knopf("Neue Tankkarte …", lambda: self._auf(None), "plus"))
        h.addWidget(knopf("Bearbeiten …", lambda: self.l.currentItem() and self._auf(self.l.currentItem().data(Qt.UserRole)), "stift"))
        h.addStretch()
        self.aussen.addLayout(h)
        self.fertig("Fertig")
        self._fuellen()

    def _auf(self, i):
        if KarteDialog(self, self.db, i).exec():
            self._fuellen()

    def _fuellen(self):
        self.l.clear()
        for k in self.db.all("SELECT * FROM tankkarten ORDER BY archiv, name COLLATE NOCASE"):
            rab = [f"{zahl(x['je_liter'] / 10, 1)} Cent/l" + (f" bei {x['marke']}" if x["marke"] else "") for x in self.db.all("SELECT * FROM karten_rabatte WHERE karte_id=? ORDER BY ab, id", (k["id"],))]
            it = QListWidgetItem(icons.icon(k["symbol"] or "zapfsaeule", k["farbe"] or "#b45309", 18),
                                 "   ·   ".join([k["name"], "Firma zahlt" if k["firma"] else "Ich zahle"] + rab + (["nicht mehr verwendet"] if k["archiv"] else [])))
            it.setData(Qt.UserRole, k["id"])
            self.l.addItem(it)
        if not self.l.count():
            it = QListWidgetItem("Noch keine Tankkarte angelegt")
            it.setFlags(Qt.NoItemFlags)
            self.l.addItem(it)

    def speichern(self):
        return None


class TankkartenDialog(Dlg):
    """Abrechnung einer Tankkarte: Fahrzeuge zuordnen, prüfen, übernehmen."""
    AN, KM, VOLL, WO = 0, 2, 6, 7

    def __init__(self, main, daten):
        super().__init__(main, "Tankungen übernehmen", "zapfsaeule", "#b45309", 1200)
        from . import tankimport
        self.main, self.db, self.X, self.d = main, main.db, tankimport, daten
        ts, self.zeilen = daten["tankungen"], []
        for t in ts:
            t.setdefault("voll", True)
        self.aussen.addWidget(label(f"<b>{len(ts)} Tankung{'en' if len(ts) > 1 else ''}</b>, {zahl(sum(t['ml'] for t in ts) / 1000, 2)} l, zusammen <b>{euro(sum(t['betrag'] for t in ts))}</b>. "
                                    + ("Die Summe stimmt mit der Abrechnung überein." if daten["summe_passt"] else "Vergleiche die Summe bitte mit der Abrechnung."), umbruch=True))
        self.merken = main.config.get("tankkarten") or {}
        self.fz = {}
        for g, name in daten["gruppen"].items():
            c = self.fz[g] = QComboBox()
            self._autos(g, tankimport.fahrzeug_raten(self.db, daten, g, (self.merken.get(g) or {}).get("fahrzeug")))
            c.activated.connect(lambda _i, g=g: self._gewaehlt(g))
            self.form.addRow(name or "Fahrzeug", c)
        z = next((k for g in daten["gruppen"] if (k := (self.merken.get(g) or {}).get("zahlung"))), None)
        if not z and len(k := self.db.all("SELECT id FROM tankkarten WHERE archiv=0")) == 1:
            z = f"t{k[0]['id']}"
        self.zahlt = zahlwahl(self.db)
        self.zahlt.setCurrentIndex(max(0, self.zahlt.findData(z)))
        self.zahlt.activated.connect(lambda _i: neue_tankkarte(self, self.db, self.zahlt))
        self.form.addRow("Bezahlt mit", self.zahlt)
        t = self.t = QTableWidget(0, 9)
        t.setHorizontalHeaderLabels(["Datum", "Fahrzeug", "km-Stand", "Liter", "Preis/l", "Betrag", "Voll", "Tankstelle", "Hinweis"])
        t.verticalHeader().hide()
        t.verticalHeader().setDefaultSectionSize(34)
        t.setShowGrid(False)
        t.setMinimumHeight(190)
        for s, b in ((0, 115), (1, 120), (2, 90), (3, 70), (4, 70), (5, 90), (6, 45), (7, 200)):
            t.setColumnWidth(s, b)
        t.horizontalHeader().setStretchLastSection(True)
        self.aussen.addWidget(t, 1)
        if daten["ausgelassen"]:
            self.aussen.addWidget(label("Nicht übernommen: " + "; ".join(html.escape(x) for x in daten["ausgelassen"][:6]) + (" …" if len(daten["ausgelassen"]) > 6 else ""), "warnBox", True))
        self.aussen.addWidget(label("Ob vollgetankt wurde, steht auf keiner Abrechnung. Nimm den Haken bei „Voll“ weg, wenn es nur ein Teil war, sonst stimmt der Verbrauch nicht. "
                                    "Zahlst du die Abrechnung selbst vom Bankkonto, trage diese Zahlung als Umbuchung ein, sonst zählt der Sprit doppelt. Vorher wird eine Sicherung gemacht.", "hint", True))
        self.fertig("Übernehmen")
        self._fuellen()

    def _autos(self, g, wahl):
        c = self.fz[g]
        c.clear()
        c.addItem("Bitte wählen", None)
        for i, n, s, f in liste_aus(self.db, "fahrzeuge"):
            c.addItem(icons.icon(s or "auto", f, 16), n, i)
        c.addItem(icons.icon("plus", "#6b7280", 16), "Neues Fahrzeug …", "neu")
        c.setCurrentIndex(max(0, c.findData(wahl)))

    def _gewaehlt(self, g):
        if self.fz[g].currentData() == "neu":
            from .dialoge import FahrzeugDialog
            vorher = {x: c.currentData() for x, c in self.fz.items()}
            vorher[g] = self.db.wert("SELECT MAX(id) FROM fahrzeuge") if FahrzeugDialog(self, self.db).exec() else None
            for x, w in vorher.items():
                self._autos(x, w)
        self._merken()
        self._fuellen()

    def _merken(self):
        """Eingaben aus der Tabelle behalten, wenn sie neu gefüllt wird."""
        for i, t in enumerate(self.zeilen):
            if t["was"] in ("neu", "ohne"):
                q = self.d["tankungen"][i]
                km = zahl_lesen(self.t.item(i, self.KM).text())
                q.update(km=round(km) if km else None, voll=self.t.item(i, self.VOLL).checkState() == Qt.Checked)
                q["betreiber"], q["ort"] = self._wo(i, t)

    def _wo(self, i, t):
        s = self.t.item(i, self.WO).text().strip()
        return (t["betreiber"], t["ort"]) if s == self._wo_text(t) else self.X.marke_ort(s)

    @staticmethod
    def _wo_text(t):
        return " ".join(x for x in (t["betreiber"], t["ort"]) if x)

    def _fuellen(self):
        t = self.t
        self.zeilen = self.X.vorschlagen(self.db, self.d["tankungen"], {g: c.currentData() for g, c in self.fz.items()})
        namen = {r["id"]: r["name"] for r in self.db.all("SELECT id, name FROM fahrzeuge")}
        t.setRowCount(len(self.zeilen))
        for i, z in enumerate(self.zeilen):
            neu = z["was"] in ("neu", "ohne")
            texte = (datum(z["datum"]), namen.get(z["fahrzeug_id"], "–"), zahl(z["km"]) if z["km"] else "", zahl(z["ml"] / 1000, 2), zahl(z["preis"] / 1000, 3), euro(z["betrag"]), "", self._wo_text(z), z["hinweis"])
            for s, x in enumerate(texte):
                it = QTableWidgetItem(x)
                it.setToolTip(x)
                it.setFlags(Qt.ItemIsEnabled | (Qt.ItemIsEditable | Qt.ItemIsSelectable if neu and s in (self.KM, self.WO) else Qt.NoItemFlags))
                if s in (2, 3, 4, 5):
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                t.setItem(i, s, it)
            a, v = t.item(i, self.AN), t.item(i, self.VOLL)
            if z["was"] != "da":
                a.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
                a.setCheckState(Qt.Checked if z["was"] in ("anders", "neu") else Qt.Unchecked)
            if neu:
                v.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
                v.setCheckState(Qt.Checked if z["voll"] else Qt.Unchecked)

    def speichern(self):
        out = []
        for i, z in enumerate(self.zeilen):
            an = z["was"] != "da" and self.t.item(i, self.AN).checkState() == Qt.Checked
            z = dict(z, an=an)
            if an and z["was"] == "ohne":
                return f"Tankung vom {datum(z['datum'])}: Bitte oben das Fahrzeug wählen oder die Zeile abhaken."
            if z["was"] == "neu":
                km = zahl_lesen(self.t.item(i, self.KM).text())
                z.update(km=round(km) if km and km > 0 else None, voll=self.t.item(i, self.VOLL).checkState() == Qt.Checked)
                z["betreiber"], z["ort"] = self._wo(i, z)
            out.append(z)
        if not any(z["an"] for z in out):
            return "Es ist nichts angehakt."
        wahl = self.zahlt.currentData()
        try:
            if self.main.backup.has_data():
                self.main.backup._safety_backup()
            n = self.X.uebernehmen(self.db, out, *zahlmittel(self.zahlt))
        except Exception as e:  # noqa: BLE001
            return f"Es wurde nichts übernommen: {e}"
        self.main.config.set("tankkarten", dict(self.merken, **{g: dict(fahrzeug=c.currentData(), zahlung=wahl) for g, c in self.fz.items() if c.currentData()}))
        offen = sum(z["was"] in ("neu", "ohne") and not z["an"] for z in out)
        QMessageBox.information(self, "Tankungen übernommen", f"{n['neu']} neu eingetragen, {n['angepasst']} angepasst." + (f"\n{offen} nicht übernommen. Beim nächsten Import der Datei sind sie wieder dabei." if offen else ""))
        return None
