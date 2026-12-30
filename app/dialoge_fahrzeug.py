"""Eingabefenster für Reparaturen/Service, gemeinsame Kosten (Wechselkennzeichen) und Intervalle."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QHeaderView, QLineEdit, QMenu, QTableWidget, QTableWidgetItem, QToolButton, QWidget)

from . import rechnen as R
from .core import REPARATURARTEN, cent_lesen, datum, euro, zahl, zahl_lesen
from .dialoge import notizfeld, text
from .widgets import DateienFeld, DatumFeld, Dlg, GeldFeld, SymbolFeld, ZahlFeld, auswahl, icons, knopf, label, liste_aus

STATUS = {"fertig": "Fertig", "arbeit": "In Arbeit", "geplant": "Geplant"}
KATEGORIE = {"reparatur": "Fahrzeug: Reparatur", "service": "Fahrzeug: Wartung", "sonstiges": "Fahrzeug: Zubehör"}
SPALTEN = [("Teil oder Arbeit", 0), ("Menge", 62), ("Preis", 84), ("Wieder nach km", 112), ("oder Monaten", 104), ("Teilenummer", 116), ("Händler", 110)]


class Tabelle(QTableWidget):
    """Kleine Eingabetabelle: Unten ist immer eine leere Zeile, Entf löscht den Inhalt der markierten Zeilen."""

    def __init__(self, spalten, zeilen, hoehe=170):
        super().__init__(0, len(spalten))
        self.setHorizontalHeaderLabels([t for t, _b in spalten])
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(32)
        self.setMinimumHeight(hoehe)
        self.setEditTriggers(QTableWidget.AllEditTriggers)
        for i, (_t, b) in enumerate(spalten):
            if b:
                self.setColumnWidth(i, b)
            else:
                self.horizontalHeader().setSectionResizeMode(i, QHeaderView.Stretch)
        self._baut = False
        self.setzen(zeilen)
        self.itemChanged.connect(self._nachher)

    def setzen(self, zeilen):
        self._baut = True
        self.setRowCount(0)
        for z in list(zeilen) + [[""] * self.columnCount()]:
            self._dazu(z)
        self._baut = False

    def _dazu(self, z):
        r = self.rowCount()
        self.insertRow(r)
        for s, w in enumerate(z):
            self.setItem(r, s, QTableWidgetItem(str(w or "")))

    def _nachher(self, *_):
        if not self._baut and any(self.zeile(self.rowCount() - 1)):
            self._baut = True
            self._dazu([""] * self.columnCount())
            self._baut = False

    def zeile(self, r):
        return [(self.item(r, s).text().strip() if self.item(r, s) else "") for s in range(self.columnCount())]

    def werte(self):
        return [z for z in (self.zeile(r) for r in range(self.rowCount())) if any(z)]

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Delete and self.state() != QTableWidget.EditingState:
            for r in sorted({i.row() for i in self.selectedIndexes()}, reverse=True):
                if r < self.rowCount() - 1:
                    self.removeRow(r)
            self.itemChanged.emit(self.item(self.rowCount() - 1, 0))
        else:
            super().keyPressEvent(e)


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
