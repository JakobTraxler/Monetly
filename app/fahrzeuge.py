"""Bereich Fahrzeuge: Kacheln aller Fahrzeuge und die Detailseite mit Reitern."""
import json
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QGridLayout, QHBoxLayout, QListWidget, QListWidgetItem, QMenu, QStackedWidget, QTabWidget,
                               QVBoxLayout, QWidget)

from . import dialoge as D
from . import icons
from . import rechnen as R
from .core import datum, euro, zahl
from .widgets import (BLAU, DATEIFILTER, GRAU, GRUEN, ROT, Diagramm, Fortschritt, Kennzahl, Liste, Seite, fragen, karte, knopf, label, leeren,
                      neu_knopf, rollflaeche, vorschau)

STUFE = {"faellig": (ROT, "überfällig"), "bald": ("#d97706", "bald fällig"), "ok": (GRUEN, "in Ordnung"), "": (GRAU, "")}


class Fahrzeuge(Seite):
    def __init__(self, main):
        super().__init__(main, "fahrzeuge", "Fahrzeuge", "Doppelklick oder „Öffnen“ zeigt Tankbuch, Kosten, Service und Unterlagen.")
        self.fz = None
        self.b_zurueck = knopf("Alle Fahrzeuge", self.zurueck, "zurueck")
        self.kopf.insertWidget(0, self.b_zurueck)
        self.b_neu = neu_knopf([("Tanken", "zapfsaeule", lambda: main.neue_tankung(self.fz)),
                                ("Reparatur / Service", "werkzeug", lambda: main.neue_buchung("ausgabe", self._vorgabe("Fahrzeug: Reparatur"), service=True)),
                                ("Andere Ausgabe", "ausgaben", lambda: main.neue_buchung("ausgabe", self._vorgabe(None))),
                                ("Service ohne Kosten", "haken", self._service),
                                ("Fixkosten (Versicherung, Vignette …)", "wiederholen", lambda: main.dialog(D.FixDialog(self, self.db, fahrzeug=self.fz))),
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

    def _vorgabe(self, kat):
        fz = self.fz or self.db.wert("SELECT fahrzeug_id FROM tankungen ORDER BY id DESC LIMIT 1") or self.db.wert("SELECT id FROM fahrzeuge WHERE archiv=0")
        d = dict(art="ausgabe", fahrzeug_id=fz)
        if kat:
            with self.db.con:
                d["kategorie_id"] = self.db.kategorie(kat)
        return d

    def _service(self):
        f = self._vorgabe(None)["fahrzeug_id"]
        self.main.dialog(D.ServiceDialog(self, self.db, f)) if f else self.main.dialog(D.FahrzeugDialog(self, self.db))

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
        self.d_verbrauch, self.d_preis = Diagramm(190), Diagramm(150)
        vv.addWidget(self.d_verbrauch)
        vv.addWidget(self.d_preis)
        h.addWidget(f, 3)
        f, self.v_kat = karte()
        h.addWidget(f, 2)
        v.addLayout(h)
        self.erkl = label("", "hint", True)
        v.addWidget(self.erkl)
        self.felder = label("", "infoText", True)
        v.addWidget(self.felder)
        v.addStretch()
        self.reiter.addTab(rollflaeche(w), "Übersicht")
        self.l_tank = Liste(c, "tanken", [("datum", "Datum", 105), ("wo", "Tankstelle", 200), ("km", "km-Stand", 95), ("gef", "Gefahren", 90), ("liter", "Liter", 80),
                                          ("preis", "Preis/l", 85), ("betrag", "Betrag", 95), ("verbrauch", "l/100 km", 90), ("k100", "€/100 km", 90), ("land", "Land", 60),
                                          ("notiz", "Notiz", 160)], self._tankmenue, versteckt=("notiz",))
        self.l_tank.geoeffnet.connect(lambda i: self.main.dialog(D.TankDialog(self, self.db, id_=i)))
        self.l_kost = Liste(c, "fzkosten", [("datum", "Datum", 110), ("text", "Bezeichnung", 260), ("kat", "Kategorie", 200), ("km", "km-Stand", 100), ("betrag", "Betrag", 110),
                                            ("belege", "Fotos/Belege", 100), ("notiz", "Notiz", 200)], self.main.buchung_menue)
        self.l_kost.geoeffnet.connect(self.main.buchung_oeffnen)
        self.l_serv = Liste(c, "service", [("stand", "Status", 120), ("arbeit", "Arbeit", 240), ("datum", "Gemacht am", 110), ("km", "Bei", 80), ("iv", "Intervall", 190),
                                           ("naechste", "Wieder fällig", 160), ("noch", "Noch", 160), ("notiz", "Notiz", 180)], self._servicemenue, versteckt=("notiz",))
        self.l_serv.geoeffnet.connect(self._service_auf)
        for l_ in (self.l_tank, self.l_kost, self.l_serv):
            l_.sortiere("datum")
        self.summen = {}
        for n, l_ in (("Tanken", self.l_tank), ("Kosten & Reparaturen", self.l_kost), ("Service", self.l_serv)):
            w = QWidget()
            v = QVBoxLayout(w)
            v.setContentsMargins(0, 12, 0, 0)
            v.addWidget(l_, 1)
            self.summen[n] = label("", "sumLabel")
            self.summen[n].setAlignment(Qt.AlignRight)
            v.addWidget(self.summen[n])
            self.reiter.addTab(w, n.replace("&", "&&"))
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 12, 0, 0)
        h = QHBoxLayout()
        h.addWidget(knopf("Datei hinzufügen …", self._datei_neu, "plus"))
        h.addWidget(label("Zulassung, Kaufvertrag, Polizze und alle Fotos aus Reparaturen", "hint"))
        h.addStretch()
        v.addLayout(h)
        self.l_dat = QListWidget()
        self.l_dat.setViewMode(QListWidget.IconMode)
        self.l_dat.setIconSize(QSize(130, 100))
        self.l_dat.setGridSize(QSize(170, 150))
        self.l_dat.setResizeMode(QListWidget.Adjust)
        self.l_dat.setMovement(QListWidget.Static)
        self.l_dat.setWordWrap(True)
        self.l_dat.itemDoubleClicked.connect(lambda it: QDesktopServices.openUrl(QUrl.fromLocalFile(it.data(Qt.UserRole)[1])))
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
        self.g.setRowStretch(len(rows) // 2 + 1, 1)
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
        k["gesamt"].setzen(euro(w["gesamt"]), ROT, "inklusive Kauf")
        k["sprit"].setzen(euro(w["sprit"]), sub=f"{w['tankungen']} × getankt, Ø {zahl(w['preis'], 3)} €/l" if w["preis"] else " ")
        k["letzter"].setzen(self._verbrauch(w["letzter"], e), sub=" ")
        k["s100"].setzen(f"{zahl(w['sprit100'] / 100 / teiler, 2)} €" if w["sprit100"] else "–", sub=" ", titel=f"Sprit pro {je}")
        k["reichweite"].setzen(f"{zahl(w['reichweite'])} {e}" if w["reichweite"] else "–", sub=f"bei {r['tank']} Liter Tank" if r["tank"] else "Tankvolumen eintragen")
        t = R.tankliste(self.db, fz)
        mit = [x for x in t if x["verbrauch"]]
        self.d_verbrauch.setzen([datum(x["datum"])[:6] for x in mit], [("l/100 km" if e == "km" else "l/h", BLAU, [x["verbrauch"] / teiler for x in mit], "linie")],
                                lambda v: zahl(v, 1))
        self.d_preis.setzen([datum(x["datum"])[:6] for x in t], [("€ pro Liter", "#d97706", [x["preis"] / 1000 for x in t], "linie")], lambda v: zahl(v, 2))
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
        fe = [f"<b>{a}:</b> {b}" for a, b in json.loads(r["felder"] or "[]")] + ([r["notiz"].replace("\n", "<br>")] if r["notiz"] else [])
        self.felder.setText("<br>".join(fe))
        self.felder.setVisible(bool(fe))
        # Tanken
        self.l_tank.fuellen([(x["id"], dict(
            datum=(datum(x["datum"]), x["datum"] or ""), wo=" ".join(y for y in (x["betreiber"], x["ort"]) if y), km=(zahl(x["km"]), x["km"]),
            gef=(zahl(x["gefahren"]) if x["gefahren"] is not None else "Start", x["gefahren"] or 0), liter=(zahl(x["ml"] / 1000, 2) + ("" if x["voll"] else " ◐"), x["ml"]),
            preis=(zahl(x["preis"] / 1000, 3), x["preis"]), betrag=(euro(x["betrag"]), x["betrag"]),
            verbrauch=(zahl(x["verbrauch"] / teiler, 2) if x["verbrauch"] else "", x["verbrauch"] or 0),
            k100=(zahl(x["kosten100"] / 100 / teiler, 2) if x["kosten100"] else "", x["kosten100"] or 0), land=x["land"], notiz=x["notiz"])) for x in t])
        self.summen["Tanken"].setText(f"{len(t)} Tankungen · {zahl(w['liter'], 2)} l · {euro(w['sprit'])}" + ("  ·  ◐ = nicht voll" if any(not x["voll"] for x in t) else ""))
        # Kosten
        ko = self.db.all("""SELECT b.*, k.name kat, k.symbol, k.farbe, (SELECT COUNT(*) FROM dateien d WHERE d.buchung_id=b.id) n FROM buchungen b
            LEFT JOIN kategorien k ON k.id=b.kategorie_id WHERE b.fahrzeug_id=? AND b.id NOT IN (SELECT buchung_id FROM tankungen)""", (fz,))
        out, sm = [], 0
        for x in ko:
            c = -x["betrag"] if x["art"] == "einnahme" else x["betrag"]
            sm += c
            out.append((x["id"], dict(datum=(datum(x["datum"]), x["datum"] or ""), text=x["text"], betrag=(euro(c), c, GRUEN if c < 0 else None),
                                      kat=(x["kat"] or "ohne Kategorie", (x["kat"] or "").lower(), x["farbe"], x["symbol"] or "tag"), notiz=x["notiz"],
                                      km=(zahl(x["km"]) if x["km"] is not None else "", x["km"] or 0), belege=(str(x["n"]), x["n"], GRAU, "clip") if x["n"] else ("", 0))))
        self.l_kost.fuellen(out)
        self.summen["Kosten & Reparaturen"].setText(f"{len(ko)} Einträge · {euro(sm)} (ohne Sprit)")
        # Service
        sv = R.service_stand(self.db, fz)
        self.service = {x["id"]: x for x in sv}
        out = []
        for x in sv:
            f, tx = STUFE[x["stufe"]]
            iv = " oder ".join(y for y in (f"{zahl(x['intervall_km'])} {e}" if x["intervall_km"] else "", f"{x['intervall_monate']} Monate" if x["intervall_monate"] else "") if y)
            noch = " / ".join(y for y in (f"{zahl(x['noch_km'])} {e}" if x["noch_km"] is not None else "", f"{zahl(x['noch_tage'])} Tage" if x["noch_tage"] is not None else "") if y)
            weg = x["ueberholt"] or x["erledigt"]
            out.append((x["id"], dict(
                stand=("wieder gemacht" if x["ueberholt"] else tx or "kein Intervall", {"faellig": "0", "bald": "1", "ok": "2"}.get(x["stufe"], "3"), f),
                arbeit=x["arbeit"], datum=(datum(x["datum"], ""), x["datum"] or ""), km=(zahl(x["km"]) if x["km"] is not None else "", x["km"] or 0), iv=iv or "–",
                naechste=" / ".join(y for y in (zahl(x["bei_km"]) if x["bei_km"] else "", datum(x["bei_datum"], "")) if y), noch="" if weg else noch, notiz=x["notiz"])))
        self.l_serv.fuellen(out)
        n = sum(1 for x in sv if not x["intervall_km"] and not x["intervall_monate"] and not x["ueberholt"])
        self.summen["Service"].setText(f"{n} Arbeiten ohne Intervall. Mit Rechtsklick kannst du es für mehrere auf einmal festlegen." if n else "")
        # Unterlagen
        self.l_dat.clear()
        for x in self.db.all("""SELECT d.*, COALESCE(b.text, s.arbeit) zu FROM dateien d LEFT JOIN buchungen b ON b.id=d.buchung_id LEFT JOIN service s ON s.id=d.service_id
                WHERE d.fahrzeug_id=? OR b.fahrzeug_id=? OR s.fahrzeug_id=? ORDER BY d.id DESC""", (fz, fz, fz)):
            p = self.db.datei_pfad(x)
            it = QListWidgetItem(vorschau(p, 100), Path(x["name"]).stem[:24] + (f"\n{x['zu'][:24]}" if x["zu"] else ""))
            it.setToolTip(x["name"] + (f"\n{x['zu']}" if x["zu"] else ""))
            it.setData(Qt.UserRole, (x["id"], str(p)))
            self.l_dat.addItem(it)

    # ------------------------------------------------------------ Aktionen
    def _tankmenue(self, m, ids):
        b = [self.db.wert("SELECT buchung_id FROM tankungen WHERE id=?", (i,)) for i in ids]
        if len(ids) == 1:
            m.addAction("Bearbeiten …", lambda: self.l_tank.geoeffnet.emit(ids[0]))
        m.addAction("Löschen …", lambda: self.main.buchungen_loeschen(b))

    def _service_auf(self, i):
        b = self.service[i]["buchung_id"]
        self.main.buchung_oeffnen(b) if b else self.main.dialog(D.ServiceDialog(self, self.db, self.fz, i))

    def _servicemenue(self, m, ids):
        if len(ids) == 1:
            m.addAction("Bearbeiten …", lambda: self._service_auf(ids[0]))
        m.addAction("Intervall festlegen …", lambda: self._intervall(ids))
        ohne = [i for i in ids if not self.service[i]["buchung_id"]]
        if ohne:
            m.addAction("Löschen …", lambda: self._service_weg(ohne))

    def _intervall(self, ids):
        d = IntervallDialog(self, self.db, ids)
        self.main.dialog(d)

    def _service_weg(self, ids):
        if fragen(self, "Service löschen", f"{len(ids)} Service-Eintrag/Einträge löschen?"):
            pf = [r["id"] for r in self.db.all(f"SELECT id FROM dateien WHERE service_id IN ({','.join('?' * len(ids))})", ids)]
            for i in pf:
                self.db.datei_loeschen(i)
            self.db.run(f"DELETE FROM service WHERE id IN ({','.join('?' * len(ids))})", ids)
            self.main.geaendert()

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
        m.addAction("Öffnen", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(p)))
        m.addAction("Löschen …", lambda: self._datei_weg(i, it.toolTip()))
        m.exec(self.l_dat.viewport().mapToGlobal(pos))

    def _datei_weg(self, i, name):
        if fragen(self, "Datei löschen", f"„{name.splitlines()[0]}“ endgültig löschen?"):
            self.db.datei_loeschen(i)
            self.main.geaendert()


class IntervallDialog(D.Dlg):
    def __init__(self, parent, db, ids):
        super().__init__(parent, "Intervall festlegen", "wiederholen")
        self.db, self.ids = db, ids
        self.km, self.mo = D.ZahlFeld(None, "z. B. 15.000"), D.ZahlFeld(None, "z. B. 12")
        self.form.addRow("Wieder nach km/Stunden", self.km)
        self.form.addRow("Wieder nach Monaten", self.mo)
        self.aussen.addWidget(label(f"Gilt für {len(ids)} Eintrag/Einträge. Leer lassen heißt: kein Intervall. Welche Abstände richtig sind, steht im Serviceheft.",
                                    "hint", True))
        self.fertig()

    def speichern(self):
        for i in self.ids:
            self.db.save("service", dict(intervall_km=self.km.ganz() or None, intervall_monate=self.mo.ganz() or None), i)
        return None


