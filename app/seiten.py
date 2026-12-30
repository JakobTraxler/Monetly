"""Bereiche rund ums Geld: Übersicht, Buchungen, Einkommen, Fixkosten, Vermögen, Sparen & Budgets, Dokumente."""
from datetime import date

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QComboBox, QGridLayout, QHBoxLayout, QLineEdit, QMenu, QPushButton, QTabWidget, QWidget)

from . import dialoge as D
from . import icons
from . import rechnen as R
from . import theme as T
from .core import ARTEN, MONATE, RHYTHMEN, WERTARTEN, datum, euro, zahl
from .widgets import (BLAU, DUNKEL, GRAU, GRUEN, ROT, Diagramm, Fortschritt, Kennzahl, Liste, OrdnenDialog, Seite, fragen,
                      jahresdiagramm, karte, knopf, label, leeren, liste_aus, neu_knopf, rollflaeche, vorschau)

VIOLETT = "#7c3aed"


def monatswahl(leer="Ganzes Jahr"):
    c = QComboBox()
    c.addItem(leer, None)
    for i, m in enumerate(MONATE, 1):
        c.addItem(m, i)
    c.setMaxVisibleItems(13)
    return c


def euro_text(c):
    return GRUEN if c > 0 else ROT if c < 0 else DUNKEL


# ---------------------------------------------------------------- Übersicht
KACHELN = [("zahlen", "Einnahmen, Ausgaben, Gespart, Übrig"), ("todo", "Was ist noch zu tun?"), ("kategorien", "Größte Ausgaben"),
           ("verlauf", "Verlauf im Jahr"), ("fahrzeuge", "Fahrzeuge"), ("vermoegen", "Vermögen"), ("ziele", "Sparziele")]


