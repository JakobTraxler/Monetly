"""Bereich Fahrzeuge: Kacheln aller Fahrzeuge und die Detailseite mit Reitern."""
import html
import json
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QGridLayout, QHBoxLayout, QListWidget, QListWidgetItem, QMenu, QPushButton, QStackedWidget,
                               QTabWidget,
                               QVBoxLayout, QWidget)

from . import dialoge as D
from . import dialoge_fahrzeug as DF
from . import dialoge_geld as DG
from . import icons
from . import rechnen as R
from . import theme as T
from .ansicht import AnsichtDialog
from .core import REPARATURARTEN, datum, euro, zahl
from .linien import Linien
from .widgets import (BLAU, DATEIFILTER, GRAU, GRUEN, ROT, Diagramm, Fortschritt, Kennzahl, Liste, Seite, fragen, karte, knopf, label, leeren,
                      neu_knopf, rollflaeche, vorschau)

REP = "Reparaturen/Service/Sonstiges"
FILTER = [("alle", "Alle"), ("reparatur", "Reparaturen"), ("service", "Service"), ("sonstiges", "Sonstiges"), ("offen", "Geplant / in Arbeit"), ("ohne", "Ohne Datum")]
DATEIEN = [("alle", "Alle"), ("rep", "Reparaturen & Service"), ("tanken", "Tankbelege"), ("papiere", "Fahrzeugpapiere"), ("andere", "Andere")]
TANKFILTER = [("alle", "Alle"), ("ohne_km", "km fehlt"), ("firma", "Firma zahlt")]
STUFE = {"faellig": (ROT, "überfällig"), "bald": ("#d97706", "bald fällig"), "ok": (GRUEN, "in Ordnung"), "": (GRAU, "")}


