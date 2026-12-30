"""Bereich Spritpreise: Tagesdurchschnitt im Bundesland und die eigenen Tankungen als Punkte."""
from datetime import date

from PySide6.QtWidgets import QComboBox, QHBoxLayout, QPushButton

from . import dialoge as D
from . import rechnen as R
from . import sprit
from . import theme as T
from .core import datum, euro, zahl
from .linien import Linien
from .seiten import kennzahlen
from .widgets import DUNKEL, GRAU, GRUEN, ROT, Liste, Seite, karte, knopf, label

ANFANG = "2026-03-09"
ZEIT = [("1 Monat", 31), ("3 Monate", 92), ("6 Monate", 183), ("1 Jahr", 366), ("Alles", 99999)]


class Spritpreise(Seite):
    def __init__(self, main):
        super().__init__(main, "sprit", "Spritpreise", "Der Durchschnitt pro Tag und wann du getankt hast. Punkt anklicken öffnet die Tankung.")
        c = main.config
        self.aus = set()                        # ausgeblendete Fahrzeuge
        self.b_laden = knopf("Aktualisieren", lambda: main.sprit_laden(True), "wiederholen")
        self.kopf.addWidget(self.b_laden)
        self.k = kennzahlen(self.v, ("Letzter Stand", "Zum Monat davor", "Günstigster Tag", "Gegenüber dem Durchschnitt"))
        h = QHBoxLayout()
        self.sorte, self.gebiet, self.zeit = QComboBox(), QComboBox(), QComboBox()
        for k, t in sprit.SORTEN.items():
            self.sorte.addItem(t, k)
        for g in sprit.GEBIETE:
            self.gebiet.addItem(g, g)
        for t, n in ZEIT:
            self.zeit.addItem(t, n)
        for w, k, st in ((self.sorte, "sprit_sorte", "diesel"), (self.gebiet, "sprit_gebiet", "Oberösterreich"), (self.zeit, "sprit_zeit", 183)):
            w.setCurrentIndex(max(0, w.findData(c.get(k, st))))
            w.currentIndexChanged.connect(lambda _, w=w, k=k: (c.set(k, w.currentData()), self.refresh()))
            h.addWidget(w)
        h.addSpacing(12)
        self.chips = QHBoxLayout()
        h.addLayout(self.chips)
        h.addStretch()
        self.v.addLayout(h)
        f, v = karte()
        self.d = Linien(300)
        self.d.punkt_geklickt.connect(lambda i: main.dialog(D.TankDialog(self, self.db, id_=i)))
        v.addWidget(self.d)
        self.v.addWidget(f, 2)
        self.l = Liste(c, "sprit", [("datum", "Datum", 105), ("text", "Getankt", 220), ("fz", "Fahrzeug", 130), ("preis", "Preis/l", 90), ("median", "Durchschnitt", 110),
                                    ("diff", "Unterschied/l", 120), ("gespart", "Gespart/draufgezahlt", 170)], dehnen="text")
        self.l.sortiere("datum")
        self.l.geoeffnet.connect(lambda i: main.dialog(D.TankDialog(self, self.db, id_=i)))
        self.v.addWidget(self.l, 1)
        q = label(f"Quelle: <a href='{sprit.QUELLE_LINK}' style='color:{T.accent()}'>{sprit.QUELLE}</a>. Mittelwert (Median) der erfassten Tankstellen, verfügbar ab {datum(ANFANG)} bis zum Vortag. "
                  "Tankungen im Ausland werden ohne Vergleich gezeigt.", "hint", True)
        q.setOpenExternalLinks(True)
        self.v.addWidget(q)

    def _chips(self, fahrzeuge):
        while self.chips.count():
            w = self.chips.takeAt(0).widget()
            w.hide()
            w.deleteLater()
        if len(fahrzeuge) < 2:
            return
        for i, n in fahrzeuge:
            b = QPushButton(n.replace("&", "&&"))
            b.setObjectName("filterChip")
            b.setCheckable(True)
            b.setChecked(i not in self.aus)
            b.clicked.connect(lambda an, i=i: (self.aus.discard(i) if an else self.aus.add(i), self.refresh()))
            self.chips.addWidget(b)

    def refresh(self):
        so, ge = self.sorte.currentData(), self.gebiet.currentData()
        heute = date.today()
        von = date.fromordinal(max(heute.toordinal() - self.zeit.currentData(), 1)).isoformat()
        alle = self.db.all("SELECT * FROM spritpreise WHERE sorte=? AND gebiet=? ORDER BY datum", (so, ge))
        tank = R.getankt_verglichen(self.db, ge, so)
        self._chips(sorted({(t["fahrzeug_id"], t["fahrzeug"]) for t in tank}, key=lambda x: x[1]))
        tank = [t for t in tank if t["fahrzeug_id"] not in self.aus]
        for t in tank:                          # im Ausland ist der Vergleich mit dem Bundesland sinnlos
            if (t["land"] or "AT") != "AT":
                t["unterschied"] = t["gespart"] = None
        zeige = [z for z in alle if z["datum"] >= von]
        sicht = [t for t in tank if t["datum"] >= von]
        if self.zeit.currentData() == 99999 and alle:
            sicht = [t for t in tank if t["datum"] >= alle[0]["datum"]] or tank

        def info(t):
            aus = f" ({t['land']})" if (t["land"] or "AT") != "AT" else ""
            x = f"{datum(t['datum'])} · {t['fahrzeug']}\n{' '.join(y for y in (t['betreiber'], t['ort']) if y)}{aus}\n{zahl(t['preis'] / 1000, 3)} €/l · {zahl(t['ml'] / 1000, 2)} l · {euro(t['betrag'])}"
            if t["unterschied"] is not None:
                x += f"\n{zahl(abs(t['unterschied']) / 10, 1)} Cent {'unter' if t['unterschied'] < 0 else 'über'} dem Durchschnitt"
            return x.replace("\n\n", "\n")
        self.d.setzen([dict(key="m", name=f"{self.sorte.currentText()}, Durchschnitt {ge}", farbe=GRAU, punkte=[(z["datum"], z["median"] / 1000) for z in zeige], breit=True)], lambda v: zahl(v, 2),
                      [dict(id=t["id"], datum=t["datum"], wert=t["preis"] / 1000, farbe="#9ca3af" if (t["land"] or "AT") != "AT" else t["farbe"] or "#d97706", text=info(t)) for t in sicht],
                      leer="Noch keine Preise geladen. „Aktualisieren“ holt sie aus dem Internet.")
        if alle:
            z = alle[-1]
            self.k[0].setzen(f"{zahl(z['median'] / 1000, 3)} €", sub=f"am {datum(z['datum'])}, von {zahl(z['minimum'] / 1000, 3)} bis {zahl(z['maximum'] / 1000, 3)}")
            vor = [x for x in alle if x["datum"] <= date.fromordinal(date.fromisoformat(z["datum"]).toordinal() - 30).isoformat()]
            d = (z["median"] - vor[-1]["median"]) / 10 if vor else None
            self.k[1].setzen(f"{'+' if d > 0 else ''}{zahl(d, 1)} Cent" if d is not None else "–", (ROT if d > 0 else GRUEN) if d else DUNKEL)
            g = min(zeige or alle, key=lambda x: x["median"])
            self.k[2].setzen(f"{zahl(g['median'] / 1000, 3)} €", sub=f"am {datum(g['datum'])}")
        else:
            for k in self.k[:3]:
                k.setzen("–")
        mit = [t for t in sicht if t["gespart"] is not None]
        s = sum(t["gespart"] for t in mit)
        self.k[3].setzen(f"{euro(abs(s))} {'gespart' if s >= 0 else 'draufgezahlt'}" if mit else "–", GRUEN if s >= 0 else ROT, f"bei {len(mit)} Tankungen im Zeitraum" if mit else "noch keine passende Tankung")
        self.l.fuellen([(t["id"], dict(
            datum=(datum(t["datum"]), t["datum"]), text=" ".join(y for y in (t["betreiber"], t["ort"]) if y) or "Tankung", fz=t["fahrzeug"], preis=(zahl(t["preis"] / 1000, 3), t["preis"]),
            median=(zahl(t["median"] / 1000, 3) if t["unterschied"] is not None else "–", t["median"] or 0),
            diff=(f"{'+' if t['unterschied'] > 0 else ''}{zahl(t['unterschied'] / 10, 1)} Cent" if t["unterschied"] is not None else "", t["unterschied"] or 0,
                  ROT if (t["unterschied"] or 0) > 0 else GRUEN),
            gespart=(euro(t["gespart"], True) if t["gespart"] is not None else "", t["gespart"] or 0, GRUEN if (t["gespart"] or 0) >= 0 else ROT))) for t in sicht])