class Uebersicht(Seite):
    def __init__(self, main):
        super().__init__(main, "uebersicht", "Übersicht")
        self.monat = monatswahl()
        self.monat.setCurrentIndex(date.today().month)
        self.monat.currentIndexChanged.connect(lambda _: self.refresh())
        self.kopf.addWidget(self.monat)
        self.kopf.addWidget(knopf("Anpassen", self.anpassen, "einstellungen"))
        self.inhalt = QWidget()
        self.g = QGridLayout(self.inhalt)
        self.g.setContentsMargins(0, 0, 8, 0)
        self.g.setSpacing(10)
        self.v.addWidget(rollflaeche(self.inhalt), 1)

    def anpassen(self):
        n = OrdnenDialog.fragen(self, "Übersicht anpassen", KACHELN, self.an(), [k for k, _t in KACHELN])
        if n:
            self.main.config.set("kacheln", n)
            self.refresh()

    def an(self):
        da = {k for k, _t in KACHELN}
        return [k for k in self.main.config.get("kacheln") or [] if k in da] or [k for k, _t in KACHELN]

    def refresh(self):
        j, m = self.main.jahr(), self.monat.currentData()
        self.monat.setEnabled(j is not None)
        m = m if j else None
        self.titel.setText("Übersicht " + (f"{MONATE[m - 1]} {j}" if m else str(j) if j else "aller Jahre"))
        leeren(self.g)
        reihen = []                             # je Reihe eine breite oder zwei schmale Kacheln; eine einzelne schmale wird breit
        for k in self.an():
            w = getattr(self, "_" + k)(j, m)
            if w is not None:
                schmal = k not in ("zahlen", "verlauf")
                if schmal and reihen and reihen[-1][0] and len(reihen[-1][1]) == 1:
                    reihen[-1][1].append(w)
                else:
                    reihen.append((schmal, [w]))
        z = 0
        for z, (_s, ws) in enumerate(reihen):
            for s, w in enumerate(ws):
                self.g.addWidget(w, z, s, 1, 3 - len(ws))
        self.g.setRowStretch(z + 1, 1)
        self.g.setColumnStretch(0, 1)
        self.g.setColumnStretch(1, 1)

    def _zahlen(self, j, m):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        d = R.summen(self.db, j, m)
        for t, c, f, sub in (("Einnahmen", d["einnahmen"], GRUEN, ""),
                             ("Ausgaben", d["ausgaben"], ROT, f"davon {euro(d['einmalig'])} Anschaffungen" if d["einmalig"] else ""),
                             ("Gespart", d["gespart"], VIOLETT, f"Sparquote {zahl(d['quote'], 1)} %" if d["quote"] is not None else ""),
                             ("Übrig", d["uebrig"], euro_text(d["uebrig"]), "Einnahmen − Ausgaben − Gespart")):
            k = Kennzahl(t)
            k.setzen(euro(c), f, sub or " ")
            h.addWidget(k)
        return w

    def _todo(self, j, m):
        f, v = karte("Was ist noch zu tun?")
        h = R.hinweise(self.db)
        if not h:
            v.addWidget(label("Alles erledigt.", farbe=GRUEN))
        for farbe, text, ziel in h[:7]:
            b = QPushButton(text.replace("&", "&&") + "   →")
            b.setObjectName("todoItem")
            b.setToolTip(text)
            b.setMinimumWidth(100)
            b.setStyleSheet(f"border-left: 3px solid {T.c(farbe)}")
            b.clicked.connect(lambda _=0, z=ziel: self.main.go(z))
            v.addWidget(b)
        if len(h) > 7:
            v.addWidget(label(f"und {len(h) - 7} weitere", "hint"))
        v.addStretch()
        return f

    def _verlauf(self, j, m):
        f, v = karte(f"Verlauf {j}" if j else "Verlauf je Jahr")
        d = Diagramm()
        if j:
            r = R.monatsreihe(self.db, j)
            namen = None
        else:
            namen = sorted(self.db.jahre())
            r = [R.summen(self.db, x) for x in namen]
        reihen = [("Einnahmen", GRUEN, [x["einnahmen"] for x in r], "balken"), ("Ausgaben", ROT, [x["ausgaben"] for x in r], "balken"),
                  ("Gespart", VIOLETT, [x["gespart"] for x in r], "balken")]
        from .widgets import euro_kurz
        jahresdiagramm(d, reihen) if j else d.setzen([str(n) for n in namen], reihen, euro_kurz)
        v.addWidget(d)
        return f

    def _kategorien(self, j, m):
        f, v = karte("Größte Ausgaben")
        r = R.nach_kategorie(self.db, j, m)[:6]
        for x in r:
            v.addWidget(Fortschritt(x["name"], euro(x["summe"]), x["summe"] / max(r[0]["summe"], 1), x["farbe"], x["symbol"] or "tag"))
        if not r:
            v.addWidget(label("Noch keine Ausgaben in diesem Zeitraum.", "hint"))
        v.addStretch()
        return f

    def _fahrzeuge(self, j, m):
        r = self.db.all("SELECT * FROM fahrzeuge WHERE archiv=0 ORDER BY name")
        if not r:
            return None
        f, v = karte("Fahrzeuge")
        for x in r:
            w = R.fahrzeug_werte(self.db, x["id"])
            teile = [f"{zahl(w['km'])} {x['einheit']}" if w["km"] else "", f"{zahl(w['verbrauch'], 1)} l/100 km" if w["verbrauch"] and x["einheit"] == "km" else "",
                     f"{zahl(w['betrieb_km'], 2)} €/{x['einheit']}" if w["betrieb_km"] else ""]
            b = QPushButton(icons.icon(x["symbol"] or "auto", x["farbe"] or BLAU, 20), f"  {x['name'].replace('&', '&&')}   " + "  ·  ".join(t for t in teile if t))
            b.setObjectName("todoItem")
            b.setIconSize(QSize(20, 20))
            b.clicked.connect(lambda _=0, i=x["id"]: self.main.go(("fahrzeuge", i)))
            v.addWidget(b)
        v.addStretch()
        return f

    def _vermoegen(self, j, m):
        if not self.db.wert("SELECT (SELECT COUNT(*) FROM konten) + (SELECT COUNT(*) FROM werte)"):
            return None
        x = R.vermoegen(self.db)
        f, v = karte("Vermögen heute")
        v.addWidget(label(euro(x["gesamt"]), "kpiValue"))
        summe = max(abs(x["konten"]), x["papiere"], x["sonst"], x["schulden"], 1)
        for t, k, c, s in (("Konten", "konten", BLAU, "bank"), ("Aktien und ETFs", "papiere", VIOLETT, "verlauf"), ("Andere Werte", "sonst", "#0f766e", "box"),
                           ("Schulden", "schulden", ROT, "ausgaben")):
            if x[k]:
                v.addWidget(Fortschritt(t, euro(x[k]), x[k] / summe, c, s))
        v.addStretch()
        return f

    def _ziele(self, j, m):
        r = self.db.all("SELECT * FROM sparziele WHERE archiv=0 ORDER BY name")
        if not r:
            return None
        f, v = karte("Sparziele")
        for x in r[:6]:
            s = R.sparstand(self.db, x["id"])
            v.addWidget(Fortschritt(x["name"], euro(s) + (f" von {euro(x['ziel'])}" if x["ziel"] else ""), s / x["ziel"] if x["ziel"] else 0,
                                    x["farbe"], x["symbol"]))
        v.addStretch()
        return f


