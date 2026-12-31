"""Bereiche rund ums Geld: Übersicht, Buchungen, Einkommen, Fixkosten, Vermögen, Sparen & Budgets, Dokumente."""
from datetime import date

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QComboBox, QGridLayout, QHBoxLayout, QLineEdit, QMenu, QPushButton, QSplitter, QTabWidget, QVBoxLayout, QWidget)

from . import dialoge as D
from . import dialoge_fahrzeug as DF
from . import dialoge_geld as DG
from . import handy, icons
from . import rechnen as R
from . import theme as T
from .ansicht import Ansicht, AnsichtDialog
from .core import ARTEN, STRG, MONATE, WERTARTEN, datum, euro, monate_dazu, zahl
from .linien import Linien
from .widgets import (BLAU, DUNKEL, GRAU, GRUEN, ROT, Diagramm, Fortschritt, Kennzahl, Liste, OrdnenDialog, Seite, euro_kurz,
                      fragen, jahresdiagramm, karte, knopf, label, leeren, liste_aus, neu_knopf, rollflaeche, vorschau)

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
           ("verlauf", "Verlauf im Jahr"), ("vermoegen", "Vermögen"), ("fahrzeuge", "Fahrzeuge"),
           ("ziele", "Sparziele")]
ZEIT = [("1 Monat", "1"), ("3 Monate", "3"), ("Seit Jahresbeginn", "j"), ("1 Jahr", "12"), ("Alles", "a")]


def zeit_von(db, k):
    """Beginn des gewählten Zeitraums; nie vor dem ersten bekannten Tag."""
    h = date.today().isoformat()
    b = R.beginn(db) or h
    return max(b, {"j": h[:4] + "-01-01", "a": b}.get(k) or monate_dazu(h, -int(k)))


def zeitwahl(config, name, fn, standard="12"):
    c = QComboBox()
    for t, k in ZEIT:
        c.addItem(t, k)
    c.setCurrentIndex(max(0, c.findData(config.get(name, standard))))
    c.currentIndexChanged.connect(lambda _: (config.set(name, c.currentData()), fn()))
    return c


def veraenderung(a, b, einzahlung=None):
    """„+120,00 € (+3,1 %)“; Prozent nur bei positivem Ausgangswert"""
    return euro(b - a, True) + (f" ({'+' if b >= a else ''}{zahl(100 * (b - a) / a, 1)} %)" if a > 0 else "")