class Fahrzeuge(Seite):
    def __init__(self, main):
        super().__init__(main, "fahrzeuge", "Fahrzeuge", "Doppelklick oder „Öffnen“ zeigt Tankbuch, Reparaturen, Service und Unterlagen.")
        self.fz = None
        self.b_zurueck = knopf("Alle Fahrzeuge", self.zurueck, "zurueck")
        self.kopf.insertWidget(0, self.b_zurueck)
        self.b_neu = neu_knopf([("Tanken", "zapfsaeule", lambda: main.neue_tankung(self.fz)),
                                ("Reparatur", "werkzeug", lambda: self._rep("reparatur")),
                                ("Service", "tropfen", lambda: self._rep("service")),
                                ("Andere Ausgabe (Zubehör, Gebühren …)", "ausgaben", lambda: main.neue_buchung("ausgabe", self._vorgabe())),
                                ("Fixkosten (Versicherung, ÖAMTC …)", "wiederholen", lambda: main.dialog(DG.FixDialog(self, self.db, fahrzeug=self.fz))),
                                ("Wechselkennzeichen / gemeinsame Kosten", "tauschen", lambda: main.dialog(DF.GruppeDialog(self, self.db))),
                                ("Tankkarten und Rabatte", "zapfsaeule", lambda: main.dialog(DF.KartenDialog(self, self.db))),
                                ("Geschätzter Verkaufspreis", "verlauf", self._wert),
                                ("Fahrzeug", "auto", lambda: main.dialog(D.FahrzeugDialog(self, self.db)))])
        self.kopf.addWidget(self.b_neu)
        self.b_bearb = knopf("Bearbeiten", lambda: main.dialog(D.FahrzeugDialog(self, self.db, self.fz)), "stift")
        self.kopf.addWidget(self.b_bearb)
        self.stapel = QStackedWidget()
        self.v.addWidget(self.stapel, 1)
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        self.archiv = QCheckBox("Verkaufte Fahrzeuge anzeigen")
        self.archiv.toggled.connect(lambda _: self.refresh())
        v.addWidget(self.archiv)
        inhalt = QWidget()
        self.g = QGridLayout(inhalt)
        self.g.setContentsMargins(0, 0, 8, 0)
        self.g.setSpacing(12)
        v.addWidget(rollflaeche(inhalt), 1)
        self.stapel.addWidget(w)
        self._detail()

    def _vorgabe(self):
        fz = self.fz or self.db.wert("SELECT fahrzeug_id FROM tankungen ORDER BY id DESC LIMIT 1") or self.db.wert("SELECT id FROM fahrzeuge WHERE archiv=0")
        return dict(art="ausgabe", fahrzeug_id=fz)

    def _wert(self):
        f = self._vorgabe()["fahrzeug_id"]
        self.main.dialog(DF.WertDialog(self, self.db, f)) if f else self.main.dialog(D.FahrzeugDialog(self, self.db))

    def _wert_zeigen(self, r, w):
        """Karte „Wert und Wertverlust“. Fehlt etwas, steht dabei, was noch gebraucht wird."""
        x, e = R.wertverlust(self.db, r["id"]), r["einheit"]
        self.f_wert.setVisible(x["kauf"] is not None or x["wert"] is not None)
        z = []
        if x["kauf"] is not None:
            z.append(f"Gekauft um <b>{euro(x['kauf'])}</b>" + (f" am {datum(r['kauf_datum'])}" if r["kauf_datum"] else "") + (f" mit {zahl(r['kauf_km'])} {e}" if r["kauf_km"] is not None else ""))
        if x["wert"] is not None:
            z.append((f"Verkauft um <b>{euro(x['wert'])}</b>" if x["verkauft"] else f"Geschätzt <b>{euro(x['wert'])}</b> wert") + (f", Stand {datum(x['stand'])}" if x["stand"] and not x["verkauft"] else
                                                                                                                       f" am {datum(x['stand'])}" if x["stand"] else ""))
        if x["verlust"] is not None:
            v = x["verlust"]
            t = f"{'Wertverlust' if v >= 0 else 'Gewinn'} <b style='color:{T.c(ROT if v > 0 else GRUEN)}'>{euro(abs(v))}</b>"
            if x["jahr"] is not None and v > 0:
                t += f", das sind {euro(x['jahr'])} im Jahr"
            if x["je_km"] is not None and v > 0:
                t += f" und {zahl(x['je_km'], 2)} € pro {e}"
            z.append(t)
            if x["je_km"] is not None and w["betrieb_km"]:
                z.append(f"Mit Sprit, Wartung und Reparaturen zusammen <b>{zahl(w['betrieb_km'] + x['je_km'], 2)} €</b> pro {e}")
        elif x["wert"] is None:
            z.append("Trage ein, was es heute etwa wert ist, dann siehst du den Wertverlust.")
        else:
            z.append("Trage unter „Bearbeiten“ den Kaufpreis ein, dann siehst du den Wertverlust.")
        self.l_wert.setText("<br>".join(z))

    def _rep(self, art):
        f = self._vorgabe()["fahrzeug_id"]
        self.main.dialog(DF.ReparaturDialog(self, self.db, f, art=art)) if f else self.main.dialog(D.FahrzeugDialog(self, self.db))

    # ------------------------------------------------------------ Detailseite aufbauen
    def _detail(self):
        c = self.main.config
        self.reiter = QTabWidget()
        self.stapel.addWidget(self.reiter)
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 12, 8, 0)
        v.setSpacing(10)
        g = QGridLayout()
        g.setSpacing(10)
        self.k = {}
        for i, (k, t) in enumerate((("km", "Aktueller Stand"), ("verbrauch", "Ø Verbrauch"), ("betrieb", "Kosten pro km"), ("gesamt", "Gesamt ausgegeben"),
                                    ("sprit", "Sprit gesamt"), ("letzter", "Letzter Verbrauch"), ("s100", "Sprit pro 100 km"), ("reichweite", "Reichweite pro Tank"))):
            self.k[k] = Kennzahl(t)
            g.addWidget(self.k[k], i // 4, i % 4)
        v.addLayout(g)
        h = QHBoxLayout()
        f, vv = karte("Verbrauch und Preis pro Liter")
        self.d_verbrauch, self.d_preis = Diagramm(190), Linien(165)
        self.d_preis.punkt_geklickt.connect(lambda i: self.main.dialog(D.TankDialog(self, self.db, id_=i)))
        vv.addWidget(self.d_verbrauch)
        vv.addWidget(self.d_preis)
        h.addWidget(f, 3)
        f, self.v_kat = karte()
        h.addWidget(f, 2)
        v.addLayout(h)
        self.erkl = label("", "hint", True)
        v.addWidget(self.erkl)
        h = QHBoxLayout()
        self.f_wert, vv = karte("Wert und Wertverlust", "verlauf")
        self.l_wert = label("", umbruch=True)
        vv.addWidget(self.l_wert)
        hh = QHBoxLayout()
        hh.addWidget(knopf("Wert aktualisieren …", self._wert))
        hh.addStretch()
        vv.addLayout(hh)
        h.addWidget(self.f_wert, 1, Qt.AlignTop)
        self.f_felder, vv = karte("Fahrzeugdaten", "auto")
        self.felder = label("", umbruch=True)
        self.felder.setTextInteractionFlags(Qt.TextSelectableByMouse)
        vv.addWidget(self.felder)
        h.addWidget(self.f_felder, 1, Qt.AlignTop)
        v.addLayout(h)
        v.addStretch()
        self.reiter.addTab(rollflaeche(w), "Übersicht")
        self.l_tank = Liste(c, "tanken", [("datum", "Datum", 105), ("wo", "Tankstelle", 200), ("km", "km-Stand", 95), ("gef", "Gefahren", 90), ("liter", "Liter", 80),
                                          ("preis", "Preis/l", 85), ("betrag", "Betrag", 95), ("verbrauch", "l/100 km", 90), ("k100", "€/100 km", 90), ("zahlt", "Bezahlt mit", 130),
                                          ("rabatt", "Rabatt", 80), ("land", "Land", 60), ("notiz", "Notiz", 160)], self._tankmenue, versteckt=("rabatt", "notiz"))
        self.l_tank.geoeffnet.connect(lambda i: self.main.dialog(D.TankDialog(self, self.db, id_=i)))
        self.l_tank.sortiere("datum")
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 12, 0, 0)
        self.f_tchips, self.tchips, self.tfilter = QWidget(), {}, "alle"
        h = QHBoxLayout(self.f_tchips)
        h.setContentsMargins(0, 0, 0, 0)
        for k, t in TANKFILTER:
            b = QPushButton(t)
            b.setObjectName("filterChip")
            b.setCheckable(True)
            b.clicked.connect(lambda _=0, k=k: self.tanken_filtern(k))
            self.tchips[k] = b
            h.addWidget(b)
        h.addStretch()
        v.addWidget(self.f_tchips)
        v.addWidget(self.l_tank, 1)
        self.s_tank = label("", "sumLabel")
        self.s_tank.setAlignment(Qt.AlignRight)
        v.addWidget(self.s_tank)
        self.reiter.addTab(w, "Tanken")
        # Reparaturen/Service/Sonstiges. ids: Reparaturen positiv, andere Buchungen negativ
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 12, 0, 0)
        f, self.v_faellig = karte("Als Nächstes fällig", "wiederholen")
        v.addWidget(f)
        h = QHBoxLayout()
        self.chips, self.filter = {}, "alle"
        for k, t in FILTER:
            b = QPushButton(t)
            b.setObjectName("filterChip")
            b.setCheckable(True)
            b.clicked.connect(lambda _=0, k=k: self._filtern(k))
            self.chips[k] = b
            h.addWidget(b)
        h.addStretch()
        h.addWidget(knopf("Service-Mappe …", self._mappe, "export", tip="Alle Arbeiten mit Fotos als PDF, z. B. für den Verkauf"))
        self.b_zus = knopf("Zusammenfassen …", lambda: self._zusammen(self.l_rep.auswahl()), "kopieren", tip="Mehrere markierte Einträge zu einer Reparatur machen")
        h.addWidget(self.b_zus)
        v.addLayout(h)
        self.l_rep = Liste(c, "reparaturen", [("datum", "Datum", 105), ("name", "Bezeichnung", 215), ("art", "Art", 110), ("teile", "Teile und Arbeiten", 260), ("km", "km-Stand", 80),
                                              ("betrag", "Gesamtpreis", 110), ("faellig", "Wieder fällig", 180), ("status", "Status", 100), ("belege", "Fotos", 60), ("notiz", "Notiz", 180)],
                           self._repmenue, dehnen="teile", versteckt=("status", "notiz"))
        self.l_rep.sortiere("datum")
        self.l_rep.geoeffnet.connect(self._rep_auf)
        self.l_rep.itemSelectionChanged.connect(lambda: self.b_zus.setEnabled(len(self.l_rep.auswahl()) > 1))
        v.addWidget(self.l_rep, 1)
        self.s_rep = label("", "sumLabel")
        self.s_rep.setAlignment(Qt.AlignRight)
        v.addWidget(self.s_rep)
        self.reiter.addTab(w, REP)
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 12, 0, 0)
        h = QHBoxLayout()
        h.addWidget(knopf("Datei hinzufügen …", self._datei_neu, "plus"))
        h.addWidget(knopf("Service-Mappe als PDF …", self._mappe, "export"))
        h.addWidget(label("Zulassung, Kaufvertrag, Polizze und alles, was du bei Reparaturen und Tankungen anhängst", "hint"))
        h.addStretch()
        v.addLayout(h)
        h = QHBoxLayout()
        self.dchips, self.dfilter = {}, "alle"
        for k, t in DATEIEN:
            b = QPushButton(t.replace("&", "&&"))
            b.setObjectName("filterChip")
            b.setCheckable(True)
            b.clicked.connect(lambda _=0, k=k: self._dfiltern(k))
            self.dchips[k] = b
            h.addWidget(b)
        h.addStretch()
        v.addLayout(h)
        self.l_dat = QListWidget()
        self.l_dat.setViewMode(QListWidget.IconMode)
        self.l_dat.setIconSize(QSize(130, 100))
        self.l_dat.setGridSize(QSize(170, 150))
        self.l_dat.setResizeMode(QListWidget.Adjust)
        self.l_dat.setMovement(QListWidget.Static)
        self.l_dat.setWordWrap(True)
        self.l_dat.itemDoubleClicked.connect(self._ansehen)
        self.l_dat.setContextMenuPolicy(Qt.CustomContextMenu)
        self.l_dat.customContextMenuRequested.connect(self._dateimenue)
        v.addWidget(self.l_dat, 1)
        self.reiter.addTab(w, "Unterlagen")

    # ------------------------------------------------------------ Navigation
    def oeffnen(self, fz):
        self.fz = fz
        self.reiter.setCurrentIndex(0)
        self.refresh()

    def zurueck(self):
        self.fz = None
        self.refresh()

    def refresh(self):
        r = self.db.one("SELECT * FROM fahrzeuge WHERE id=?", (self.fz,)) if self.fz else None
        if not r:
            self.fz = None
        self.b_zurueck.setVisible(bool(r))
        self.b_bearb.setVisible(bool(r))
        self.sub.setVisible(not r)
        self.stapel.setCurrentIndex(1 if r else 0)
        self.titel.setText(r["name"] + (f"  ·  {r['kennzeichen']}" if r["kennzeichen"] else "") if r else "Fahrzeuge")
        self._fuellen(r) if r else self._kacheln()

    def _kacheln(self):
        leeren(self.g)
        self.archiv.setVisible(bool(self.db.wert("SELECT COUNT(*) FROM fahrzeuge WHERE archiv=1")))
        rows = self.db.all("SELECT * FROM fahrzeuge WHERE archiv=0 OR ? ORDER BY archiv, name", (int(self.archiv.isChecked()),))
        faellig = {}
        for s in R.service_stand(self.db):
            if s["stufe"] in ("faellig", "bald"):
                faellig.setdefault(s["fahrzeug_id"], []).append(s)
        for i, x in enumerate(rows):
            w = R.fahrzeug_werte(self.db, x["id"])
            f, v = karte()
            h = QHBoxLayout()
            s = label()
            s.setPixmap(icons.icon(x["symbol"] or "auto", x["farbe"] or BLAU, 38).pixmap(38, 38))
            h.addWidget(s)
            t = QVBoxLayout()
            t.setSpacing(0)
            t.addWidget(label(x["name"], "heroTitle"))
            t.addWidget(label(" · ".join(y for y in (x["art"], x["kennzeichen"], "verkauft" if x["archiv"] else "") if y), "hint"))
            h.addLayout(t, 1)
            h.addWidget(knopf("Tanken", lambda a=x["id"]: self.main.neue_tankung(a), "zapfsaeule"))
            h.addWidget(knopf("Öffnen", lambda a=x["id"]: self.oeffnen(a), art="primary"))
            v.addLayout(h)
            e = x["einheit"]
            for a, b in (("Stand", f"{zahl(w['km'])} {e}" if w["km"] else "–"), ("Ø Verbrauch", self._verbrauch(w["verbrauch"], e)),
                         (f"Laufende Kosten pro {e}", f"{zahl(w['betrieb_km'], 2)} €" if w["betrieb_km"] else "–"), ("Gesamt ausgegeben", euro(w["gesamt"]))):
                z = QHBoxLayout()
                z.addWidget(label(a, "hint"))
                z.addStretch()
                z.addWidget(label(f"<b>{b}</b>"))
                v.addLayout(z)
            for s in faellig.get(x["id"], [])[:3]:
                v.addWidget(label(f"● {s['arbeit']} {STUFE[s['stufe']][1]}", farbe=STUFE[s["stufe"]][0]))
            f.mouseDoubleClickEvent = lambda _e, a=x["id"]: self.oeffnen(a)
            self.g.addWidget(f, i // 2, i % 2, Qt.AlignTop)
        gr = self.db.all("SELECT * FROM gruppen WHERE archiv=0 ORDER BY name")
        for i, x in enumerate(gr, len(rows) + len(rows) % 2):
            f, v = karte(x["name"], x["symbol"] or "tauschen")
            t = R.anteile(self.db, x["id"])
            mit = self.db.all("SELECT f.id, f.name FROM gruppe_fahrzeuge g JOIN fahrzeuge f ON f.id=g.fahrzeug_id WHERE g.gruppe_id=? ORDER BY f.name", (x["id"],))
            v.addWidget(label(" · ".join(f"{m['name']} <b>{zahl(100 * t[m['id']], 0)} %</b>" if m["id"] in t else m["name"] for m in mit), umbruch=True))
            ges = self.db.wert("SELECT SUM(CASE art WHEN 'einnahme' THEN -betrag ELSE betrag END) FROM buchungen WHERE gruppe_id=?", (x["id"],)) or 0
            v.addWidget(label(f"Bisher {euro(ges)}. " + ("Aufgeteilt nach gefahrenen km, heuer noch vorläufig." if x["modus"] == "km" and t else
                                                         "Noch nicht aufteilbar: Dafür braucht jedes Fahrzeug mindestens zwei Tankungen mit km-Stand." if x["modus"] == "km" else ""), "hint", True))
            h = QHBoxLayout()
            h.addWidget(knopf("Ausgabe", lambda a=x["id"]: self.main.neue_buchung("ausgabe", dict(art="ausgabe", gruppe_id=a)), "ausgaben"))
            h.addWidget(knopf("Fixkosten", lambda a=x["id"]: self.main.dialog(DG.FixDialog(self, self.db, vorgabe=dict(gruppe_id=a))), "wiederholen"))
            h.addWidget(knopf("Bearbeiten", lambda a=x["id"]: self.main.dialog(DF.GruppeDialog(self, self.db, a)), "stift"))
            h.addStretch()
            v.addLayout(h)
            self.g.addWidget(f, i // 2, i % 2, Qt.AlignTop)
        if not rows:
            f, v = karte("Los geht's")
            v.addWidget(label("Lege dein erstes Fahrzeug an oder übernimm deine Auto-Kosten-Excel.", umbruch=True))
            h = QHBoxLayout()
            h.addWidget(knopf("Fahrzeug anlegen", lambda: self.main.dialog(D.FahrzeugDialog(self, self.db)), "auto", "primary"))
            h.addWidget(knopf("Excel importieren …", self.main.importieren, "import"))
            h.addStretch()
            v.addLayout(h)
            self.g.addWidget(f, 0, 0, 1, 2)
        for z in range(self.g.rowCount()):
            self.g.setRowStretch(z, 0)
        self.g.setRowStretch((len(rows) + len(gr)) // 2 + 2, 1)
        self.g.setColumnStretch(0, 1)
        self.g.setColumnStretch(1, 1)

    @staticmethod
    def _verbrauch(x, e):
        if not x:
            return "–"
        return f"{zahl(x, 2)} l/100 km" if e == "km" else f"{zahl(x / 100, 2)} l/h"

    def _fuellen(self, r):
        w, e, fz = R.fahrzeug_werte(self.db, r["id"]), r["einheit"], r["id"]
        k, je = self.k, "100 km" if e == "km" else "h"
        teiler = 1 if e == "km" else 100
        k["km"].setzen(f"{zahl(w['km'])} {e}" if w["km"] else "–", sub=f"{zahl(w['gefahren'])} {e} seit {datum(w['start_datum'])}" if w["gefahren"] else " ")
        k["verbrauch"].setzen(self._verbrauch(w["verbrauch"], e), sub=f"Bester Wert {zahl(w['bester'] / teiler, 2)}" if w["bester"] else " ")
        k["betrieb"].setzen(f"{zahl(w['betrieb_km'], 2)} €" if w["betrieb_km"] else "–", sub="Sprit, Wartung, Reparaturen …", titel=f"Kosten pro {e}")
        k["gesamt"].setzen(euro(w["gesamt"]), ROT, ", ".join(["inklusive Kauf" if any(x["name"] == "Fahrzeug: Kauf" for x in w["kategorien"]) else "ohne Kaufpreis"]
                                                              + ([f"{euro(w['gemeinsam'])} Anteil an gemeinsamen"] if w["gemeinsam"] else [])))
        k["sprit"].setzen(euro(w["sprit"]), titel="Sprit, von dir bezahlt" if w["sprit_firma"] else "Sprit gesamt",
                          sub=f"Von der Firma bezahlt: {euro(w['sprit_firma'])}" if w["sprit_firma"] else f"{w['tankungen']} × getankt, Ø {zahl(w['preis'], 3)} €/l" if w["preis"] else " ")
        k["letzter"].setzen(self._verbrauch(w["letzter"], e), sub=" ")
        k["s100"].setzen(f"{zahl(w['sprit100'] / 100 / teiler, 2)} €" if w["sprit100"] else "–", sub=" ", titel=f"Sprit pro {je}")
        k["reichweite"].setzen(f"{zahl(w['reichweite'])} {e}" if w["reichweite"] else "–", sub=f"bei {r['tank']} Liter Tank" if r["tank"] else "Tankvolumen eintragen")
        t = R.tankliste(self.db, fz)
        mit = [x for x in t if x["verbrauch"]]
        self.d_verbrauch.setzen([datum(x["datum"])[:6] for x in mit], [("l/100 km" if e == "km" else "l/h", BLAU, [x["verbrauch"] / teiler for x in mit], "linie")],
                                lambda v: zahl(v, 1))
        gebiet = self.main.config.get("sprit_gebiet", "Oberösterreich")
        ab = min((x["datum"] for x in t if x["datum"]), default="9")
        markt = [(z["datum"], z["median"] / 1000) for z in self.db.all("SELECT * FROM spritpreise WHERE gebiet=? AND sorte=? AND datum>=? ORDER BY datum", (gebiet, r["sorte"], ab))]
        eigene = [(x["datum"], x["preis"] / 1000) for x in t if x["datum"]]
        li = ([dict(key="m", name=f"Durchschnitt {gebiet}", farbe="#9ca3af", punkte=markt)] if markt else []) + [
            dict(key="e", name="Mein Preis pro Liter", farbe="#d97706", punkte=eigene, breit=True)]
        self.d_preis.setzen(li, lambda v: zahl(v, 2), [dict(id=x["id"], datum=x["datum"], wert=x["preis"] / 1000, farbe="#d97706", text=f"{datum(x['datum'])}\n{zahl(x['preis'] / 1000, 3)} €/l · "
                                                            f"{zahl(x['ml'] / 1000, 2)} l · {euro(x['betrag'])}") for x in t if x["datum"]])
        leeren(self.v_kat)
        self.v_kat.addWidget(label("AUSGABEN NACH KATEGORIE", "cardTitle"))
        gr = max((x["summe"] for x in w["kategorien"]), default=1)
        for x in w["kategorien"]:
            self.v_kat.addWidget(Fortschritt(x["name"].replace("Fahrzeug: ", ""), euro(x["summe"]), x["summe"] / max(gr, 1), x["farbe"], x["symbol"] or "tag"))
        self.v_kat.addStretch()
        ex = []
        if w["davor"]:
            ex.append(f"{euro(w['davor'])} vor der ersten Tankung")
        if w["unklar"]:
            ex.append(f"{euro(w['unklar'])} ohne Datum und {e}-Stand")
        self.erkl.setText(f"In „Kosten pro {e}“ nicht enthalten: {' und '.join(ex)}, dazu Anschaffungen wie der Kauf." if ex else "")
        self._wert_zeigen(r, w)
        fe = [f"<b>{a}:</b> {html.escape(str(b))}" for a, b in (("FIN", r["fin"]), ("Kennzeichen", r["kennzeichen"]), ("Farbe", r["lack"]), ("Baujahr", r["baujahr"]), ("Motor", r["motor"])) if b]
        fe += [f"<b>{a}:</b> {b}" for a, b in json.loads(r["felder"] or "[]")] + ([r["notiz"].replace("\n", "<br>")] if r["notiz"] else [])
        self.felder.setText("<br>".join(fe))
        self.f_felder.setVisible(bool(fe))
        # Tanken
        da = dict(alle=True, ohne_km=bool(w["ohne_km"]), firma=any(x["firma"] for x in t))
        self.tfilter = self.tfilter if da[self.tfilter] else "alle"
        self.f_tchips.setVisible(da["ohne_km"] or da["firma"])
        for n, b in self.tchips.items():
            b.setVisible(da[n])
            b.setChecked(n == self.tfilter)
        start = next((x["id"] for x in t if x["km"] is not None), None)
        zeige = [x for x in t if self.tfilter == "alle" or (x["km"] is None if self.tfilter == "ohne_km" else x["firma"])]
        self.l_tank.fuellen([(x["id"], dict(
            datum=(datum(x["datum"]), x["datum"] or ""), wo=" ".join(y for y in (x["betreiber"], x["ort"]) if y), km=(zahl(x["km"]), x["km"]) if x["km"] is not None else ("km fehlt", 0, "#d97706"),
            gef=(zahl(x["gefahren"]) if x["gefahren"] is not None else "Start" if x["id"] == start else "–", x["gefahren"] or 0), liter=(zahl(x["ml"] / 1000, 2) + ("" if x["voll"] else " ◐"), x["ml"]),
            preis=(zahl(x["preis"] / 1000, 3), x["preis"]), betrag=(euro(x["betrag"]), x["betrag"]),
            verbrauch=(zahl(x["verbrauch"] / teiler, 2) if x["verbrauch"] else "", x["verbrauch"] or 0),
            k100=(zahl(x["kosten100"] / 100 / teiler, 2) if x["kosten100"] else "", x["kosten100"] or 0), land=x["land"], notiz=x["notiz"],
            zahlt=(x["karte"] or x["konto"] or "") + (" (Firma)" if x["firma"] else ""), rabatt=(euro(x["rabatt"]) if x["rabatt"] else "", x["rabatt"] or 0))) for x in zeige])
        self.s_tank.setText(f"{len(t)} Tankungen · {zahl(w['liter'], 2)} l · {euro(w['sprit'])}" + (f" · von der Firma bezahlt {euro(w['sprit_firma'])}" if w["sprit_firma"] else "")
                            + (f" · durch Rabatte gespart {euro(w['rabatt'])}" if w["rabatt"] else "") + ("  ·  ◐ = nicht voll" if any(not x["voll"] for x in t) else ""))
        self._rep_liste()
        self._dateien()

    # ------------------------------------------------------------ Unterlagen
    def _dfiltern(self, k):
        self.dfilter = k
        self._dateien()

    def _dateien(self):
        fz, zaehl = self.fz, dict.fromkeys(self.dchips, 0)
        self.l_dat.clear()
        for x in self.db.all("""SELECT d.*, COALESCE(r.name, b.text) zu, CASE WHEN d.reparatur_id IS NOT NULL OR b.reparatur_id IS NOT NULL THEN 'rep'
                WHEN d.buchung_id IS NULL THEN 'papiere' WHEN d.buchung_id IN (SELECT buchung_id FROM tankungen) THEN 'tanken' ELSE 'andere' END sorte FROM dateien d LEFT JOIN buchungen b ON b.id=d.buchung_id LEFT JOIN reparaturen r ON r.id=d.reparatur_id
                WHERE d.fahrzeug_id=? OR b.fahrzeug_id=? OR r.fahrzeug_id=? ORDER BY d.id DESC""", (fz, fz, fz)):
            zaehl["alle"] += 1
            zaehl[x["sorte"]] += 1
            if self.dfilter not in ("alle", x["sorte"]):
                continue
            p = self.db.datei_pfad(x)
            it = QListWidgetItem(vorschau(p, 100), Path(x["name"]).stem[:24] + (f"\n{x['zu'][:24]}" if x["zu"] else ""))
            it.setToolTip(x["name"] + (f"\n{x['zu']}" if x["zu"] else ""))
            it.setData(Qt.UserRole, (x["id"], str(p)))
            self.l_dat.addItem(it)
        for k, t in DATEIEN:
            b = self.dchips[k]
            b.setChecked(k == self.dfilter)
            b.setText((f"{t}  {zaehl[k]}" if zaehl[k] else t).replace("&", "&&"))
            b.setVisible(k in ("alle", self.dfilter) or bool(zaehl[k]))

    def _ansehen(self, it):
        alle = [self.l_dat.item(i) for i in range(self.l_dat.count())]
        AnsichtDialog(self, [(x.toolTip().replace("\n", "  ·  "), x.data(Qt.UserRole)[1]) for x in alle], alle.index(it)).exec()

    # ------------------------------------------------------------ Aktionen
    def tanken_filtern(self, k):
        self.tfilter = k
        self.refresh()

    def _tankmenue(self, m, ids):
        b = [self.db.wert("SELECT buchung_id FROM tankungen WHERE id=?", (i,)) for i in ids]
        if len(ids) == 1:
            m.addAction("Bearbeiten …", lambda: self.l_tank.geoeffnet.emit(ids[0]))
        m.addAction("Löschen …", lambda: self.main.buchungen_loeschen(b))

    # ------------------------------------------------------------ Reparaturen/Service/Sonstiges
    def _filtern(self, k):
        self.filter = k
        self._rep_liste()

    def _rep_liste(self):
        fz = self.fz
        stand = R.service_stand(self.db, fz)
        leeren(self.v_faellig)
        self.v_faellig.addWidget(label("ALS NÄCHSTES FÄLLIG", "cardTitle"))
        rang = {"faellig": 0, "bald": 1, "ok": 2}
        naechste = sorted((x for x in stand if x["stufe"]), key=lambda x: (rang[x["stufe"]], x["noch_tage"] if x["noch_tage"] is not None else (x["noch_km"] or 0) / 40))
        for x in naechste[:4]:
            b = QPushButton(f"{x['arbeit']}: {R.noch_text(x)}".replace("&", "&&"))
            b.setObjectName("todoItem")
            b.setStyleSheet(f"border-left: 3px solid {T.c(STUFE[x['stufe']][0])}")
            b.setToolTip(" / ".join(y for y in (f"bei {zahl(x['bei_km'])} {x['einheit']}" if x["bei_km"] else "", f"am {datum(x['bei_datum'])}" if x["bei_datum"] else "") if y)
                         + f"\nzuletzt: {x['reparatur']} ({datum(x['datum'])})")
            b.clicked.connect(lambda _=0, i=x["id"]: self._faellig_menue(i))
            self.v_faellig.addWidget(b)
        if not naechste:
            self.v_faellig.addWidget(label("Nichts vorgemerkt. Trage bei einem Teil „Wieder nach km“ oder „oder Monaten“ ein, dann erscheint es hier.", "hint", True))
        je = {}
        for x in stand:
            if x["stufe"]:
                je.setdefault(x["reparatur_id"], []).append(x)
        out, zaehl = [], dict.fromkeys(self.chips, 0)
        for r in self.db.all("""SELECT r.*, (SELECT SUM(betrag) FROM buchungen WHERE reparatur_id=r.id) summe, (SELECT COUNT(*) FROM buchungen WHERE reparatur_id=r.id) n,
                (SELECT GROUP_CONCAT(name, ', ') FROM teile WHERE reparatur_id=r.id) teile, (SELECT COUNT(*) FROM dateien WHERE reparatur_id=r.id) belege
                FROM reparaturen r WHERE fahrzeug_id=?""", (fz,)):
            t, sym, farb = REPARATURARTEN[r["art"]]
            fa = min(je.get(r["id"], []), key=lambda x: rang[x["stufe"]], default=None)
            offen = r["status"] != "fertig"
            out.append((r["id"], r["art"], offen, r["datum"], r["summe"] or 0, dict(
                name=r["name"] + (f"  ({DF.STATUS[r['status']]})" if offen else ""), art=(t, t.lower(), farb, sym), teile=r["teile"] if r["teile"] != r["name"] else "",
                betrag=(euro(r["summe"]) + (f" ({r['n']} Zahlungen)" if r["n"] > 1 else "") if r["summe"] else "–", r["summe"] or 0), status=DF.STATUS[r["status"]],
                faellig=(R.noch_text(fa).split(",")[0], rang[fa["stufe"]], STUFE[fa["stufe"]][0]) if fa else ("", 9)), r))
        for r in self.db.all("""SELECT b.*, k.name kat, k.symbol, k.farbe, CASE b.art WHEN 'einnahme' THEN -b.betrag ELSE b.betrag END summe,
                (SELECT COUNT(*) FROM dateien WHERE buchung_id=b.id) belege FROM buchungen b LEFT JOIN kategorien k ON k.id=b.kategorie_id
                WHERE b.fahrzeug_id=? AND b.reparatur_id IS NULL AND b.id NOT IN (SELECT buchung_id FROM tankungen)""", (fz,)):
            kat = (r["kat"] or "Sonstiges").replace("Fahrzeug: ", "")
            out.append((-r["id"], "sonstiges", False, r["datum"], r["summe"], dict(
                name=r["text"], art=(kat, kat.lower(), r["farbe"], r["symbol"] or "tag"), teile="", status="", faellig=("", 9),
                betrag=(euro(r["summe"]), r["summe"], GRUEN if r["summe"] < 0 else None)), r))
        zeilen, summe = [], 0
        for i, art, offen, d, c, w, r in out:
            passt = dict(alle=True, reparatur=art == "reparatur", service=art == "service", sonstiges=art == "sonstiges", offen=offen, ohne=not d)
            for k, an in passt.items():
                zaehl[k] += an
            if passt[self.filter]:
                summe += c
                w.update(datum=(datum(d), d or ""), km=(zahl(r["km"]) if r["km"] is not None else "", r["km"] or 0), notiz=r["notiz"],
                         belege=(str(r["belege"]), r["belege"], GRAU, "clip") if r["belege"] else ("", 0))
                zeilen.append((i, w))
        self.l_rep.fuellen(zeilen)
        for (k, t) in FILTER:
            b = self.chips[k]
            b.setChecked(k == self.filter)
            b.setText(f"{t}  {zaehl[k]}" if k != "alle" and zaehl[k] else t)
            b.setVisible(k in ("alle", self.filter) or bool(zaehl[k]))
        self.b_zus.setEnabled(len(self.l_rep.auswahl()) > 1)
        g = R.gemeinsame(self.db, fz)
        self.s_rep.setText(f"{len(zeilen)} Einträge · {euro(summe)} (ohne Sprit)" + (f" · dazu {euro(sum(m for _b, m in g))} Anteil an gemeinsamen Kosten" if g else ""))

    def _rep_auf(self, i):
        self.main.dialog(DF.ReparaturDialog(self, self.db, id_=i)) if i > 0 else self.main.buchung_oeffnen(-i)

    def _faellig_menue(self, teil):
        t = self.db.one("SELECT t.*, r.fahrzeug_id FROM teile t JOIN reparaturen r ON r.id=t.reparatur_id WHERE t.id=?", (teil,))
        m = QMenu(self)
        m.addAction("Wieder gemacht: neu eintragen …", lambda: self._nochmal(t["reparatur_id"]))
        m.addAction("Letzten Eintrag öffnen …", lambda: self._rep_auf(t["reparatur_id"]))
        m.addAction("Intervall ändern …", lambda: self.main.dialog(DF.IntervallDialog(self, self.db, [teil])))
        m.addAction("Nicht mehr erinnern", lambda: (self.db.save("teile", dict(erledigt=1), teil), self.main.geaendert()))
        m.exec(self.cursor().pos())

    def _nochmal(self, i):
        d = DF.ReparaturDialog(self, self.db, self.fz)
        d.vorlage(i)
        self.main.dialog(d)

    def _repmenue(self, m, ids):
        rep, bu = [i for i in ids if i > 0], [-i for i in ids if i < 0]
        if len(ids) == 1:
            m.addAction("Bearbeiten …", lambda: self._rep_auf(ids[0]))
            if rep:
                m.addAction("Nochmal gemacht (als Vorlage) …", lambda: self._nochmal(rep[0]))
        else:
            m.addAction("Zu einer Reparatur zusammenfassen …", lambda: self._zusammen(ids))
        if rep:
            u = QMenu("Art", m)
            for k, (t, s, f) in REPARATURARTEN.items():
                u.addAction(icons.icon(s, f, 16), t).triggered.connect(lambda _=0, k=k: self._setzen(rep, dict(art=k)))
            m.addMenu(u)
            u = QMenu("Status", m)
            for k, t in DF.STATUS.items():
                u.addAction(t).triggered.connect(lambda _=0, k=k: self._setzen(rep, dict(status=k)))
            m.addMenu(u)
            teile = [r["id"] for r in self.db.all(f"SELECT id FROM teile WHERE reparatur_id IN ({','.join('?' * len(rep))})", rep)]
            if teile:
                m.addAction("Wann wieder fällig …", lambda: self.main.dialog(DF.IntervallDialog(self, self.db, teile)))
        if len(bu) == 1 and not rep:
            m.addAction("In Reparatur umwandeln", lambda: self._umwandeln(bu[0]))
        m.addSeparator()
        m.addAction(icons.icon("papierkorb", "#dc2626", 16), "Löschen …", lambda: self._rep_weg(rep, bu))

    def _setzen(self, ids, w):
        with self.db.con:
            for i in ids:
                self.db._save("reparaturen", w, i)
                if "art" in w:
                    self.db.con.execute("UPDATE buchungen SET kategorie_id=? WHERE reparatur_id=?", (self.db.kategorie(DF.KATEGORIE[w["art"]]), i))
        self.main.geaendert()

    def _umwandeln(self, b):
        try:
            R.zusammenfassen(self.db, self.db.wert("SELECT text FROM buchungen WHERE id=?", (b,)), [b], [])
        except ValueError as e:
            self.main.statusBar().showMessage(str(e), 8000)
        self.main.geaendert()

    def _zusammen(self, ids):
        d = DF.ZusammenfassenDialog(self, self.db, [-i for i in ids if i < 0], [i for i in ids if i > 0])
        if self.main.dialog(d):
            self.main.dialog(DF.ReparaturDialog(self, self.db, id_=d.id_))

    def _rep_weg(self, rep, bu):
        q = ",".join("?" * len(rep))
        n = self.db.wert(f"SELECT COUNT(*) FROM buchungen WHERE reparatur_id IN ({q})", rep) + len(bu)
        if fragen(self, "Löschen", f"{len(rep) + len(bu)} Eintrag/Einträge löschen?" + (f"\n\nDabei verschwinden auch {n} Zahlung(en) und alle angehängten Fotos und Belege." if n else "")):
            if rep:
                self.db.reparatur_loeschen(rep)
            if bu:
                self.db.buchung_loeschen(bu)
            self.main.geaendert()

    def _mappe(self):
        from .servicemappe import MappenDialog
        MappenDialog(self, self.db, self.fz).exec()

    def _datei_neu(self):
        for f in QFileDialog.getOpenFileNames(self, "Unterlagen hinzufügen", "", DATEIFILTER)[0]:
            self.db.datei_hinzufuegen(f, self.main.config.get("fotos_klein", True), fahrzeug_id=self.fz)
        self.main.geaendert()

    def _dateimenue(self, pos):
        it = self.l_dat.itemAt(pos)
        if not it:
            return
        i, p = it.data(Qt.UserRole)
        m = QMenu(self)
        m.addAction("Groß ansehen", lambda: self._ansehen(it))
        m.addAction("Mit dem üblichen Programm öffnen", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(p)))
        r = self.db.one("SELECT buchung_id, reparatur_id FROM dateien WHERE id=?", (i,))
        if r["reparatur_id"] or r["buchung_id"]:
            m.addAction("Zugehörigen Eintrag öffnen …", lambda: self.main.go(("reparatur", r["reparatur_id"]) if r["reparatur_id"] else ("buchung", r["buchung_id"])))
        m.addAction("Löschen …", lambda: self._datei_weg(i, it.toolTip()))
        m.exec(self.l_dat.viewport().mapToGlobal(pos))

    def _datei_weg(self, i, name):
        if fragen(self, "Datei löschen", f"„{name.splitlines()[0]}“ endgültig löschen?"):
            self.db.datei_loeschen(i)
            self.main.geaendert()