# ---------------------------------------------------------------- Buchungen
class Buchungen(Seite):
    CHIPS = [("alle", "Alle"), ("einnahme", "Einnahmen"), ("ausgabe", "Ausgaben"), ("sparen", "Sparen"), ("umbuchung", "Umbuchungen"),
             ("ohne_datum", "Ohne Datum"), ("ohne_kategorie", "Ohne Kategorie")]
    FARBE = {"einnahme": GRUEN, "ausgabe": ROT, "sparen": VIOLETT, "umbuchung": BLAU}

    def __init__(self, main):
        super().__init__(main, "buchungen", "Buchungen", "Alles an einem Ort. Doppelklick öffnet, Rechtsklick zeigt weitere Aktionen.")
        self.filter = "alle"
        h = QHBoxLayout()
        h.addWidget(neu_knopf(main.neu_menue()))
        self.chips = {}
        for k, t in self.CHIPS:
            b = QPushButton(t)
            b.setObjectName("filterChip")
            b.setCheckable(True)
            b.clicked.connect(lambda _=0, k=k: self.zeige(k))
            self.chips[k] = b
            h.addWidget(b)
        h.addStretch()
        self.v.addLayout(h)
        h = QHBoxLayout()
        self.monat = monatswahl()
        self.kat, self.fz = QComboBox(), QComboBox()
        self.such = QLineEdit()
        self.such.setPlaceholderText("Suchen …")
        icons.search_icon(self.such)
        for w, s in ((self.monat, 1), (self.kat, 2), (self.fz, 1), (self.such, 2)):
            h.addWidget(w, s)
        self.v.addLayout(h)
        self.l = Liste(main.config, "buchungen", [("datum", "Datum", 105), ("text", "Bezeichnung", 260), ("kat", "Kategorie", 190), ("fz", "Fahrzeug", 110),
                                                  ("konto", "Konto", 120), ("betrag", "Betrag", 110), ("anteil", "Mein Anteil", 100), ("art", "Art", 100),
                                                  ("km", "km-Stand", 90), ("notiz", "Notiz", 180), ("belege", "Belege", 70)],
                       self.menue, versteckt=("konto", "anteil", "art", "km", "notiz"))
        self.l.sortiere("datum")
        self.l.geoeffnet.connect(main.buchung_oeffnen)
        self.v.addWidget(self.l, 1)
        self.summe = label("", "sumLabel")
        self.summe.setAlignment(Qt.AlignRight)
        self.v.addWidget(self.summe)
        for c in (self.monat, self.kat, self.fz):
            c.currentIndexChanged.connect(lambda _: self._liste())
        self.such.textChanged.connect(lambda _: self._liste())

    def zeige(self, k):
        self.filter = k
        self._liste()

    def refresh(self):
        for c, tab, leer in ((self.kat, "kategorien", "Alle Kategorien"), (self.fz, "fahrzeuge", "Alle Fahrzeuge")):
            wert = c.currentData()
            c.blockSignals(True)
            c.clear()
            c.addItem(leer, None)
            for i, n, s, f in liste_aus(self.db, tab, wert):
                c.addItem(icons.icon(s, f, 16), n, i)
            c.setCurrentIndex(max(0, c.findData(wert)))
            c.blockSignals(False)
        self.fz.setVisible(self.fz.count() > 1)
        self._liste()

    def _liste(self):
        wo, a = ["1=1"], []
        j, m, f = self.main.jahr(), self.monat.currentData(), self.filter
        if f == "ohne_datum":
            wo.append("b.datum IS NULL")
        elif j:
            wo.append("b.datum LIKE ?")
            a.append(f"{j}-{m:02d}-%" if m else f"{j}-%")
        if f == "ohne_kategorie":
            wo.append("b.kategorie_id IS NULL AND b.art IN ('ausgabe','einnahme')")
        elif f in ARTEN:
            wo.append("b.art=?")
            a.append(f)
        for c, sp in ((self.kat, "kategorie_id"), (self.fz, "fahrzeug_id")):
            if c.currentData():
                wo.append(f"b.{sp}=?")
                a.append(c.currentData())
        t = self.such.text().strip()
        if t:
            wo.append("(b.text LIKE ? OR b.notiz LIKE ? OR k.name LIKE ?)")
            a += [f"%{t}%"] * 3
        rows = self.db.all(f"""SELECT b.*, k.name kat, k.symbol, k.farbe, f.name fz, f.einheit, o.name konto, z.name zielkonto, s.name sparziel,
            (SELECT COUNT(*) FROM dateien d WHERE d.buchung_id=b.id) belege FROM buchungen b LEFT JOIN kategorien k ON k.id=b.kategorie_id
            LEFT JOIN fahrzeuge f ON f.id=b.fahrzeug_id LEFT JOIN konten o ON o.id=b.konto_id LEFT JOIN konten z ON z.id=b.ziel_konto_id
            LEFT JOIN sparziele s ON s.id=b.sparziel_id WHERE {' AND '.join(wo)}""", a)
        out, sm = [], dict.fromkeys(ARTEN, 0)
        for r in rows:
            mein = r["anteil"] if r["anteil"] is not None else r["betrag"]
            sm[r["art"]] += mein
            c = r["betrag"] if r["art"] == "einnahme" else -r["betrag"]
            sym, farb = (r["symbol"], r["farbe"]) if r["kat"] else D.ART_SYMBOL[r["art"]]
            konto = " → ".join(x for x in (r["konto"], r["zielkonto"]) if x)
            out.append((r["id"], dict(
                datum=(datum(r["datum"]), r["datum"] or ""), text=r["text"], fz=r["fz"], konto=konto, notiz=r["notiz"], art=ARTEN[r["art"]],
                kat=(r["kat"] or r["sparziel"] or (ARTEN[r["art"]] if r["art"] in ("sparen", "umbuchung") else "ohne Kategorie"),
                     (r["kat"] or "").lower(), farb, sym),
                betrag=(euro(c, r["art"] == "einnahme") if r["art"] != "umbuchung" else euro(r["betrag"]), c, self.FARBE[r["art"]]),
                anteil=(euro(mein), mein), km=(f"{zahl(r['km'])} {r['einheit'] or ''}" if r["km"] is not None else "", r["km"] or 0),
                belege=(f"{r['belege']}", r["belege"], GRAU, "clip") if r["belege"] else ("", 0))))
        self.l.fuellen(out)
        for k, b in self.chips.items():
            b.setChecked(k == f)
        n = self.db.wert("SELECT COUNT(*) FROM buchungen WHERE datum IS NULL")
        self.chips["ohne_datum"].setText(f"Ohne Datum  {n}" if n else "Ohne Datum")
        self.chips["ohne_datum"].setVisible(bool(n) or f == "ohne_datum")
        self.summe.setText(f"{len(rows)} Buchungen · Einnahmen <span style='color:{T.c(GRUEN)}'>{euro(sm['einnahme'])}</span> · "
                           f"Ausgaben <span style='color:{T.c(ROT)}'>{euro(sm['ausgabe'])}</span>"
                           + (f" · Gespart {euro(sm['sparen'])}" if sm["sparen"] else ""))

    def menue(self, m, ids):
        self.main.buchung_menue(m, ids)