class Uebersicht(Seite):
    def __init__(self, main):
        super().__init__(main, "uebersicht", "Übersicht")
        self.monat = monatswahl()
        self.monat.setCurrentIndex(date.today().month)
        self.monat.currentIndexChanged.connect(lambda _: self.refresh())
        self.kopf.addWidget(self.monat)
        self.kopf.addWidget(knopf("Jahresrückblick", self.rueckblick, "kalender"))
        self.kopf.addWidget(knopf("Anpassen", self.anpassen, "einstellungen"))
        self.inhalt = QWidget()
        self.g = QGridLayout(self.inhalt)
        self.g.setContentsMargins(0, 0, 8, 0)
        self.g.setSpacing(10)
        self.v.addWidget(rollflaeche(self.inhalt), 1)

    def rueckblick(self):
        from .rueckblick import RueckblickDialog
        RueckblickDialog(self.main, self.main.jahr() or date.today().year).exec()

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
                             ("Übrig", d["uebrig"], euro_text(d["uebrig"]), f"{euro(d['erspart'])} aus Erspartem bezahlt" if d["erspart"] else "Einnahmen − Ausgaben − Gespart")):
            k = Kennzahl(t)
            k.setzen(euro(c), f, sub or " ")
            h.addWidget(k)
        return w

    def _todo(self, j, m):
        f, v = karte("Was ist noch zu tun?")
        h = R.hinweise(self.db, termine=not self.main.nur_plan())
        n = len(handy.neue(self.main.config))
        if n:
            h.insert(0, (BLAU, f"{n} neue{'s Foto' if n == 1 else ' Fotos und Dokumente'} vom Handy zuordnen", ("handy", None)))
        for x in handy.auszuege(self.main.config):
            h.insert(0, (BLAU, f"Kontoauszug übernehmen: {x.name}", ("auszug", str(x))))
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
        h = QHBoxLayout()
        h.addWidget(label(euro(x["gesamt"]), "kpiValue"))
        h.addStretch()
        h.addWidget(zeitwahl(self.main.config, "zeit_uebersicht", self.refresh))
        v.addLayout(h)
        vl = R.verlauf(self.db, zeit_von(self.db, self.main.config.get("zeit_uebersicht", "12")))
        a, b = vl["gesamt"][0], vl["gesamt"][-1]
        v.addWidget(label(f"{veraenderung(a, b)} seit {datum(vl['tage'][0])}", farbe=euro_text(b - a)))
        d = Linien(130)
        d.setzen([dict(key="g", name="Gesamt", farbe=T.BASE, punkte=list(zip(vl["tage"], vl["gesamt"])), breit=True, flaeche=True)], euro_kurz)
        d.linie_geklickt.connect(lambda *_: self.main.go("vermoegen"))
        v.addWidget(d)
        teile = [f"{t} {euro(x[k])}" for t, k in (("Konten", "konten"), ("Wertpapiere", "papiere"), ("Andere Werte", "sonst"), ("Schulden", "schulden")) if x[k]]
        v.addWidget(label(" · ".join(teile), "hint", True))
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
        self.kat, self.fz, self.stich = QComboBox(), QComboBox(), QComboBox()
        self.such = QLineEdit()
        self.such.setPlaceholderText("Suchen …")
        icons.search_icon(self.such)
        for w, s in ((self.monat, 1), (self.kat, 2), (self.fz, 1), (self.stich, 1), (self.such, 2)):
            h.addWidget(w, s)
        self.v.addLayout(h)
        self.l = Liste(main.config, "buchungen", [("datum", "Datum", 105), ("text", "Bezeichnung", 260), ("kat", "Kategorie", 190), ("fz", "Fahrzeug", 110),
                                                  ("konto", "Konto", 120), ("betrag", "Betrag", 110), ("anteil", "Mein Anteil", 100), ("art", "Art", 100),
                                                  ("km", "km-Stand", 90), ("stich", "Stichwörter", 140), ("notiz", "Notiz", 180), ("belege", "Belege", 70)],
                       self.menue, versteckt=("konto", "anteil", "art", "km", "stich", "notiz"))
        self.l.sortiere("datum")
        self.l.geoeffnet.connect(main.buchung_oeffnen)
        self.v.addWidget(self.l, 1)
        self.summe = label("", "sumLabel")
        self.summe.setAlignment(Qt.AlignRight)
        self.v.addWidget(self.summe)
        for c in (self.monat, self.kat, self.fz, self.stich):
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
        wert = self.stich.currentData()
        self.stich.blockSignals(True)
        self.stich.clear()
        self.stich.addItem("Alle Stichwörter", None)
        for x in D.alle_stichworte(self.db):
            self.stich.addItem(x, x)
        self.stich.setCurrentIndex(max(0, self.stich.findData(wert)))
        self.stich.blockSignals(False)
        self.stich.setVisible(self.stich.count() > 1)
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
        if self.stich.currentData():
            wo.append("', ' || b.stichworte || ',' LIKE ?")
            a.append(f"%, {self.stich.currentData()},%")
        t = self.such.text().strip()
        if t:
            wo.append("(b.text LIKE ? OR b.notiz LIKE ? OR k.name LIKE ? OR b.stichworte LIKE ?)")
            a += [f"%{t}%"] * 4
        rows = self.db.all(f"""SELECT b.*, k.name kat, k.symbol, k.farbe, f.name fz, f.einheit, o.name konto, z.name zielkonto, s.name sparziel, g.name gruppe, w.name papier,
            (SELECT COUNT(*) FROM dateien d WHERE d.buchung_id=b.id) belege FROM buchungen b LEFT JOIN kategorien k ON k.id=b.kategorie_id
            LEFT JOIN fahrzeuge f ON f.id=b.fahrzeug_id LEFT JOIN konten o ON o.id=b.konto_id LEFT JOIN konten z ON z.id=b.ziel_konto_id
            LEFT JOIN sparziele s ON s.id=b.sparziel_id LEFT JOIN gruppen g ON g.id=b.gruppe_id LEFT JOIN werte w ON w.id=b.wert_id WHERE {' AND '.join(wo)}""", a)
        out, sm = [], dict.fromkeys(ARTEN, 0)
        for r in rows:
            mein = r["anteil"] if r["anteil"] is not None else r["betrag"]
            sm[r["art"]] += mein
            c = r["betrag"] if r["art"] == "einnahme" else -r["betrag"]
            sym, farb = (r["symbol"], r["farbe"]) if r["kat"] else D.ART_SYMBOL[r["art"]]
            konto = " → ".join(x for x in (r["konto"], r["zielkonto"]) if x)
            out.append((r["id"], dict(
                datum=(datum(r["datum"]), r["datum"] or ""), text=r["text"], fz=r["fz"] or r["gruppe"], konto=konto, stich=r["stichworte"], notiz=r["notiz"], art=ARTEN[r["art"]],
                kat=(r["kat"] or r["sparziel"] or r["papier"] or (ARTEN[r["art"]] if r["art"] in ("sparen", "umbuchung") else "ohne Kategorie"),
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


# ---------------------------------------------------------------- Bausteine für Bereiche mit Reitern
class MitReitern(Seite):
    """Bereich mit Reitern. reiter(name) liefert das Layout eines neuen Reiters."""

    def __init__(self, *a):
        super().__init__(*a)
        self.t = QTabWidget()

    def reiter(self, name):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 12, 0, 0)
        v.setSpacing(10)
        self.t.addTab(w, name.replace("&", "&&"))
        return v


def kennzahlen(v, namen):
    h, k = QHBoxLayout(), [Kennzahl(n) for n in namen]
    for x in k:
        h.addWidget(x)
    v.addLayout(h)
    return k


def regelmaessig(db):
    """Summen pro Monat: dict(ausgabe, sparen, einnahme); nur eigener Anteil, nur Laufendes"""
    s = dict(ausgabe=0, sparen=0, einnahme=0)
    for x in db.all("SELECT * FROM fixkosten"):
        if R.fix_aktiv(x):
            s[x["art"]] += R.pro_monat(x)
    return s


class FixListe(Liste):
    """Liste regelmäßiger Einträge einer Art, mit Menü zum Ändern, Pausieren und Löschen."""

    def __init__(self, seite, art):
        self.seite, self.main, self.db, self.art = seite, seite.main, seite.db, art
        zweit = {"ausgabe": ("kat", "Kategorie", 180), "sparen": ("kat", "Wohin", 210), "einnahme": ("kat", "Kategorie", 180)}[art]
        sp = [("name", "Name", 165), zweit, ("betrag", "Betrag", 90), ("wie", "Wie oft", 115), ("monat", "Mein Teil/Monat" if art == "ausgabe" else "Pro Monat", 125),
              ("naechste", "Nächstes Mal", 112), ("konto", "Konto", 120)]
        if art == "ausgabe":
            sp += [("mit", "Zahlt mit", 105), ("fz", "Fahrzeug", 105), ("preis", "Preisänderung", 160)]
        sp += [("ende", "Endet", 100), ("notiz", "Notiz", 180)]
        super().__init__(seite.main.config, {"ausgabe": "fixkosten", "sparen": "sparraten", "einnahme": "einkommen_fix"}[art], sp, self._menue,
                         versteckt=("ende", "notiz") + (("konto", "fz") if art == "ausgabe" else ()))
        self.sortiere("naechste", False)
        self.geoeffnet.connect(lambda i: self.main.dialog(DG.FixDialog(self.seite, self.db, i)))

    def laden(self):
        out, heute = [], date.today().isoformat()
        plan = self.main.nur_plan()
        for x in self.db.all("""SELECT x.*, k.name kat, k.symbol, k.farbe, f.name fz, g.name gruppe, o.name konto, z.name zk, z.symbol zks, z.farbe zkf, s.name zs, s.symbol zss,
                s.farbe zsf, w.name zw, w.symbol zws, w.farbe zwf, (SELECT GROUP_CONCAT(p.name, ', ') FROM fix_mitzahler m JOIN personen p ON p.id=m.person_id WHERE m.fixkosten_id=x.id) mit
                FROM fixkosten x LEFT JOIN kategorien k ON k.id=x.kategorie_id LEFT JOIN fahrzeuge f ON f.id=x.fahrzeug_id LEFT JOIN gruppen g ON g.id=x.gruppe_id
                LEFT JOIN konten o ON o.id=x.konto_id LEFT JOIN konten z ON z.id=x.ziel_konto_id LEFT JOIN sparziele s ON s.id=x.sparziel_id LEFT JOIN werte w ON w.id=x.wert_id
                WHERE x.art=?""", (self.art,)):
            pm, an = R.pro_monat(x), R.fix_aktiv(x)
            if self.art == "sparen":
                n, sym, farb = next(((x[a], x[b], x[c]) for a, b, c in (("zw", "zws", "zwf"), ("zs", "zss", "zsf"), ("zk", "zks", "zkf")) if x[a]), ("noch kein Ziel gewählt", "ziel", GRAU))
            else:
                n, sym, farb = x["kat"] or "ohne Kategorie", x["symbol"] or "tag", x["farbe"]
            v = R.preisverlauf(self.db, x["id"])
            letzte = v[-1] if len(v) > 1 else None
            stand = "" if an else "  (pausiert)" if x["pause"] else "  (beendet)"
            termin = x["naechste"]
            while plan and termin < heute:      # nur Monatsplan: der nächste Termin läuft einfach weiter
                termin = R.naechster_termin(x, termin)
            out.append((x["id"], dict(
                name=(x["name"] + stand, x["name"].lower(), None if an else GRAU), kat=(n, n.lower(), farb, sym or "tag"), betrag=(euro(x["betrag"]), x["betrag"]),
                wie=(R.rhythmus_text(x["rhythmus"], x["einheit"]), f"{1000 - R.mal_im_jahr(x):010.4f}"), monat=(euro(pm), pm), konto=x["konto"], mit=x["mit"], fz=x["fz"] or x["gruppe"],
                preis=(f"{euro(letzte[2], True)} seit {letzte[0][5:7]}/{letzte[0][:4]}", letzte[2], ROT if letzte[2] > 0 else GRUEN) if letzte else ("", 0),
                ende=(datum(x["ende"], ""), x["ende"] or ""), notiz=x["notiz"],
                naechste=((datum(termin) if an else "") + (" ⟳" if x["auto"] and an and not plan else ""), termin, ROT if an and not plan and termin <= heute else None))))
        self.fuellen(out)

    def _menue(self, m, ids):
        if len(ids) == 1:
            m.addAction("Bearbeiten …", lambda: self.geoeffnet.emit(ids[0]))
        p = [self.db.wert("SELECT pause FROM fixkosten WHERE id=?", (i,)) for i in ids]
        m.addAction("Weiterlaufen lassen" if all(p) else "Pausieren", lambda: self._pause(ids, not all(p)))
        m.addAction("Löschen …", lambda: self._weg(ids))

    def _pause(self, ids, an):
        with self.db.con:
            for i in ids:
                w = dict(pause=int(an))
                f = self.db.one("SELECT * FROM fixkosten WHERE id=?", (i,))
                if not an:                      # Termine aus der Pause nicht nachträglich fällig stellen
                    d = f["naechste"]
                    while d < date.today().isoformat():
                        d = R.naechster_termin(f, d)
                    w["naechste"] = d
                self.db._save("fixkosten", w, i)
        self.main.geaendert()

    def _weg(self, ids):
        if fragen(self, "Löschen", f"{len(ids)} Eintrag/Einträge löschen?\n\nBereits gebuchte Zahlungen bleiben erhalten. Soll nur nichts mehr kommen, kannst du "
                  "stattdessen pausieren oder ein Ende eintragen."):
            self.db.run(f"DELETE FROM fixkosten WHERE id IN ({','.join('?' * len(ids))})", ids)
            self.main.geaendert()


def faellig_knopf(seite, art):
    b = knopf("", lambda: seite.main.go(("faellig", None)), "haken")

    def zeigen():
        n = len(R.faellige(seite.db))
        b.setVisible(not seite.main.nur_plan())
        b.setText(f" {n} fällige bestätigen" if n else " Nichts fällig")
        b.setEnabled(bool(n))
    return b, zeigen


# ---------------------------------------------------------------- Einkommen
class Einkommen(MitReitern):
    def __init__(self, main):
        super().__init__(main, "einkommen", "Einkommen", "Wie sich Gehalt und andere Einnahmen entwickeln.")
        self.kopf.addWidget(knopf("Gehaltsliste", lambda: main.dialog(DG.GehaltDialog(self, self.db)), "tabelle", tip="Alle Gehälter in einer Tabelle wie in Excel eintragen"))
        self.kopf.addWidget(neu_knopf([("Einnahme", "einnahmen", lambda: main.neue_buchung("einnahme")),
                                       ("Regelmäßiges Einkommen", "wiederholen", lambda: main.dialog(DG.FixDialog(self, self.db, art="einnahme"))),
                                       ("Grundgehalt ab Datum", "gehalt", lambda: main.dialog(DG.GrundgehaltDialog(self, self.db)))]))
        self.v.addWidget(self.t, 1)
        v = self.reiter("Entwicklung")
        self.k = kennzahlen(v, ("Einnahmen", "Ø pro Monat", "Zum Vorjahr", "Letztes Gehalt", "Abzüge"))
        f, w = karte("Im Vergleich")
        self.d = Diagramm(230)
        w.addWidget(self.d)
        v.addWidget(f)
        self.l = Liste(main.config, "einkommen", [("datum", "Datum", 110), ("text", "Bezeichnung", 230), ("kat", "Kategorie", 180), ("brutto", "Brutto", 110),
                                                  ("betrag", "Netto", 110), ("abzug", "Abzüge", 90), ("vor", "Zum vorigen Gehalt", 150), ("notiz", "Notiz", 180)],
                       main.buchung_menue, versteckt=("notiz",))
        self.l.sortiere("datum")
        self.l.geoeffnet.connect(main.buchung_oeffnen)
        v.addWidget(self.l, 1)
        v = self.reiter("Regelmäßig")
        v.addWidget(label("Dein laufendes Gehalt und andere fixe Einnahmen. Daraus rechnet Monetly, was nach Fixkosten und Sparraten bleibt.", "hint", True))
        self.fix = FixListe(self, "einnahme")
        v.addWidget(self.fix, 1)
        v = self.reiter("Grundgehalt")
        f, w = karte("Brutto und Netto pro Monat")
        self.g = Linien(220)
        w.addWidget(self.g)
        v.addWidget(f)
        self.lg = Liste(main.config, "grundgehalt", [("ab", "Gilt ab", 120), ("brutto", "Brutto", 130), ("netto", "Netto", 130), ("plus", "Erhöhung brutto", 190), ("notiz", "Notiz", 300)],
                        self._gmenue, dehnen="notiz")
        self.lg.sortiere("ab")
        self.lg.geoeffnet.connect(lambda i: main.dialog(DG.GrundgehaltDialog(self, self.db, self.ab[i])))
        v.addWidget(self.lg, 1)

    def _gmenue(self, m, ids):
        if len(ids) == 1:
            m.addAction("Bearbeiten …", lambda: self.lg.geoeffnet.emit(ids[0]))
        m.addAction("Löschen …", lambda: self._gweg(ids))

    def _gweg(self, ids):
        if fragen(self, "Löschen", f"{len(ids)} Eintrag/Einträge löschen?"):
            for i in ids:
                self.db.run("DELETE FROM grundgehalt WHERE ab=?", (self.ab[i],))
            self.main.geaendert()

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
        letztes, out, gehalt, sb, sn, extra = None, [], None, 0, 0, [0] * 12
        for x in r:
            normal = x["kat"] == "Gehalt" and not x["sonder"]
            v = letztes if normal else None
            if normal:
                gehalt, letztes = (x, v), x["betrag"]
            if (x["datum"] or "").startswith(str(j)):
                if x["brutto"]:
                    sb, sn = sb + x["brutto"], sn + x["betrag"]
                if x["sonder"]:
                    extra[int(x["datum"][5:7]) - 1] += x["betrag"]
            if self.main.jahr() and not (x["datum"] or "").startswith(str(j)):
                continue
            diff = x["betrag"] - v if v is not None else None
            ab = 100 * (x["brutto"] - x["betrag"]) / x["brutto"] if x["brutto"] else None
            out.append((x["id"], dict(datum=(datum(x["datum"]), x["datum"] or ""), text=x["text"] + ("  (Sonderzahlung)" if x["sonder"] and x["kat"] != "Sonderzahlung" else ""), betrag=(euro(x["betrag"]), x["betrag"], GRUEN),
                                      kat=(x["kat"] or "ohne Kategorie", (x["kat"] or "").lower(), x["farbe"], x["symbol"] or "geld"), notiz=x["notiz"],
                                      brutto=(euro(x["brutto"]) if x["brutto"] else "", x["brutto"] or 0), abzug=(f"{zahl(ab, 1)} %" if ab is not None else "", ab or 0),
                                      vor=(euro(diff, True) if diff else "", diff or 0, euro_text(diff or 0)))))
        self.l.fuellen(out)
        if gehalt:
            x, v = gehalt
            self.k[3].setzen(euro(x["betrag"]), sub=f"{euro(x['betrag'] - v, True)} zum vorigen" if v is not None and v != x["betrag"] else datum(x["datum"]))
        else:
            self.k[3].setzen("–")
        self.k[4].setzen(f"{zahl(100 * (sb - sn) / sb, 1)} %" if sb else "–", sub=f"{euro(sb - sn)} von {euro(sb)} brutto" if sb else "Brutto ist freiwillig", titel=f"Abzüge {j}")
        reihen = [(str(j), GRUEN, a, "balken")] + ([("davon Sonderzahlungen", "#86c79b", extra, "balken")] if any(extra) else [])
        if any(b):
            reihen.insert(0, (str(j - 1), "#9ca3af", b, "balken"))
        jahresdiagramm(self.d, reihen)
        self.fix.laden()
        g = self.db.all("SELECT * FROM grundgehalt ORDER BY ab")
        self.ab, out, vor, linien = {}, [], None, {"brutto": [], "netto": []}
        for i, x in enumerate(g, 1):
            self.ab[i] = x["ab"]
            d = x["brutto"] - vor if x["brutto"] and vor else None
            out.append((i, dict(ab=(datum(x["ab"]), x["ab"]), brutto=(euro(x["brutto"]) if x["brutto"] else "–", x["brutto"] or 0), netto=(euro(x["netto"]) if x["netto"] else "–", x["netto"] or 0),
                                plus=(f"{euro(d, True)} ({zahl(100 * d / vor, 1)} %)" if d else "", d or 0, euro_text(d or 0)), notiz=x["notiz"])))
            for k in linien:                    # Treppe: der alte Wert gilt bis zum Tag davor
                if x[k]:
                    if linien[k]:
                        linien[k].append((x["ab"], linien[k][-1][1]))
                    linien[k].append((x["ab"], x[k]))
            vor = x["brutto"] or vor
        self.lg.fuellen(out)
        h = date.today().isoformat()
        for k in linien.values():
            if k and k[-1][0] < h:
                k.append((h, k[-1][1]))
        self.g.setzen([dict(key="b", name="Brutto", farbe="#9ca3af", punkte=linien["brutto"], breit=True), dict(key="n", name="Netto", farbe=GRUEN, punkte=linien["netto"], breit=True)],
                      euro_kurz, leer="Trage dein Grundgehalt mit Datum ein (+ Neu), dann siehst du hier die Entwicklung.")


# ---------------------------------------------------------------- Fixkosten
class Fixkosten(MitReitern):
    def __init__(self, main):
        super().__init__(main, "fixkosten", "Fixkosten", "Alles, was regelmäßig abgeht. Fällige Zahlungen bestätigst du gesammelt.")
        self.b_faellig, self._faellig = faellig_knopf(self, "ausgabe")
        self.kopf.addWidget(self.b_faellig)
        self.kopf.addWidget(neu_knopf([("Fixkosten", "wiederholen", lambda: main.dialog(DG.FixDialog(self, self.db)))]))
        self.v.addWidget(self.t, 1)
        v = self.reiter("Fixkosten")
        self.k = kennzahlen(v, ("Pro Monat", "Pro Jahr", "Bleibt nach Fixkosten"))
        self.bleibt = label("", "infoText", True)
        v.addWidget(self.bleibt)
        self.l = FixListe(self, "ausgabe")
        v.addWidget(self.l, 1)
        v = self.reiter("Mitzahler")
        v.addWidget(label("Wer bei deinen Kosten mitzahlt und was noch offen ist. Eintragen kannst du das bei jedem Fixposten und bei jeder Ausgabe unter „Wer zahlt mit?“.", "hint", True))
        self.lp = Liste(main.config, "mitzahler", [("name", "Name", 220), ("monat", "Pro Monat", 120), ("offen", "Offen", 130), ("seit", "Seit", 130), ("gezahlt", "Bisher bezahlt", 140),
                                                   ("wofuer", "Wofür", 300)], self._pmenue, dehnen="wofuer")
        self.lp.sortiere("offen")
        self.lp.geoeffnet.connect(lambda i: main.dialog(DG.ZahlungDialog(self, self.db, i)))
        v.addWidget(self.lp, 1)
        h = QHBoxLayout()
        self.b_zahl = knopf("Zahlung eintragen …", lambda: self.lp.auswahl() and self.lp.geoeffnet.emit(self.lp.auswahl()[0]), "einnahmen")
        h.addWidget(self.b_zahl)
        h.addStretch()
        v.addLayout(h)
        self.lp.itemSelectionChanged.connect(lambda: self.b_zahl.setEnabled(len(self.lp.auswahl()) == 1))
        v = self.reiter("Kontenplan")
        v.addWidget(label("So viel muss pro Monat im Schnitt auf jedem Konto liegen, damit alles gedeckt ist (volle Beträge, samt Sparraten).", "hint", True))
        w = QWidget()
        self.g = QGridLayout(w)
        self.g.setContentsMargins(0, 0, 8, 0)
        self.g.setSpacing(10)
        v.addWidget(rollflaeche(w), 1)

    def refresh(self):
        self._faellig()
        self.l.laden()
        s = regelmaessig(self.db)
        self.k[0].setzen(euro(s["ausgabe"]), ROT, "dein Anteil, Jahreszahlungen umgerechnet")
        self.k[1].setzen(euro(s["ausgabe"] * 12), ROT)
        rest = s["einnahme"] - s["ausgabe"]
        self.k[2].setzen(euro(rest) if s["einnahme"] else "–", euro_text(rest) if s["einnahme"] else DUNKEL, "pro Monat" if s["einnahme"] else "Gehalt unter Einkommen → Regelmäßig anlegen")
        self.bleibt.setText(f"Nach Fixkosten und Sparraten ({euro(s['sparen'])}) bleiben <b>{euro(rest - s['sparen'])}</b> pro Monat.")
        self.bleibt.setVisible(bool(s["einnahme"] and s["sparen"]))
        out = []
        for p in R.personen_stand(self.db):
            wf = [r["name"] for r in self.db.all("SELECT f.name FROM fix_mitzahler m JOIN fixkosten f ON f.id=m.fixkosten_id WHERE m.person_id=?", (p["id"],))]
            o = p["offen"]
            out.append((p["id"], dict(name=p["name"], monat=(euro(p["monat"]) if p["monat"] else "", p["monat"]), gezahlt=(euro(p["gezahlt"]), p["gezahlt"]), wofuer=", ".join(wf),
                                      offen=(euro(o) if o >= 0 else f"{euro(-o)} Guthaben", o, ROT if o > 0 else GRUEN), seit=(datum(p["seit"], "") if o > 0 else "", p["seit"] or ""))))
        self.lp.fuellen(out)
        self.b_zahl.setEnabled(len(self.lp.auswahl()) == 1)
        leeren(self.g)
        plan = R.kontenplan(self.db)
        for i, (k, summe, posten) in enumerate(plan):
            f, v = karte(k["name"] if k else "Ohne Konto", k["symbol"] if k else "bank")
            v.addWidget(label(euro(summe), "kpiValue"))
            for n, art, c in posten:
                v.addWidget(Fortschritt(n + ("  (Sparrate)" if art == "sparen" else ""), euro(c), c / max(posten[0][2], 1), VIOLETT if art == "sparen" else (k["farbe"] if k else GRAU)))
            self.g.addWidget(f, i // 2, i % 2, Qt.AlignTop)
        if not plan:
            self.g.addWidget(label("Noch nichts da. Wähle bei Fixkosten und Sparraten ein Konto.", "hint"), 0, 0)
        for z in range(self.g.rowCount() + 1):
            self.g.setRowStretch(z, 0)
        self.g.setRowStretch(len(plan) // 2 + 1, 1)
        self.g.setColumnStretch(0, 1)
        self.g.setColumnStretch(1, 1)

    def _pmenue(self, m, ids):
        if len(ids) == 1:
            m.addAction("Zahlung eintragen …", lambda: self.lp.geoeffnet.emit(ids[0]))
            m.addAction("Umbenennen …", lambda: self._pname(ids[0]))
            if not self.db.wert("SELECT (SELECT COUNT(*) FROM fix_mitzahler WHERE person_id=:p)+(SELECT COUNT(*) FROM mitzahler WHERE person_id=:p)+"
                                "(SELECT COUNT(*) FROM zahlungen WHERE person_id=:p)", dict(p=ids[0])):
                m.addAction("Entfernen", lambda: (self.db.run("DELETE FROM personen WHERE id=?", (ids[0],)), self.main.geaendert()))

    def _pname(self, i):
        d = D.Dlg(self, "Umbenennen", "stift")
        e = QLineEdit(self.db.wert("SELECT name FROM personen WHERE id=?", (i,)))
        d.form.addRow("Name", e)
        d.speichern = lambda: "Bitte einen Namen eingeben." if not e.text().strip() else "Diesen Namen gibt es schon." if self.db.one(
            "SELECT 1 FROM personen WHERE name=? COLLATE NOCASE AND id<>?", (e.text().strip(), i)) else None
        d.fertig()
        if d.exec():
            self.db.save("personen", dict(name=e.text().strip()), i)
            self.main.geaendert()


# ---------------------------------------------------------------- Vermögen
class Vermoegen(Seite):
    """Zeilen-ids: Werte positiv, Konten negativ, Fahrzeuge ab AUTO. Klick auf eine Zeile oder Linie hebt sie im Diagramm hervor."""

    def __init__(self, main):
        super().__init__(main, "vermoegen", "Vermögen", "Konten, Aktien, ETFs und andere Werte, abzüglich Schulden.")
        self.b_kurse = knopf("Kurse aktualisieren", lambda: main.kurse_laden(True), "wiederholen")
        self.kopf.addWidget(self.b_kurse)
        self.kopf.addWidget(neu_knopf([("Konto oder Sparkonto", "bank", lambda: main.dialog(DG.KontoDialog(self, self.db)))] + [
            (t, s, lambda a=a: self._wert(DG.WertDialog(self, self.db, a))) for a, (t, s, _f, _k) in WERTARTEN.items()]))
        self.k = kennzahlen(self.v, ("Gesamtvermögen", "Konten", "Wertpapiere", "Schulden"))
        f, v = karte()
        h = QHBoxLayout()
        self.l_titel = label("VERLAUF", "cardTitle")
        h.addWidget(self.l_titel)
        h.addStretch()
        self.modus = QComboBox()
        for t, k in (("Automatisch", None), ("in Euro", "e"), ("Kursentwicklung in %", "p")):
            self.modus.addItem(t, k)
        self.modus.setToolTip("Automatisch: Euro, beim Vergleich mehrerer Wertpapiere Prozent")
        self.modus.currentIndexChanged.connect(lambda _: self._diagramm())
        h.addWidget(self.modus)
        self.zeit = zeitwahl(main.config, "zeit_vermoegen", self.refresh)
        h.addWidget(self.zeit)
        v.addLayout(h)
        self.d = Linien(215)
        self.d.linie_geklickt.connect(self._linie)
        v.addWidget(self.d)
        self.info = label("", "infoText", True)
        v.addWidget(self.info)
        self.v.addWidget(f)
        self.l = Liste(main.config, "vermoegen", [("name", "Name", 230), ("art", "Art", 150), ("menge", "Stück", 90), ("kurs", "Kurs", 100), ("wert", "Wert", 115),
                                                  ("gewinn", "Gewinn/Verlust", 170), ("div", "Dividenden", 100), ("spar", "Sparrate", 130), ("stand", "Stand", 130), ("teil", "Anteil", 75), ("isin", "ISIN", 130),
                                                  ("kuerzel", "Kürzel", 90), ("notiz", "Notiz", 160)], self.menue, dehnen="name", versteckt=("div", "isin", "kuerzel", "notiz"))
        self.l.sortiere("wert")
        self.l.geoeffnet.connect(self._auf)
        self.l.itemSelectionChanged.connect(lambda: self.l._baut or self._diagramm())
        self.v.addWidget(self.l, 1)
        self.v.addWidget(label(f"Zeile anklicken hebt sie im Verlauf hervor, mit {STRG} vergleichst du mehrere. Kurse: Yahoo Finance (ohne Gewähr, teils verzögert), Währungen: frankfurter.dev.",
                               "hint", True))
        self.vl = None

    def _wert(self, d):
        if self.main.dialog(d):
            self.main.kurse_laden(True)

    AUTO = 10_000_000

    def _auf(self, i):
        if i > self.AUTO:
            return self.main.dialog(DF.WertDialog(self, self.db, i - self.AUTO))
        self._wert(DG.WertDialog(self, self.db, id_=i)) if i > 0 else self.main.dialog(DG.KontoDialog(self, self.db, -i))

    # ------------------------------------------------------------ Verlauf
    @staticmethod
    def _key(i):
        return f"f{i - Vermoegen.AUTO}" if i > Vermoegen.AUTO else f"w{i}" if i > 0 else f"k{-i}"

    def _linie(self, key, dazu):
        i = int(key[1:]) * (-1 if key[0] == "k" else 1) + (self.AUTO if key[0] == "f" else 0) if key and key[0] in "wkf" and key[1:].isdigit() else None
        an = set(self.l.auswahl())
        neu = (an ^ {i} if dazu else {i}) if i is not None else (an if dazu else set())
        self.l._baut = True
        self.l.clearSelection()
        sm = self.l.selectionModel()
        for z in range(self.l.rowCount()):
            if self.l.item(z, 0).data(Qt.UserRole) in neu:
                sm.select(self.l.model().index(z, 0), sm.SelectionFlag.Select | sm.SelectionFlag.Rows)
        self.l._baut = False
        self._diagramm()

    def _diagramm(self):
        vl = self.vl
        if not vl:
            return
        tg, li = vl["tage"], vl["linien"]
        an = [k for k in map(self._key, self.l.auswahl()) if k in li]
        papiere = [k for k in an if li[k]["kurs"]]
        prozent = self.modus.currentData() == "p" or (self.modus.currentData() is None and len(papiere) > 1)
        if prozent and (papiere or not an):
            def reihe(z):                       # reine Kursentwicklung, Einzahlungen verfälschen sie nicht
                return [(t, 100 * (k / z["kurs"][0] - 1)) for t, k in zip(tg, z["kurs"])]
            self.d.setzen([dict(key=k, name=z["name"], farbe=z["farbe"] or BLAU, punkte=reihe(z)) for k, z in li.items() if z["kurs"]],
                          lambda x: f"{'+' if x > 0 else ''}{zahl(x, 1)} %", gewaehlt=papiere, leer="Noch keine Wertpapiere mit Kurs")
            self.l_titel.setText("KURSENTWICKLUNG")
            self.info.setText(" · ".join(f"<b>{li[k]['name']}</b> {'+' if x >= 0 else ''}{zahl(x, 1)} %" for k in papiere for x in [100 * (li[k]["kurs"][-1] / li[k]["kurs"][0] - 1)])
                              or "Zeile anklicken, um ein Wertpapier hervorzuheben.")
            return
        if not an:
            g = vl["gesamt"]
            self.d.setzen([dict(key="g", name="Gesamt", farbe=T.BASE, punkte=list(zip(tg, g)), breit=True, flaeche=True)], euro_kurz)
            self.l_titel.setText("VERLAUF GESAMT")
            self.info.setText(f"<b>{veraenderung(g[0], g[-1])}</b> seit {datum(tg[0])}" + (f": davon Kurse {euro(vl['kursgewinn'], True)}, eingezahlt und ausgegeben {euro(vl['geld'], True)}"
                                                                                           if vl["kursgewinn"] else ""))
            return
        ls = [dict(key=k, name=z["name"], farbe=z["farbe"] or BLAU, punkte=list(zip(tg, z["werte"]))) for k, z in li.items()]
        teile = [f"<b>{li[k]['name']}</b> {euro(li[k]['werte'][-1])}, {veraenderung(li[k]['werte'][0], li[k]['werte'][-1])}" for k in an]
        if len(an) == 1 and papiere:
            z = self.db.one("SELECT * FROM werte WHERE id=?", (int(an[0][1:]),))
            ein = R.eingezahlt(self.db, z, tg)
            if ein[-1]:
                ls = [x for x in ls if x["key"] == an[0]] + [dict(key="ein", name="Eingezahlt", farbe=GRAU, punkte=list(zip(tg, ein)))]
                teile = [f"<b>{z['name']}</b>: eingezahlt {euro(ein[-1])}, heute {euro(li[an[0]]['werte'][-1])}, Gewinn {veraenderung(ein[-1], li[an[0]]['werte'][-1])}"]
                dv = R.dividenden(self.db, z["id"])
                if dv:
                    teile.append(f"dazu {euro(dv)} Dividenden")
                an = an + ["ein"]
        self.d.setzen(ls, euro_kurz, gewaehlt=an)
        self.l_titel.setText("VERLAUF")
        self.info.setText(" · ".join(teile) + f"  <span style='color:{T.c(GRAU)}'>seit {datum(tg[0])}</span>")

    # ------------------------------------------------------------
    def refresh(self):
        x = R.vermoegen(self.db)
        self.vl = R.verlauf(self.db, zeit_von(self.db, self.zeit.currentData()))
        g = self.vl["gesamt"]
        self.k[0].setzen(euro(x["gesamt"]), ROT if x["gesamt"] < 0 else DUNKEL, f"{x['ohne_kurs']} ohne Kurs, nicht mitgezählt" if x["ohne_kurs"] else
                         f"{veraenderung(g[0], g[-1])}, {self.zeit.currentText()}")
        self.k[1].setzen(euro(x["konten"]), BLAU)
        self.k[2].setzen(euro(x["papiere"]), VIOLETT, f"{euro(x['gewinn'], True)} seit Kauf" if x["gewinn"] else "")
        self.k[3].setzen(euro(x["schulden"]), ROT if x["schulden"] else DUNKEL)
        raten = {}
        for f in self.db.all("SELECT * FROM fixkosten WHERE art='sparen'"):
            if R.fix_aktiv(f):
                i = f["wert_id"] or -(f["ziel_konto_id"] or 0)
                raten[i] = raten.get(i, 0) + R.pro_monat(f)

        def rate(i):
            return (f"{euro(raten[i])} / Monat", raten[i]) if i in raten else ("", 0)
        out, brutto = [], max(x["konten"] + x["papiere"] + x["sonst"], 1)
        for k in self.db.all("SELECT * FROM konten WHERE archiv=0"):
            w = R.kontostand(self.db, k["id"])
            out.append((-k["id"], dict(name=k["name"], art=("Sparkonto" if -k["id"] in raten else "Konto", "konto", k["farbe"], k["symbol"] or "bank"),
                                       wert=(euro(w), w, ROT if w < 0 else None), menge=("", 0), kurs=("", 0), gewinn=("", 0), teil=(f"{zahl(100 * w / brutto, 1)} %", w), spar=rate(-k["id"]))))
        for z in self.db.all("SELECT * FROM werte WHERE archiv=0"):
            w = R.wert_von(self.db, z)
            m, ein = R.bestand(self.db, z) if z["menge"] is not None else (None, None)
            s = -1 if z["art"] == "schuld" else 1
            gw = w - ein if w is not None and ein else None
            out.append((z["id"], dict(
                name=z["name"], art=(WERTARTEN[z["art"]][0], WERTARTEN[z["art"]][0].lower(), z["farbe"], z["symbol"]), notiz=z["notiz"], kuerzel=z["kuerzel"], isin=z["isin"], spar=rate(z["id"]),
                menge=(D.stueck_text(round(m, 6)) if m is not None else "", m or 0),
                div=(euro(R.dividenden(self.db, z["id"])), R.dividenden(self.db, z["id"])) if m is not None and R.dividenden(self.db, z["id"]) else ("", 0),
                kurs=(f"{zahl(z['kurs_eur'], 2)} €" if z["kurs_eur"] is not None else "fehlt" if m is not None else "", z["kurs_eur"] or 0),
                wert=(euro(s * w) if w is not None else "–", s * (w or 0), ROT if s < 0 else None),
                gewinn=(f"{euro(gw, True)} ({'+' if gw >= 0 else ''}{zahl(100 * gw / ein, 1)} %)" if gw is not None else "", gw or 0, euro_text(gw or 0)),
                stand=(f"{datum(z['kurs_zeit'][:10])} {z['kurs_zeit'][11:16]}" if z["kurs_zeit"] else "von Hand" if m is not None else "", z["kurs_zeit"] or ""),
                teil=(f"{zahl(100 * w / brutto, 1)} %", w) if w is not None and s > 0 else ("", 0))))
        for z in self.db.all("SELECT * FROM fahrzeuge WHERE archiv=0 AND im_vermoegen=1"):
            w = R.fahrzeug_wert(self.db, z["id"])
            if w:
                out.append((self.AUTO + z["id"], dict(name=z["name"], art=("Fahrzeug", "fahrzeug", z["farbe"], z["symbol"] or "auto"), wert=(euro(w[0]), w[0]), stand=(f"geschätzt {datum(w[1])}", w[1]),
                                                      menge=("", 0), kurs=("", 0), gewinn=("", 0), div=("", 0), spar=("", 0), teil=(f"{zahl(100 * w[0] / brutto, 1)} %", w[0]))))
        self.l.fuellen(out)
        self._diagramm()

    def menue(self, m, ids):
        if len(ids) != 1:
            return
        i = ids[0]
        m.addAction("Bearbeiten …", lambda: self._auf(i))
        if i > self.AUTO:
            m.addAction("Fahrzeug öffnen", lambda: self.main.go(("fahrzeuge", i - self.AUTO)))
            m.addAction("Nicht zum Vermögen zählen", lambda: (self.db.save("fahrzeuge", dict(im_vermoegen=0), i - self.AUTO), self.main.geaendert()))
            return
        if i < 0:
            m.addAction("Kontostand abgleichen …", lambda: self.main.dialog(DG.AbgleichDialog(self, self.db, -i)))
            m.addAction("Aus Erspartem bezahlen …", lambda: self.main.neue_buchung("ausgabe", dict(art="ausgabe", konto_id=-i, erspart=1)))
            m.addAction("Umbuchen …", lambda: self.main.neue_buchung("umbuchung", dict(art="umbuchung", konto_id=-i)))
            m.addAction("Regelmäßig besparen …", lambda: self.main.dialog(DG.FixDialog(self, self.db, art="sparen", vorgabe=dict(ziel_konto_id=-i, name=self._name(i)))))
            return
        if self.db.wert("SELECT menge FROM werte WHERE id=?", (i,)) is not None:
            m.addAction("Dividende eintragen …", lambda: self.main.dialog(DG.DividendeDialog(self, self.db, i)))
            m.addAction("Kauf oder Verkauf eintragen …", lambda: self.main.dialog(DG.NachkaufDialog(self, self.db, i)))
            m.addAction("Regelmäßig besparen …", lambda: self.main.dialog(DG.FixDialog(self, self.db, art="sparen", vorgabe=dict(wert_id=i, name=self._name(i)))))
        m.addAction("Löschen …", lambda: self._weg(i))

    def _name(self, i):
        return self.db.wert(f"SELECT name FROM {'werte' if i > 0 else 'konten'} WHERE id=?", (abs(i),))

    def _weg(self, i):
        n = self.db.wert("SELECT (SELECT COUNT(*) FROM buchungen WHERE wert_id=:i) + (SELECT COUNT(*) FROM fixkosten WHERE wert_id=:i)", dict(i=i))
        if n:                                   # Buchungen hängen daran: nur ausblenden
            if fragen(self, "Ausblenden", f"„{self._name(i)}“ hat {n} Käufe oder Sparraten und wird darum nur ausgeblendet. Es zählt dann nicht mehr zum Vermögen, Sparraten darauf werden "
                      "pausiert.", "Ausblenden"):
                with self.db.con:
                    self.db._save("werte", dict(archiv=1), i)
                    self.db.con.execute("UPDATE fixkosten SET pause=1 WHERE wert_id=?", (i,))
                self.main.geaendert()
        elif fragen(self, "Löschen", f"„{self._name(i)}“ aus dem Vermögen entfernen?"):
            self.db.run("DELETE FROM werte WHERE id=?", (i,))
            self.main.geaendert()


# ---------------------------------------------------------------- Sparen & Budgets
class Sparen(MitReitern):
    def __init__(self, main):
        super().__init__(main, "sparen", "Sparen & Budgets")
        self.b_faellig, self._faellig = faellig_knopf(self, "sparen")
        self.kopf.addWidget(self.b_faellig)
        self.kopf.addWidget(neu_knopf([("Sparrate", "wiederholen", lambda: main.dialog(DG.FixDialog(self, self.db, art="sparen"))),
                                       ("Einmal sparen / Entnahme", "sparschwein", lambda: main.neue_buchung("sparen")),
                                       ("Sparziel", "ziel", lambda: main.dialog(D.ZielDialog(self, self.db)))]))
        self.v.addWidget(self.t, 1)
        v = self.reiter("Sparraten")
        self.k = kennzahlen(v, ("Pro Monat", "Pro Jahr", "Sparquote", "Bleibt nach allem"))
        self.l = FixListe(self, "sparen")
        v.addWidget(self.l, 1)
        self.felder = []
        for n in ("Sparziele", "Budgets"):
            w = QWidget()
            g = QGridLayout(w)
            g.setContentsMargins(0, 12, 8, 0)
            g.setSpacing(10)
            self.t.addTab(rollflaeche(w), n)
            self.felder.append(g)

    def refresh(self):
        self._faellig()
        self.l.laden()
        s = regelmaessig(self.db)
        ein = s["einnahme"]
        self.k[0].setzen(euro(s["sparen"]), VIOLETT, "alle laufenden Sparraten")
        self.k[1].setzen(euro(s["sparen"] * 12), VIOLETT)
        self.k[2].setzen(f"{zahl(100 * s['sparen'] / ein, 1)} %" if ein else "–", sub="vom regelmäßigen Einkommen" if ein else "Gehalt unter Einkommen → Regelmäßig anlegen")
        rest = ein - s["ausgabe"] - s["sparen"]
        self.k[3].setzen(euro(rest) if ein else "–", euro_text(rest) if ein else DUNKEL, "nach Fixkosten und Sparraten")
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
            raten = [q for q in self.db.all("SELECT * FROM fixkosten WHERE sparziel_id=?", (x["id"],)) if R.fix_aktiv(q)]
            pm = sum(R.pro_monat(q) for q in raten)
            if x["ziel"] and s < x["ziel"]:
                t = []
                if x["bis"]:
                    mon = (int(x["bis"][:4]) - date.today().year) * 12 + int(x["bis"][5:7]) - date.today().month
                    t.append(f"Bis {datum(x['bis'])}: {euro((x['ziel'] - s) / max(mon, 1))} pro Monat nötig" if mon > 0 else f"Termin war {datum(x['bis'])}")
                if pm:
                    n = -(-(x["ziel"] - s) // pm)
                    fertig = monate_dazu(date.today().isoformat(), n)
                    t.append(f"Mit {euro(pm)} pro Monat erreicht im {MONATE[int(fertig[5:7]) - 1]} {fertig[:4]}")
                v.addWidget(label(" · ".join(t), "hint", True))
            elif x["ziel"] and raten:
                v.addWidget(label("Ziel erreicht. Die Sparrate läuft noch weiter:", "hint"))
                v.addWidget(knopf("Sparrate umleiten …", lambda i=raten[0]["id"]: self.main.dialog(DG.FixDialog(self, self.db, i)), "tauschen"), 0, Qt.AlignLeft)
            h = QHBoxLayout()
            h.addWidget(knopf("Einzahlen", lambda i=x["id"]: self.main.neue_buchung("sparen", dict(art="sparen", sparziel_id=i, text=f"Sparen {self._n(i)}")), "plus"))
            if not raten:
                h.addWidget(knopf("Sparrate …", lambda i=x["id"]: self.main.dialog(DG.FixDialog(self, self.db, art="sparen", vorgabe=dict(sparziel_id=i, name=self._n(i)))), "wiederholen"))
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
        super().__init__(main, "dokumente", "Dokumente", "Alle Belege, Fotos und Unterlagen. Ein Klick zeigt die Vorschau, Doppelklick zeigt sie groß.")
        self.such = QLineEdit()
        self.such.setPlaceholderText("Suchen …")
        self.such.setMinimumWidth(260)
        icons.search_icon(self.such)
        self.such.textChanged.connect(lambda _: self.refresh())
        self.kopf.addWidget(self.such)
        self.b_vor = knopf("Vorschau", self._umschalten, "anzeigen")
        self.b_vor.setCheckable(True)
        self.b_vor.setChecked(main.config.get("dok_vorschau", True))
        self.kopf.addWidget(self.b_vor)
        self.kopf.addWidget(knopf("Fotos vom Handy", lambda: main.go(("handy", None)), "bild"))
        self.l = Liste(main.config, "dokumente", [("name", "Datei", 300), ("zu", "Gehört zu", 340), ("datum", "Hinzugefügt", 120)], self.menue, dehnen="zu")
        self.l.setIconSize(QSize(30, 30))
        self.l.sortiere("datum")
        self.l.geoeffnet.connect(self.gross)
        self.l.itemSelectionChanged.connect(lambda: self.l._baut or self._zeigen())
        self.a = Ansicht("Datei anklicken für eine Vorschau.\nMit den Pfeiltasten geht es zur nächsten.")
        self.teiler = QSplitter()
        self.teiler.setChildrenCollapsible(False)
        self.teiler.addWidget(self.l)
        self.teiler.addWidget(self.a)
        self.teiler.setSizes([620, 480])
        self.a.layout().setContentsMargins(10, 0, 0, 0)
        self.v.addWidget(self.teiler, 1)
        self._umschalten()

    def _umschalten(self):
        if self.main.config.get("dok_vorschau", True) != self.b_vor.isChecked():
            self.main.config.set("dok_vorschau", self.b_vor.isChecked())
        self.b_vor.setText(" Vorschau ausblenden" if self.b_vor.isChecked() else " Vorschau zeigen")
        self.a.setVisible(self.b_vor.isChecked())
        self._zeigen()

    def _datei(self, i):
        r = self.db.one("SELECT name, pfad FROM dateien WHERE id=?", (i,))
        return (r["name"], self.db.datei_pfad(r)) if r else None

    def _zeigen(self):
        if not self.b_vor.isChecked():
            return self.a.leeren()
        ids = self.l.auswahl()
        d = self._datei(ids[-1]) if ids else None
        self.a.zeigen(d[1], d[0]) if d else self.a.leeren()

    def gross(self, i):
        ids = [self.l.item(z, 0).data(Qt.UserRole) for z in range(self.l.rowCount())]
        AnsichtDialog(self, [self._datei(x) for x in ids], ids.index(i)).exec()

    def refresh(self):
        t = self.such.text().strip().lower()
        out = []
        for r in self.db.all("""SELECT d.*, b.text btext, b.datum bdatum, r.name rep, r.datum rdatum, f.name fz FROM dateien d LEFT JOIN buchungen b ON b.id=d.buchung_id
                LEFT JOIN reparaturen r ON r.id=d.reparatur_id LEFT JOIN fahrzeuge f ON f.id=COALESCE(d.fahrzeug_id, r.fahrzeug_id)"""):
            zu = f"{r['fz']}: {r['rep']} ({datum(r['rdatum'])})" if r["rep"] else f"{r['btext']} ({datum(r['bdatum'])})" if r["buchung_id"] else r["fz"] or ""
            if t in (r["name"] + zu).lower():
                out.append((r["id"], dict(name=r["name"], zu=zu, datum=(datum(r["datum"]), r["datum"]))))
        self.l.fuellen(out)
        if "name" in self.l.keys:
            s = self.l.keys.index("name")
            for z in range(min(self.l.rowCount(), 300)):
                it = self.l.item(z, s)
                it.setIcon(vorschau(self.db.datei_pfad(self.db.one("SELECT pfad FROM dateien WHERE id=?", (it.data(Qt.UserRole),))), 30))
        self._zeigen()

    def oeffnen(self, i):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.db.datei_pfad(self.db.one("SELECT pfad FROM dateien WHERE id=?", (i,))))))

    def menue(self, m, ids):
        if len(ids) == 1:
            m.addAction("Groß ansehen", lambda: self.gross(ids[0]))
        m.addAction("Mit dem üblichen Programm öffnen", lambda: [self.oeffnen(i) for i in ids[:10]])
        r = self.db.one("SELECT buchung_id, reparatur_id FROM dateien WHERE id=?", (ids[0],))
        if len(ids) == 1 and (r["buchung_id"] or r["reparatur_id"]):
            m.addAction("Zugehörigen Eintrag öffnen …", lambda: self.main.go(("reparatur", r["reparatur_id"]) if r["reparatur_id"] else ("buchung", r["buchung_id"])))
        m.addAction("Löschen …", lambda: self._weg(ids))

    def _weg(self, ids):
        if fragen(self, "Dateien löschen", f"{len(ids)} Datei(en) endgültig löschen? Die Buchungen bleiben erhalten."):
            self.a.leeren()
            for i in ids:
                self.db.datei_loeschen(i)
            self.main.geaendert()


__all__ = ["Uebersicht", "Buchungen", "Einkommen", "Fixkosten", "Vermoegen", "Sparen", "Dokumente"]