# ---------------------------------------------------------------- Einkommen
class Einkommen(Seite):
    def __init__(self, main):
        super().__init__(main, "einkommen", "Einkommen", "Wie sich Gehalt und andere Einnahmen entwickeln.")
        self.kopf.addWidget(neu_knopf([("Einnahme", "einnahmen", lambda: main.neue_buchung("einnahme"))]))
        h = QHBoxLayout()
        self.k = [Kennzahl("Einnahmen"), Kennzahl("Ø pro Monat"), Kennzahl("Zum Vorjahr"), Kennzahl("Letztes Gehalt")]
        for x in self.k:
            h.addWidget(x)
        self.v.addLayout(h)
        f, v = karte("Im Vergleich")
        self.d = Diagramm(240)
        v.addWidget(self.d)
        self.v.addWidget(f)
        self.l = Liste(main.config, "einkommen", [("datum", "Datum", 110), ("text", "Bezeichnung", 260), ("kat", "Kategorie", 200), ("betrag", "Betrag", 130),
                                                  ("vor", "Zum vorigen Mal", 150)], main.buchung_menue)
        self.l.sortiere("datum")
        self.l.geoeffnet.connect(main.buchung_oeffnen)
        self.v.addWidget(self.l, 1)

    def refresh(self):
        j = self.main.jahr() or date.today().year
        a, b = [x["einnahmen"] for x in R.monatsreihe(self.db, j)], [x["einnahmen"] for x in R.monatsreihe(self.db, j - 1)]
        hat = [x for x in a if x]
        self.k[0].setzen(euro(sum(a)), GRUEN, titel=f"Einnahmen {j}")
        self.k[1].setzen(euro(sum(a) / len(hat)) if hat else "–", sub=f"aus {len(hat)} Monaten mit Einnahmen" if hat else "")
        bis = max((i for i, x in enumerate(a) if x), default=-1) + 1       # nur gleiche Monate vergleichen
        vor = sum(b[:bis])
        p = (sum(a) - vor) / vor * 100 if vor else None
        self.k[2].setzen(f"{'+' if p >= 0 else ''}{zahl(p, 1)} %" if p is not None else "–", GRUEN if (p or 0) >= 0 else ROT,
                         f"Jänner bis {MONATE[bis - 1]}" if p is not None else f"keine Daten aus {j - 1}")
        r = self.db.all("""SELECT b.*, k.name kat, k.symbol, k.farbe FROM buchungen b LEFT JOIN kategorien k ON k.id=b.kategorie_id
            WHERE b.art='einnahme' ORDER BY b.datum, b.id""")
        letzte, out, gehalt = {}, [], None
        for x in r:
            v = letzte.get(x["kategorie_id"])
            letzte[x["kategorie_id"]] = x["betrag"]
            if x["kat"] == "Gehalt":
                gehalt = (x, v)
            if self.main.jahr() and not (x["datum"] or "").startswith(str(j)):
                continue
            diff = x["betrag"] - v if v is not None and x["kat"] == "Gehalt" else None
            out.append((x["id"], dict(datum=(datum(x["datum"]), x["datum"] or ""), text=x["text"], betrag=(euro(x["betrag"]), x["betrag"], GRUEN),
                                      kat=(x["kat"] or "ohne Kategorie", (x["kat"] or "").lower(), x["farbe"], x["symbol"] or "geld"),
                                      vor=(euro(diff, True) if diff else "", diff or 0, euro_text(diff or 0)))))
        self.l.fuellen(out)
        if gehalt:
            x, v = gehalt
            self.k[3].setzen(euro(x["betrag"]), sub=f"{euro(x['betrag'] - v, True)} zum vorigen" if v is not None and v != x["betrag"] else datum(x["datum"]))
        else:
            self.k[3].setzen("–")
        reihen = [(str(j), GRUEN, a, "balken")]
        if any(b):
            reihen.insert(0, (str(j - 1), "#9ca3af", b, "balken"))
        jahresdiagramm(self.d, reihen)


# ---------------------------------------------------------------- Fixkosten
class Fixkosten(Seite):
    def __init__(self, main):
        super().__init__(main, "fixkosten", "Fixkosten", "Alles, was regelmäßig kommt und geht. Fällige Zahlungen bestätigst du gesammelt.")
        self.b_faellig = knopf("Fällige bestätigen", self.faellig, "haken")
        self.kopf.addWidget(self.b_faellig)
        self.kopf.addWidget(neu_knopf([("Fixkosten", "wiederholen", lambda: main.dialog(D.FixDialog(self, self.db)))]))
        h = QHBoxLayout()
        self.k = [Kennzahl("Ausgaben pro Monat"), Kennzahl("Ausgaben pro Jahr"), Kennzahl("Sparraten pro Monat"), Kennzahl("Bleibt nach Fixkosten")]
        for x in self.k:
            h.addWidget(x)
        self.v.addLayout(h)
        self.l = Liste(main.config, "fixkosten", [("name", "Name", 230), ("kat", "Kategorie", 180), ("betrag", "Betrag", 110), ("wie", "Wie oft", 120),
                                                  ("monat", "Pro Monat", 110), ("naechste", "Nächste Zahlung", 130), ("fz", "Fahrzeug", 110), ("ende", "Endet", 100),
                                                  ("notiz", "Notiz", 180)], self.menue, versteckt=("ende", "notiz"))
        self.l.sortiere("naechste", False)
        self.l.geoeffnet.connect(lambda i: main.dialog(D.FixDialog(self, self.db, i)))
        self.v.addWidget(self.l, 1)

    def faellig(self):
        if R.faellige(self.db):
            self.main.dialog(D.FaelligDialog(self, self.db))

    def refresh(self):
        n = len(R.faellige(self.db))
        self.b_faellig.setText(f"{n} fällige bestätigen" if n else "Nichts fällig")
        self.b_faellig.setEnabled(bool(n))
        r = self.db.all("""SELECT x.*, k.name kat, k.symbol, k.farbe, f.name fz, s.name ziel FROM fixkosten x LEFT JOIN kategorien k ON k.id=x.kategorie_id
            LEFT JOIN fahrzeuge f ON f.id=x.fahrzeug_id LEFT JOIN sparziele s ON s.id=x.sparziel_id""")
        sm, out, heute = {"ausgabe": 0, "einnahme": 0, "sparen": 0}, [], date.today().isoformat()
        rh = dict(RHYTHMEN)
        for x in r:
            pm, aktiv = R.pro_monat(x), R.fix_aktiv(x)
            if aktiv:
                sm[x["art"]] += pm
            sym, farb = (x["symbol"], x["farbe"]) if x["kat"] else D.ART_SYMBOL[x["art"]]
            fa = GRUEN if x["art"] == "einnahme" else VIOLETT if x["art"] == "sparen" else None
            out.append((x["id"], dict(
                name=(x["name"] + ("" if aktiv else "  (beendet)"), x["name"].lower(), None if aktiv else GRAU),
                kat=(x["kat"] or x["ziel"] or {"sparen": "Sparrate"}.get(x["art"], "ohne Kategorie"), (x["kat"] or "").lower(), farb, sym),
                betrag=(euro(x["betrag"]), x["betrag"], fa), wie=(rh.get(x["rhythmus"], f"alle {x['rhythmus']} Monate"), str(x["rhythmus"]).zfill(3)),
                monat=(euro(pm), pm, fa), fz=x["fz"], ende=(datum(x["ende"], ""), x["ende"] or ""), notiz=x["notiz"],
                naechste=(datum(x["naechste"]) if aktiv else "", x["naechste"], ROT if aktiv and x["naechste"] <= heute else None))))
        self.l.fuellen(out)
        self.k[0].setzen(euro(sm["ausgabe"]), ROT, "jährliche Zahlungen anteilig")
        self.k[1].setzen(euro(sm["ausgabe"] * 12), ROT)
        self.k[2].setzen(euro(sm["sparen"]), VIOLETT)
        rest = sm["einnahme"] - sm["ausgabe"] - sm["sparen"]
        self.k[3].setzen(euro(rest) if sm["einnahme"] else "–", euro_text(rest) if sm["einnahme"] else DUNKEL,
                         "pro Monat" if sm["einnahme"] else "Gehalt als Einnahme anlegen")

    def menue(self, m, ids):
        if len(ids) == 1:
            m.addAction("Bearbeiten …", lambda: self.l.geoeffnet.emit(ids[0]))
        m.addAction("Löschen …", lambda: self._weg(ids))

    def _weg(self, ids):
        if fragen(self, "Fixkosten löschen", f"{len(ids)} Eintrag/Einträge löschen?\n\nBereits gebuchte Zahlungen bleiben erhalten. Soll nur "
                  "nichts mehr kommen, trage stattdessen ein Ende ein."):
            self.db.run(f"DELETE FROM fixkosten WHERE id IN ({','.join('?' * len(ids))})", ids)
            self.main.geaendert()


# ---------------------------------------------------------------- Vermögen
class Vermoegen(Seite):
    """Zeilen-ids: Werte positiv, Konten negativ."""

    def __init__(self, main):
        super().__init__(main, "vermoegen", "Vermögen", "Konten, Aktien, ETFs und andere Werte, abzüglich Schulden.")
        self.b_kurse = knopf("Kurse aktualisieren", lambda: main.kurse_laden(True), "wiederholen")
        self.kopf.addWidget(self.b_kurse)
        self.kopf.addWidget(neu_knopf([("Konto", "bank", lambda: main.dialog(D.KontoDialog(self, self.db)))] + [
            (t, s, lambda a=a: main.dialog(D.WertDialog(self, self.db, a))) for a, (t, s, _f, _k) in WERTARTEN.items()]))
        h = QHBoxLayout()
        self.k = [Kennzahl("Gesamtvermögen"), Kennzahl("Konten"), Kennzahl("Aktien und ETFs"), Kennzahl("Schulden")]
        for x in self.k:
            h.addWidget(x)
        self.v.addLayout(h)
        f, v = karte("Verlauf")
        self.d = Diagramm(200)
        v.addWidget(self.d)
        self.v.addWidget(f)
        self.l = Liste(main.config, "vermoegen", [("name", "Name", 240), ("art", "Art", 160), ("menge", "Stück", 90), ("kurs", "Kurs", 110), ("wert", "Wert", 120),
                                                  ("gewinn", "Gewinn/Verlust", 170), ("stand", "Stand", 130), ("teil", "Anteil", 80), ("kuerzel", "Kürzel", 90),
                                                  ("notiz", "Notiz", 160)], self.menue, versteckt=("kuerzel", "notiz"))
        self.l.sortiere("wert")
        self.l.geoeffnet.connect(self._auf)
        self.v.addWidget(self.l, 1)
        self.v.addWidget(label("Kurse kommen von Yahoo Finance (ohne Gewähr, teils verzögert), Währungen von frankfurter.dev. Sparziele zählen nicht extra, "
                               "weil das Geld auf einem Konto liegt.", "hint", True))

    def _auf(self, i):
        self.main.dialog(D.WertDialog(self, self.db, id_=i) if i > 0 else D.KontoDialog(self, self.db, -i))

    def refresh(self):
        x = R.vermoegen(self.db)
        self.k[0].setzen(euro(x["gesamt"]), euro_text(x["gesamt"]) if x["gesamt"] < 0 else DUNKEL,
                         f"{x['ohne_kurs']} ohne Kurs, nicht mitgezählt" if x["ohne_kurs"] else "")
        self.k[1].setzen(euro(x["konten"]), BLAU)
        self.k[2].setzen(euro(x["papiere"]), VIOLETT, f"{euro(x['gewinn'], True)} seit Kauf" if x["gewinn"] else "")
        self.k[3].setzen(euro(x["schulden"]), ROT if x["schulden"] else DUNKEL)
        out, brutto = [], max(x["konten"] + x["papiere"] + x["sonst"], 1)
        for k in self.db.all("SELECT * FROM konten WHERE archiv=0"):
            w = R.kontostand(self.db, k["id"])
            out.append((-k["id"], dict(name=k["name"], art=("Konto", "konto", k["farbe"], k["symbol"] or "bank"), wert=(euro(w), w, ROT if w < 0 else None),
                                       menge=("", 0), kurs=("", 0), gewinn=("", 0), teil=(f"{zahl(100 * w / brutto, 1)} %", w))))
        for z in self.db.all("SELECT * FROM werte WHERE archiv=0"):
            w = R.wert_von(z)
            s = -1 if z["art"] == "schuld" else 1
            g = w - z["einstand"] if w is not None and z["menge"] is not None and z["einstand"] else None
            out.append((z["id"], dict(
                name=z["name"], art=(WERTARTEN[z["art"]][0], WERTARTEN[z["art"]][0].lower(), z["farbe"], z["symbol"]), notiz=z["notiz"], kuerzel=z["kuerzel"],
                menge=(f"{z['menge']:,.6f}".rstrip("0").rstrip(".").replace(",", " ").replace(".", ",") if z["menge"] is not None else "", z["menge"] or 0),
                kurs=(f"{zahl(z['kurs_eur'], 2)} €" if z["kurs_eur"] is not None else "fehlt" if z["menge"] is not None else "", z["kurs_eur"] or 0),
                wert=(euro(s * w) if w is not None else "–", s * (w or 0), ROT if s < 0 else None),
                gewinn=(f"{euro(g, True)} ({'+' if g >= 0 else ''}{zahl(100 * g / z['einstand'], 1)} %)" if g is not None else "", g or 0, euro_text(g or 0)),
                stand=(f"{datum(z['kurs_zeit'][:10])} {z['kurs_zeit'][11:16]}" if z["kurs_zeit"] else "von Hand" if z["menge"] is not None else "", z["kurs_zeit"] or ""),
                teil=(f"{zahl(100 * w / brutto, 1)} %", w) if w is not None and s > 0 else ("", 0))))
        self.l.fuellen(out)
        v = self.db.all("SELECT * FROM (SELECT * FROM verlauf ORDER BY datum DESC LIMIT 400) ORDER BY datum")
        from .widgets import euro_kurz
        self.d.setzen([datum(r["datum"])[:6] for r in v], [
            ("Gesamt", T.BASE, [r["konten"] + r["papiere"] + r["sonst"] - r["schulden"] for r in v], "linie")] + (
            [("Aktien und ETFs", VIOLETT, [r["papiere"] for r in v], "linie")] if any(r["papiere"] for r in v) else []), euro_kurz)

    def menue(self, m, ids):
        if len(ids) == 1:
            i = ids[0]
            m.addAction("Bearbeiten …", lambda: self._auf(i))
            if i > 0 and self.db.wert("SELECT menge FROM werte WHERE id=?", (i,)) is not None:
                m.addAction("Kauf oder Verkauf eintragen …", lambda: self.main.dialog(D.NachkaufDialog(self, self.db, i)))
            if i > 0:
                m.addAction("Löschen …", lambda: self._weg(i))

    def _weg(self, i):
        if fragen(self, "Löschen", f"„{self.db.wert('SELECT name FROM werte WHERE id=?', (i,))}“ aus dem Vermögen entfernen?"):
            self.db.run("DELETE FROM werte WHERE id=?", (i,))
            self.main.geaendert()


# ---------------------------------------------------------------- Sparen & Budgets
class Sparen(Seite):
    def __init__(self, main):
        super().__init__(main, "sparen", "Sparen & Budgets")
        self.kopf.addWidget(neu_knopf([("Sparen / Entnahme", "sparschwein", lambda: main.neue_buchung("sparen")),
                                       ("Sparziel", "ziel", lambda: main.dialog(D.ZielDialog(self, self.db)))]))
        self.t = QTabWidget()
        self.v.addWidget(self.t, 1)
        self.felder = []
        for n in ("Sparziele", "Budgets"):
            w = QWidget()
            g = QGridLayout(w)
            g.setContentsMargins(0, 12, 8, 0)
            g.setSpacing(10)
            self.t.addTab(rollflaeche(w), n)
            self.felder.append(g)

    def refresh(self):
        g = self.felder[0]
        leeren(g)
        r = self.db.all("SELECT * FROM sparziele ORDER BY archiv, name")
        for i, x in enumerate(r):
            s = R.sparstand(self.db, x["id"])
            f, v = karte(x["name"] + ("  (abgeschlossen)" if x["archiv"] else ""), x["symbol"])
            v.addWidget(label(euro(s), "kpiValue"))
            if x["ziel"]:
                v.addWidget(Fortschritt(f"{zahl(min(100 * s / x['ziel'], 999), 0)} % von {euro(x['ziel'])}", "geschafft" if s >= x["ziel"] else
                                        f"fehlen {euro(x['ziel'] - s)}", s / x["ziel"], x["farbe"]))
            if x["ziel"] and x["bis"] and s < x["ziel"]:
                mon = (int(x["bis"][:4]) - date.today().year) * 12 + int(x["bis"][5:7]) - date.today().month
                v.addWidget(label(f"Bis {datum(x['bis'])}: {euro((x['ziel'] - s) / max(mon, 1))} pro Monat nötig" if mon > 0 else
                                  f"Termin war {datum(x['bis'])}", "hint"))
            h = QHBoxLayout()
            h.addWidget(knopf("Einzahlen", lambda i=x["id"]: self.main.neue_buchung("sparen", dict(art="sparen", sparziel_id=i, text=f"Sparen {self._n(i)}", datum=None)), "plus"))
            h.addWidget(knopf("Bearbeiten", lambda i=x["id"]: self.main.dialog(D.ZielDialog(self, self.db, i)), "stift"))
            h.addStretch()
            v.addLayout(h)
            g.addWidget(f, i // 2, i % 2)
        if not r:
            g.addWidget(label("Noch kein Sparziel. Lege z. B. „Notgroschen“ oder „Urlaub“ über + Neu an.", "hint"), 0, 0)
        self._stretch(g, len(r))
        g = self.felder[1]
        leeren(g)
        h = date.today()
        j = self.main.jahr() or h.year
        m = h.month if j == h.year else 12
        ist = {x["id"]: x["summe"] for x in R.nach_kategorie(self.db, j, m)}
        g.addWidget(label(f"Ausgaben im {MONATE[m - 1]} {j}. Budgets legst du pro Kategorie fest: Klick auf „Budget festlegen“ oder in den Einstellungen.",
                          "hint", True), 0, 0, 1, 2)
        r = self.db.all("SELECT * FROM kategorien WHERE art='ausgabe' AND archiv=0 ORDER BY budget IS NULL, name")
        mit = [x for x in r if x["budget"]]
        for i, x in enumerate(mit):
            s = ist.get(x["id"], 0)
            f, v = karte(x["name"], x["symbol"])
            v.addWidget(Fortschritt(f"{euro(s)} von {euro(x['budget'])}", f"{euro(x['budget'] - s)} frei" if s <= x["budget"] else
                                    f"{euro(s - x['budget'])} drüber", s / x["budget"], ROT if s > x["budget"] else x["farbe"]))
            v.addWidget(knopf("Ändern", lambda i=x["id"]: self.main.dialog(D.KategorieDialog(self, self.db, i))), 0, Qt.AlignLeft)
            g.addWidget(f, 1 + i // 2, i % 2)
        z = 2 + (len(mit) + 1) // 2
        b = QPushButton("Budget festlegen ▾")

        def menue():
            q = QMenu(b)
            for x in r:
                if not x["budget"]:
                    q.addAction(icons.icon(x["symbol"], x["farbe"], 16), x["name"].replace("&", "&&")).triggered.connect(
                        lambda _=0, i=x["id"]: self.main.dialog(D.KategorieDialog(self, self.db, i)))
            q.exec(b.mapToGlobal(b.rect().bottomLeft()))
        b.clicked.connect(menue)
        g.addWidget(b, z, 0, Qt.AlignLeft)
        self._stretch(g, 2 * z + 2)

    def _n(self, i):
        return self.db.wert("SELECT name FROM sparziele WHERE id=?", (i,))

    @staticmethod
    def _stretch(g, n):
        for z in range(g.rowCount() + 1):
            g.setRowStretch(z, 0)
        g.setRowStretch(n // 2 + 1, 1)
        g.setColumnStretch(0, 1)
        g.setColumnStretch(1, 1)


# ---------------------------------------------------------------- Dokumente
class Dokumente(Seite):
    def __init__(self, main):
        super().__init__(main, "dokumente", "Dokumente", "Alle Belege, Fotos und Unterlagen. Doppelklick öffnet die Datei.")
        self.such = QLineEdit()
        self.such.setPlaceholderText("Suchen …")
        self.such.setMinimumWidth(260)
        icons.search_icon(self.such)
        self.such.textChanged.connect(lambda _: self.refresh())
        self.kopf.addWidget(self.such)
        self.l = Liste(main.config, "dokumente", [("name", "Datei", 300), ("zu", "Gehört zu", 340), ("datum", "Hinzugefügt", 120)], self.menue, dehnen="zu")
        self.l.setIconSize(QSize(30, 30))
        self.l.sortiere("datum")
        self.l.geoeffnet.connect(self.oeffnen)
        self.v.addWidget(self.l, 1)

    def refresh(self):
        t = self.such.text().strip().lower()
        out = []
        for r in self.db.all("""SELECT d.*, b.text btext, b.datum bdatum, s.arbeit, f.name fz FROM dateien d LEFT JOIN buchungen b ON b.id=d.buchung_id
                LEFT JOIN service s ON s.id=d.service_id LEFT JOIN fahrzeuge f ON f.id=COALESCE(d.fahrzeug_id, s.fahrzeug_id)"""):
            zu = f"{r['btext']} ({datum(r['bdatum'])})" if r["buchung_id"] else " – ".join(x for x in (r["fz"], r["arbeit"]) if x)
            if t in (r["name"] + zu).lower():
                out.append((r["id"], dict(name=r["name"], zu=zu, datum=(datum(r["datum"]), r["datum"]))))
        self.l.fuellen(out)
        if "name" in self.l.keys:
            s = self.l.keys.index("name")
            for z in range(min(self.l.rowCount(), 300)):
                it = self.l.item(z, s)
                it.setIcon(vorschau(self.db.datei_pfad(self.db.one("SELECT pfad FROM dateien WHERE id=?", (it.data(Qt.UserRole),))), 30))

    def oeffnen(self, i):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.db.datei_pfad(self.db.one("SELECT pfad FROM dateien WHERE id=?", (i,))))))

    def menue(self, m, ids):
        m.addAction("Öffnen", lambda: [self.oeffnen(i) for i in ids[:10]])
        b = self.db.wert("SELECT buchung_id FROM dateien WHERE id=?", (ids[0],))
        if len(ids) == 1 and b:
            m.addAction("Zugehörige Buchung öffnen …", lambda: self.main.buchung_oeffnen(b))
        m.addAction("Löschen …", lambda: self._weg(ids))

    def _weg(self, ids):
        if fragen(self, "Dateien löschen", f"{len(ids)} Datei(en) endgültig löschen? Die Buchungen bleiben erhalten."):
            for i in ids:
                self.db.datei_loeschen(i)
            self.main.geaendert()


__all__ = ["Uebersicht", "Buchungen", "Einkommen", "Fixkosten", "Vermoegen", "Sparen", "Dokumente"]
