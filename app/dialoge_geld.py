"""Eingabefenster für Fixkosten, Sparraten, Einkommen, Konten, Wertpapiere, Mitzahler und den Import der Finanz-Excel."""
from datetime import date

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QTableWidget,
                               QTableWidgetItem, QWidget)

from . import rechnen as R
from .core import MONATE, WERTARTEN, cent_lesen, datum, euro, zahl
from .dialoge import ART_SYMBOL, fahrzeugwahl, notizfeld, stueck_text, text, zuordnung
from .tabelle import Tabelle
from .widgets import (DatumFeld, Dlg, GeldFeld, MitzahlerFeld, RhythmusFeld, SymbolFeld, ZahlFeld, auswahl, fragen, icons, knopf, label, liste_aus)


class FixDialog(Dlg):
    """Regelmäßiges: Fixkosten (ausgabe), Sparrate (sparen) oder Einkommen (einnahme)."""
    TITEL = {"ausgabe": ("Fixkosten", "wiederholen", "#db2777", "z. B. Miete, Kfz-Versicherung, Handy"), "sparen": ("Sparrate", "sparschwein", "#7c3aed", "z. B. Urlaub, ETF-Sparplan"),
             "einnahme": ("Regelmäßiges Einkommen", "einnahmen", "#16a34a", "z. B. Gehalt")}

    def __init__(self, parent, db, id_=None, art="ausgabe", fahrzeug=None, vorgabe=None):
        r = db.one("SELECT * FROM fixkosten WHERE id=?", (id_,)) if id_ else None
        self.db, self.id_, self.r, self.art = db, id_, r, r["art"] if r else art
        t, sym, farbe, platz = self.TITEL[self.art]
        super().__init__(parent, t + (" bearbeiten" if id_ else " anlegen"), sym, farbe, 600)
        vor = dict(vorgabe or {}, **({"fahrzeug_id": fahrzeug} if fahrzeug else {}))
        g = (lambda k: r[k]) if r else vor.get
        self.name = QLineEdit(g("name") or "")
        self.name.setPlaceholderText(platz)
        self.betrag = GeldFeld(g("betrag"))
        self.rh = RhythmusFeld(g("rhythmus") or 1, g("einheit") or "monat")
        self.info = label("", "hint", True)
        self.naechste = DatumFeld(g("naechste"))
        self.ende = DatumFeld(g("ende"), True, False, "läuft weiter")
        self.konto = auswahl(liste_aus(db, "konten", g("konto_id")), g("konto_id"), "Kein Konto")
        self.form.addRow("Name", self.name)
        self.form.addRow("Betrag", self.betrag)
        self.form.addRow("Wie oft", self.rh)
        self.form.addRow("", self.info)
        self.kat = self.fz = self.mit = self.anteil = self.wohin = self.lager = None
        if self.art == "sparen":
            self.wohin = QComboBox()
            self._ziele(f"w{g('wert_id')}" if g("wert_id") else f"z{g('sparziel_id')}" if g("sparziel_id") else f"k{g('ziel_konto_id')}" if g("ziel_konto_id") else None)
            self.wohin.activated.connect(self._wohin)
            self.form.addRow("Wohin", self.wohin)
            self.lager = auswahl(liste_aus(db, "konten", g("ziel_konto_id")), g("ziel_konto_id"), "Kein Konto")
            self.form.addRow("Liegt auf Konto", self.lager)
        else:
            self.kat = auswahl(liste_aus(db, "kategorien", g("kategorie_id"), "art=?", (self.art,)), g("kategorie_id"), "Ohne Kategorie")
            if not id_ and self.art == "einnahme" and not g("kategorie_id"):
                self.kat.setCurrentIndex(max(0, self.kat.findText("Gehalt")))
            self.form.addRow("Kategorie", self.kat)
        if self.art == "ausgabe":
            if db.wert("SELECT COUNT(*) FROM fahrzeuge"):
                self.fz = fahrzeugwahl(db, g("fahrzeug_id"), g("gruppe_id"))
                self.form.addRow("Fahrzeug", self.fz)
            alt = db.all("SELECT p.name, m.betrag FROM fix_mitzahler m JOIN personen p ON p.id=m.person_id WHERE fixkosten_id=?", (id_ or 0,))
            self.mit = MitzahlerFeld(db, [(x["name"], x["betrag"]) for x in alt], True)
            self.form.addRow("Wer zahlt mit?", self.mit)
            self.anteil = GeldFeld(g("anteil") if not alt else None, "ganzer Betrag")
            self.form.addRow("Mein Anteil", self.anteil)
            self.mit.geaendert.connect(self._zeigen)
        if db.wert("SELECT COUNT(*) FROM konten"):
            self.form.addRow("Auf Konto" if self.art == "einnahme" else "Von Konto", self.konto)
        self.form.addRow("Nächstes Mal am", self.naechste)
        self.form.addRow("Endet am", self.ende)
        self.auto = QCheckBox("Automatisch buchen, ohne zu fragen")
        self.auto.setChecked(bool(g("auto")))
        self.pause = QCheckBox("Pausiert (nichts wird fällig)")
        self.pause.setChecked(bool(g("pause")))
        self.form.addRow("", self.auto)
        self.form.addRow("", self.pause)
        self.pause.setVisible(bool(id_))
        self.notiz = notizfeld(g("notiz"))
        self.form.addRow("Notiz", self.notiz)
        v = R.preisverlauf(db, id_) if id_ else []
        if len(v) > 1:
            self.form.addRow("Bisherige Beträge", label("<br>".join(f"ab {datum(d)}: {euro(b)}" + (f"  ({euro(x, True)})" if x else "") for d, b, x in reversed(v)), umbruch=True))
        self.betrag.textChanged.connect(self._zeigen)
        self.rh.geaendert.connect(self._zeigen)
        self.fertig()
        if self.wohin:
            self._lager_zeigen()
        self._zeigen()

    def _ziele(self, wahl):
        self.wohin.clear()
        self.wohin.addItem("Bitte wählen", None)
        for p, tab, wo in (("k", "konten", "1=1"), ("z", "sparziele", "1=1"), ("w", "werte", "menge IS NOT NULL")):
            for i, n, s, f in liste_aus(self.db, tab, int(wahl[1:]) if wahl and wahl[0] == p else None, wo):
                self.wohin.addItem(icons.icon(s or "tag", f or "#6b7280", 16), {"k": "Konto: ", "z": "Sparziel: ", "w": ""}[p] + n, f"{p}{i}")
        self.wohin.insertSeparator(self.wohin.count())
        for t, k in (("Neuer ETF oder neue Aktie …", "neu_w"), ("Neues Konto …", "neu_k"), ("Neues Sparziel …", "neu_z")):
            self.wohin.addItem(icons.icon("plus", "#6b7280", 16), t, k)
        self.wohin.setCurrentIndex(max(0, self.wohin.findData(wahl)))

    def _wohin(self, _):
        d = self.wohin.currentData()
        if d and d.startswith("neu_"):
            from .dialoge import ZielDialog
            tab = {"w": "werte", "k": "konten", "z": "sparziele"}[d[-1]]
            vor = self.db.wert(f"SELECT COALESCE(MAX(id),0) FROM {tab}")
            dlg = WertDialog(self, self.db, "etf", nur_sparen=True) if d == "neu_w" else KontoDialog(self, self.db, sparen=False) if d == "neu_k" else ZielDialog(self, self.db)
            neu = self.db.wert(f"SELECT MAX(id) FROM {tab}") if dlg.exec() else None
            self._ziele(f"{d[-1]}{neu}" if neu and neu > vor else None)
            self.lager.clear()
            self.lager.addItem("Kein Konto", None)
            for i, n, s, f in liste_aus(self.db, "konten"):
                self.lager.addItem(icons.icon(s or "bank", f, 16), n, i)
        if not self.name.text().strip() and self.wohin.currentData():
            self.name.setText(self.wohin.currentText().split(": ", 1)[-1])
        self._lager_zeigen()

    def _lager_zeigen(self):
        self.form.setRowVisible(self.lager, (self.wohin.currentData() or "").startswith("z") and self.lager.count() > 1)

    def _zeigen(self, *_):
        b = self.betrag.cent()
        t = []
        z = dict(betrag=b or 0, anteil=None, **self.rh.wert())
        if b and (z["rhythmus"], z["einheit"]) != (1, "monat"):
            t.append(f"Im Schnitt {euro(R.pro_monat(z))} pro Monat ({zahl(R.mal_im_jahr(z), 1).replace(',0', '')} × im Jahr)")
        if self.mit is not None:
            s = self.mit.summe(R.mal_im_jahr(z))
            if self.mit.zeilen:
                self.anteil.setText(euro(max(0, (b or 0) - s)))
            elif not self.anteil.isEnabled():
                self.anteil.clear()
            self.anteil.setEnabled(not self.mit.zeilen)
            if self.r and b and b != self.r["betrag"] and self.mit.zeilen:
                t.append(f"<b>Der Preis hat sich um {euro(b - self.r['betrag'], True)} geändert. Passen die Anteile der anderen noch?</b>")
        self.info.setText("<br>".join(t))
        self.form.setRowVisible(self.info, bool(t))

    def speichern(self):
        b, n, rh = self.betrag.cent(), self.name.text().strip(), self.rh.wert()
        if not n or not b or b < 0:
            return "Bitte Name und Betrag eingeben."
        d = self.naechste.iso()
        w = dict(rh, name=n, art=self.art, betrag=b, naechste=d, ende=self.ende.iso(), konto_id=self.konto.currentData(), auto=int(self.auto.isChecked()),
                 pause=int(self.pause.isChecked()), notiz=text(self.notiz))
        if self.kat is not None:
            w["kategorie_id"] = self.kat.currentData()
        personen = []
        if self.mit is not None:
            try:
                personen = self.mit.wert(R.mal_im_jahr(dict(rh)))
            except ValueError as e:
                return str(e)
            a = b - sum(c for _n, c in personen) if personen else self.anteil.cent()
            if a is not None and not 0 <= a <= b:
                return "Die Mitzahler zahlen zusammen mehr als den ganzen Betrag." if personen else "Dein Anteil muss zwischen 0 und dem Betrag liegen."
            w["anteil"] = a
        if self.fz is not None:
            w.update(zuordnung(self.fz))
        if self.wohin is not None:
            z = self.wohin.currentData()
            if not z or z.startswith("neu_"):
                return "Bitte wählen, wohin gespart wird."
            w.update(sparziel_id=int(z[1:]) if z[0] == "z" else None, wert_id=int(z[1:]) if z[0] == "w" else None,
                     ziel_konto_id=int(z[1:]) if z[0] == "k" else self.lager.currentData() if z[0] == "z" else None)
            if w["ziel_konto_id"] and w["ziel_konto_id"] == w["konto_id"]:
                return "Das Geld kann nicht vom selben Konto kommen, auf das es gespart wird."
        if not self.r or self.r["naechste"] != d:
            w["tag"] = int(d[8:])
        with self.db.con:
            i = self.db._save("fixkosten", w, self.id_)
            if self.mit is not None:
                self.db.con.execute("DELETE FROM fix_mitzahler WHERE fixkosten_id=?", (i,))
                for name, c in personen:
                    self.db.con.execute("INSERT INTO fix_mitzahler VALUES(?,?,?)", (i, R.person(self.db, name), c))
            R.preis_merken(self.db, i, b, d if self.id_ else min(d, date.today().isoformat()))
        self.id_ = i
        return None


class FaelligDialog(Dlg):
    """Alles Fällige gesammelt bestätigen; Beträge und Stückzahlen vorher änderbar."""

    def __init__(self, parent, db):
        super().__init__(parent, "Fällige Zahlungen bestätigen", "wiederholen", "#db2777", 720)
        self.db = db
        self.zeilen = R.faellige(db)
        self.aussen.addWidget(label("Angehakte Zahlungen werden als Buchung übernommen. Beträge kannst du vorher ändern.", "hint", True))
        mit_stueck = any(f["wert_id"] for f, _d in self.zeilen)
        t = self.t = QTableWidget(len(self.zeilen), 5)
        t.setHorizontalHeaderLabels(["Datum", "Name", "Betrag", "Stück", "Was tun?"])
        t.setColumnHidden(3, not mit_stueck)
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
            g, c, st = GeldFeld(f["betrag"]), QComboBox(), None
            c.addItems(["Buchen", "Auslassen"])
            t.setCellWidget(i, 2, g)
            if f["wert_id"]:
                k = R.kurs_am(db, f["wert_id"], d)
                st = ZahlFeld(None, "Stückzahl")
                st.setToolTip("Betrag ÷ Kurs vom " + datum(d) + (f" ({zahl(k, 2)} €)" if k else ". Es gibt noch keinen Kurs.") + "\nGenau steht es auf der Abrechnung.")

                def rechne(_=None, g=g, st=st, k=k):
                    if k and g.cent():
                        st.setText(stueck_text(round(g.cent() / 100 / k, 6)))
                rechne()
                g.textEdited.connect(rechne)
                t.setCellWidget(i, 3, st)
            t.setCellWidget(i, 4, c)
            self.felder.append((g, c, st))
        for s, b in ((0, 130), (2, 120), (3, 110), (4, 120)):
            t.setColumnWidth(s, b)
        t.horizontalHeader().setSectionResizeMode(1, t.horizontalHeader().ResizeMode.Stretch)
        self.aussen.addWidget(t)
        self.fertig("Übernehmen")

    def speichern(self):
        offen, plan = set(), []         # nicht Angehaktes bleibt fällig – spätere Termine desselben Eintrags dann auch
        for i, (f, d) in enumerate(self.zeilen):
            g, c, st = self.felder[i]
            if self.t.item(i, 0).checkState() != Qt.Checked:
                offen.add(f["id"])
                continue
            if f["id"] in offen:
                return f"„{f['name']}“: Bitte zuerst den älteren Termin bestätigen oder auslassen."
            if c.currentIndex() == 0 and not g.cent():
                return f"„{f['name']}“: Der Betrag fehlt."
            if c.currentIndex() == 0 and st is not None and not st.wert():
                return f"„{f['name']}“: Bitte die gekaufte Stückzahl eintragen."
            plan.append((f, d, g.cent(), c.currentIndex(), st.wert() if st is not None else None))
        for f, d, b, aus, st in plan:
            R.fix_ueberspringen(self.db, f, d) if aus else R.fix_buchen(self.db, f, d, b, st)
        return None


class KontoDialog(Dlg):
    def __init__(self, parent, db, id_=None, sparen=True):
        r = db.one("SELECT * FROM konten WHERE id=?", (id_,)) if id_ else None
        super().__init__(parent, "Konto bearbeiten" if id_ else "Neues Konto", "bank", "#2563eb", 560)
        self.db, self.id_ = db, id_
        self.name = QLineEdit(r["name"] if r else "")
        self.name.setPlaceholderText("z. B. Girokonto, Urlaub, Bargeld")
        self.start = GeldFeld(r["start"] if r else 0)
        self.start.setToolTip("Kontostand vor der ersten Buchung in Monetly")
        self.seit = DatumFeld(r["seit"] if r else None)
        self.sym = SymbolFeld(db, r["symbol"] if r else "bank", r["farbe"] if r else "#2563EB")
        self.archiv = QCheckBox("Nicht mehr verwendet")
        self.archiv.setChecked(bool(r and r["archiv"]))
        self.spar = QCheckBox("Dieses Konto wird regelmäßig bespart")
        self.betrag, self.rh = GeldFeld(None), RhythmusFeld()
        self.von = auswahl(liste_aus(db, "konten"), None, "Kein Konto")
        self.naechste = DatumFeld()
        self.auto = QCheckBox("Automatisch buchen, ohne zu fragen")
        for t, w in (("Name", self.name), ("Anfangsstand", self.start), ("Stand vom", self.seit), ("Symbol", self.sym), ("", self.spar), ("Sparrate", self.betrag),
                     ("Wie oft", self.rh), ("Von Konto", self.von), ("Erstes Mal am", self.naechste), ("", self.auto), ("", self.archiv)):
            self.form.addRow(t, w)
        self.form.setRowVisible(self.spar, sparen and not id_)
        self.form.setRowVisible(self.archiv, bool(id_))
        self.spar.toggled.connect(self._sicht)
        self.fertig()
        self._sicht()

    def _sicht(self, *_):
        for w in (self.betrag, self.rh, self.von, self.naechste, self.auto):
            self.form.setRowVisible(w, self.spar.isChecked())
        QTimer.singleShot(0, self.adjustSize)

    def speichern(self):
        n, b = self.name.text().strip(), self.betrag.cent()
        if not n:
            return "Bitte einen Namen eingeben."
        if self.spar.isChecked() and (not b or b < 0):
            return "Bitte den Betrag der Sparrate eingeben."
        with self.db.con:
            i = self.db._save("konten", dict(name=n, start=self.start.cent() or 0, seit=self.seit.iso(), symbol=self.sym.symbol, farbe=self.sym.farbe,
                                             archiv=int(self.archiv.isChecked())), self.id_)
            if self.spar.isChecked():
                d = self.naechste.iso()
                f = self.db._save("fixkosten", dict(self.rh.wert(), name=n, art="sparen", betrag=b, naechste=d, tag=int(d[8:]), konto_id=self.von.currentData(),
                                                    ziel_konto_id=i, auto=int(self.auto.isChecked())))
                R.preis_merken(self.db, f, b, d)
        return None


class AbgleichDialog(Dlg):
    def __init__(self, parent, db, id_):
        r = db.one("SELECT * FROM konten WHERE id=?", (id_,))
        super().__init__(parent, f"{r['name']}: Kontostand abgleichen", "haken", "#2563eb")
        self.db, self.id_, self.ist = db, id_, R.kontostand(db, id_)
        self.soll, self.d = GeldFeld(self.ist), DatumFeld()
        self.form.addRow("In Monetly", label(f"<b>{euro(self.ist)}</b>"))
        self.form.addRow("Laut Bank", self.soll)
        self.form.addRow("Datum", self.d)
        self.info = label("", "hint", True)
        self.aussen.addWidget(self.info)
        self.soll.textChanged.connect(self._zeigen)
        self._zeigen()
        self.fertig("Abgleichen")

    def _zeigen(self, *_):
        x = (self.soll.cent() or 0) - self.ist
        self.info.setText(f"Der Unterschied von {euro(x, True)} wird als Buchung „Kontostand abgeglichen“ eingetragen und zählt als "
                          f"{'Einnahme' if x > 0 else 'Ausgabe'}." if x else "Stimmt überein, es wird nichts eingetragen.")

    def speichern(self):
        if self.soll.cent() is None:
            return "Bitte den Kontostand eingeben."
        R.abgleichen(self.db, self.id_, self.soll.cent(), self.d.iso())
        return None


class WertDialog(Dlg):
    """Aktie/ETF (im Internet suchen, Stückzahl eingeben) oder ein Wert mit festem Betrag."""

    def __init__(self, parent, db, art="aktie", id_=None, nur_sparen=False):
        r = db.one("SELECT * FROM werte WHERE id=?", (id_,)) if id_ else None
        self.art_ = r["art"] if r else art
        name, sym, farbe, self.stueck = WERTARTEN[self.art_]
        super().__init__(parent, name + (" bearbeiten" if id_ else ""), sym, farbe, 600)
        self.db, self.id_, self.r = db, id_, r
        g = (lambda k: r[k]) if r else (lambda k: None)
        self.kurs = {k: g(k) for k in ("kuerzel", "boerse", "kurs", "waehrung", "kurs_eur", "kurs_zeit")}
        self.name = QLineEdit(g("name") or "")
        self.seit = DatumFeld(g("seit"))
        if self.stueck:
            m, ein = R.bestand(db, r) if r else (0 if nur_sparen else None, None)
            self.gebucht = (m - (r["menge"] or 0), (ein or 0) - (r["einstand"] or 0)) if r else (0, 0)
            h = QHBoxLayout()
            self.such = QLineEdit()
            self.such.setPlaceholderText("Name, Kürzel oder ISIN, z. B. IE00B4L5Y983")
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
            self.isin = QLineEdit(g("isin") or "")
            self.isin.setPlaceholderText("freiwillig, 12 Zeichen")
            self.menge = ZahlFeld(None, "z. B. 25 oder 3,5")
            self.menge.setText(stueck_text(m))
            self.ein = GeldFeld(ein, "freiwillig, für Gewinn/Verlust")
            self.hand = ZahlFeld(g("kurs_eur"), "wird aus dem Internet geholt", 4 if (g("kurs_eur") or 9) < 1 else 2)
            self.hand.textEdited.connect(self._von_hand)
            self.menge.textChanged.connect(self._zeigen)
            zeilen = [("Name", self.name), ("ISIN", self.isin), ("Stück gesamt", self.menge), ("Insgesamt bezahlt", self.ein), ("Kurs pro Stück in €", self.hand)]
        else:
            self.name.setPlaceholderText("z. B. Bausparkredit" if self.art_ == "schuld" else "z. B. Kameraausrüstung, Genossenschaftsanteil")
            self.wert = GeldFeld(g("wert"))
            zeilen = [("Name", self.name), ("Noch offen" if self.art_ == "schuld" else "Aktueller Wert", self.wert)]
        for t, w in zeilen + [("Hast du seit", self.seit)]:
            self.form.addRow(t, w)
        self.seit.setToolTip("Ab diesem Tag zählt es im Vermögensverlauf. Bei Wertpapieren werden die alten Kurse seit damals geladen.")
        self.sym = SymbolFeld(db, g("symbol") or sym, g("farbe") or farbe)
        self.form.addRow("Symbol", self.sym)
        self.notiz = notizfeld(g("notiz"))
        self.form.addRow("Notiz", self.notiz)
        if self.stueck and nur_sparen:
            self.form.setRowVisible(self.ein, False)
            self.form.setRowVisible(self.seit, False)
            self.form.addRow("", label("0 Stück ist richtig, wenn du erst zu sparen beginnst.", "hint"))
        self.fertig()
        if self.stueck:
            self._zeigen()
            self.such.setFocus()
            if g("isin") and not g("kuerzel"):  # z. B. aus dem Kontoauszug: nur noch den Handelsplatz wählen
                self.such.setText(g("isin"))
                self.info.setText("Für den aktuellen Kurs auf „Suchen“ klicken und den Eintrag wählen.")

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
        if kurse.ist_isin(q):
            q = q.replace(" ", "").upper()
            self.isin.setText(q)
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
                              "Nichts gefunden. Versuche es mit Name oder Kürzel, oder trage Name und Kurs von Hand ein.")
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
        w = dict(name=n, art=self.art_, symbol=self.sym.symbol, farbe=self.sym.farbe, notiz=text(self.notiz), seit=self.seit.iso())
        if self.stueck:
            from .kurse import ist_isin
            m, isin = self.menge.wert(), self.isin.text().replace(" ", "").upper()
            if m is None or m < 0:
                return "Bitte die Stückzahl eingeben (0, wenn du noch keine hast)."
            if isin and not ist_isin(isin):
                return "Diese ISIN stimmt nicht. Bitte prüfen oder leer lassen."
            e = self.ein.cent()                 # eingetragen ist der Gesamtstand; gebuchte Käufe kommen extra dazu
            w.update(self.kurs, isin=isin or None, menge=round(m - self.gebucht[0], 8), einstand=None if e is None else e - self.gebucht[1])
            kurs = self.kurs["kurs_eur"]
        else:
            if self.wert.cent() is None:
                return "Bitte einen Betrag eingeben."
            w["wert"] = abs(self.wert.cent())
            kurs = w["wert"] / 100
        with self.db.con:
            i = self.db._save("werte", w, self.id_)
            R.kurs_merken(self.db, i, kurs)
            if self.r and self.r["kuerzel"] != self.kurs["kuerzel"]:       # anderes Papier: alte Kurse passen nicht mehr
                self.db.con.execute("DELETE FROM kurse WHERE wert_id=? AND datum<?", (i, date.today().isoformat()))
        self.id_ = i
        return None


class NachkaufDialog(Dlg):
    def __init__(self, parent, db, id_):
        r = db.one("SELECT * FROM werte WHERE id=?", (id_,))
        super().__init__(parent, f"{r['name']}: Kauf oder Verkauf", "tauschen")
        self.db, self.id_ = db, id_
        self.was = QComboBox()
        self.was.addItems(["Gekauft", "Verkauft"])
        self.menge, self.betrag = ZahlFeld(None, "Stück"), GeldFeld(None)
        self.d = DatumFeld()
        self.konto = auswahl(liste_aus(db, "konten"), None, "Kein Konto")
        for t, w in (("Was", self.was), ("Datum", self.d), ("Stückzahl", self.menge), ("Bezahlt", self.betrag), ("Von Konto", self.konto)):
            self.form.addRow(t, w)
        self.info = label("", "hint", True)
        self.aussen.addWidget(self.info)
        self.was.currentIndexChanged.connect(self._sicht)
        self.fertig()
        self._sicht()

    def _sicht(self, *_):
        v = self.was.currentIndex() == 1
        self.form.setRowVisible(self.betrag, not v)
        self.form.setRowVisible(self.konto, not v)
        self.form.setRowVisible(self.d, not v)
        self.info.setText("Beim Verkauf sinkt der Einstand im Verhältnis. Den Erlös trägst du bei Bedarf als Einnahme ein." if v else
                          "Wird als „Sparen“ gebucht: Das Geld geht vom Konto in das Wertpapier.")

    def speichern(self):
        m, v, b = self.menge.wert(), self.was.currentIndex() == 1, self.betrag.cent()
        if not m or m <= 0 or (not v and not b):
            return "Bitte Stückzahl und Betrag eingeben."
        if v:
            return R.nachkauf(self.db, self.id_, m, 0, True)
        self.db.save("buchungen", dict(art="sparen", datum=self.d.iso(), betrag=b, text=f"Kauf {self.db.wert('SELECT name FROM werte WHERE id=?', (self.id_,))}",
                                       konto_id=self.konto.currentData(), wert_id=self.id_, stueck=m))
        return None


class DividendeDialog(Dlg):
    def __init__(self, parent, db, id_):
        r = db.one("SELECT * FROM werte WHERE id=?", (id_,))
        super().__init__(parent, f"{r['name']}: Dividende", "einnahmen", "#16a34a")
        self.db, self.wert = db, r
        self.netto, self.brutto, self.d = GeldFeld(None), GeldFeld(None, "freiwillig, vor Steuern"), DatumFeld()
        letzte = db.wert("SELECT konto_id FROM buchungen WHERE wert_id=? AND konto_id IS NOT NULL ORDER BY id DESC LIMIT 1", (id_,))
        self.konto = auswahl(liste_aus(db, "konten"), letzte, "Kein Konto")
        self.info = label("", "hint", True)
        for t, w in (("Am Konto angekommen", self.netto), ("Brutto", self.brutto), ("Datum", self.d), ("Auf Konto", self.konto), ("", self.info)):
            self.form.addRow(t, w)
        self.netto.textChanged.connect(self._zeigen)
        self.brutto.textChanged.connect(self._zeigen)
        self._zeigen()
        self.fertig()

    def _zeigen(self, *_):
        n, b, m = self.netto.cent(), self.brutto.cent(), R.bestand(self.db, self.wert)[0]
        t = [f"{zahl(n / 100 / m, 4)} € pro Stück bei {stueck_text(round(m, 6))} Stück"] if n and m else []
        if n and b:
            t.append(f"Steuern und Gebühren {euro(b - n)} ({zahl(100 * (b - n) / b, 1)} %)" if b >= n else "Netto ist höher als Brutto. Stimmt das so?")
        self.info.setText(" · ".join(t) or "Zählt als Einnahme und beim Ertrag dieses Wertpapiers.")

    def speichern(self):
        if not self.netto.cent() or self.netto.cent() < 0:
            return "Bitte den Betrag eingeben."
        with self.db.con:
            self.db._save("buchungen", dict(art="einnahme", datum=self.d.iso(), betrag=self.netto.cent(), brutto=self.brutto.cent(), text=f"Dividende {self.wert['name']}",
                                            konto_id=self.konto.currentData(), wert_id=self.wert["id"], kategorie_id=self.db.kategorie("Dividende", "einnahme")))
        return None


class ZahlungDialog(Dlg):
    """Ein Mitzahler hat bezahlt."""

    def __init__(self, parent, db, person):
        p = next(x for x in R.personen_stand(db) if x["id"] == person)
        super().__init__(parent, f"{p['name']} hat bezahlt", "einnahmen", "#16a34a")
        self.db, self.p = db, p
        self.betrag, self.d = GeldFeld(p["offen"] if p["offen"] > 0 else None), DatumFeld()
        self.konto = auswahl(liste_aus(db, "konten"), None, "Kein Konto / bar")
        self.notiz = QLineEdit()
        for t, w in (("Offen", label(f"<b>{euro(p['offen'])}</b>")), ("Betrag", self.betrag), ("Datum", self.d), ("Auf Konto", self.konto), ("Notiz", self.notiz)):
            self.form.addRow(t, w)
        alt = db.all("SELECT * FROM zahlungen WHERE person_id=? ORDER BY datum DESC, id DESC LIMIT 6", (person,))
        if alt:
            self.form.addRow("Bisher", label("<br>".join(f"{datum(x['datum'])}: {euro(x['betrag'])}" + (f" ({x['notiz']})" if x["notiz"] else "") for x in alt)))
        self.aussen.addWidget(label("Zählt nicht als Einnahme, weil von Anfang an nur dein Anteil als Ausgabe gerechnet wird.", "hint", True))
        self.fertig()

    def speichern(self):
        if not self.betrag.cent():
            return "Bitte einen Betrag eingeben."
        self.db.save("zahlungen", dict(person_id=self.p["id"], betrag=self.betrag.cent(), datum=self.d.iso(), konto_id=self.konto.currentData(), notiz=text(self.notiz)))
        return None


class GehaltDialog(Dlg):
    """Gehälter als Tabelle wie in Excel: Datum, Brutto, Netto, Notiz. Abgaben rechnet Monetly selbst."""
    SPALTEN = [("Datum", 105), ("Brutto", 100), ("Netto", 100), ("Abgaben", 100), ("in %", 70), ("Notiz", 0), ("Sonderzahlung", 115)]

    def __init__(self, parent, db):
        super().__init__(parent, "Gehaltsliste", "gehalt", "#16a34a", breite=820)
        self.db = db
        self.alt = db.all("""SELECT b.* FROM buchungen b JOIN kategorien k ON k.id=b.kategorie_id WHERE b.art='einnahme' AND b.datum IS NOT NULL
            AND k.name IN ('Gehalt','Sonderzahlung','Zivildienst / Bundesheer') ORDER BY b.datum, b.id""")
        self.aussen.addWidget(label("Eine Zeile pro Gehalt. Mit Tab und Enter springst du weiter, aus Excel kannst du ganze Blöcke mit Datum, Brutto, Netto, Abgaben, Prozent und Notiz "
                                    "einfügen. Bei Urlaubsgeld, Weihnachtsgeld oder Bonus ein x unter „Sonderzahlung“, dann zählt es nicht als normaler Monat.", "hint", True))
        self.t = Tabelle(self.SPALTEN, [[datum(b["datum"]), euro(b["brutto"]) if b["brutto"] else "", euro(b["betrag"]), "", "", b["notiz"], "x" if b["sonder"] else ""] for b in self.alt],
                         430, fest=(3, 4))
        for r, b in enumerate(self.alt):        # die Zeile merkt sich ihre Buchung, auch wenn darüber etwas eingefügt oder gelöscht wird
            self.t.item(r, 0).setData(Qt.UserRole, b["id"])
        self.aussen.addWidget(self.t, 1)
        self.summe = label("", "hint", True)
        self.aussen.addWidget(self.summe)
        self.t.itemChanged.connect(self._rechnen)
        self.fertig()
        self._rechnen()
        self.t.setCurrentCell(self.t.rowCount() - 1, 0)
        self.t.scrollToBottom()
        self.t.setFocus()

    def _rechnen(self, *_):
        if self.t._baut:
            return
        self.t._baut = True
        b = self.t.blockSignals(True)
        n = 0
        for r in range(self.t.rowCount()):
            z = self.t.zeile(r)
            br, ne = cent_lesen(z[1]), cent_lesen(z[2])
            n += bool(ne)
            gut = br and ne is not None
            self.t.item(r, 3).setText(euro(br - ne) if gut else "")
            self.t.item(r, 4).setText(f"{zahl(100 * (br - ne) / br, 1)} %" if gut else "")
        self.t.blockSignals(b)
        self.t._baut = False
        self.t.viewport().update()
        self.summe.setText(f"{n} Gehälter. Netto höher als Brutto wird nicht gesperrt, bitte prüfen, wenn die Abgaben ein Minus haben." if any(
            self.t.item(r, 3).text().startswith(("-", "−")) for r in range(self.t.rowCount())) else f"{n} Gehälter")

    def speichern(self):
        from .excelimport import _datum
        neu, da = [], set()
        for r in range(self.t.rowCount()):
            d, br, ne, _a, _p, notiz, so = self.t.zeile(r)
            if not any((d, br, ne, notiz, so)):
                continue
            i = self.t.item(r, 0).data(Qt.UserRole)
            if not _datum(d):
                return f"Zeile {r + 1}: „{d}“ ist kein Datum. Bitte so schreiben: 31.01.2027" if d else f"Zeile {r + 1}: Das Datum fehlt."
            if not cent_lesen(ne) or cent_lesen(ne) < 0:
                return f"Zeile {r + 1}: Der Nettobetrag fehlt oder ist keine Zahl."
            if br and (cent_lesen(br) is None or cent_lesen(br) < 0):
                return f"Zeile {r + 1}: „{br}“ ist keine Zahl."
            if i:
                da.add(i)
            neu.append((i, dict(datum=_datum(d), brutto=cent_lesen(br) or None, betrag=cent_lesen(ne), notiz=notiz or None, sonder=int(bool(so) and so.lower() not in ("nein", "0", "-")))))
        weg = [b["id"] for b in self.alt if b["id"] not in da]
        if weg and not fragen(self, "Gehaltsliste", f"{len(weg)} Gehaltseintrag/-einträge wirklich löschen?"):
            return "Es wurde noch nichts gespeichert."
        alt = {b["id"]: b for b in self.alt}
        konto = next((b["konto_id"] for b in reversed(self.alt) if b["konto_id"]), None)
        with self.db.con:
            kat = self.db.kategorie("Gehalt", "einnahme")
            for i, w in neu:
                if i and all(alt[i][k] == v for k, v in w.items()):
                    continue
                if i:
                    if alt[i]["anteil"] is not None and alt[i]["betrag"] != w["betrag"]:
                        w["anteil"] = None
                    self.db._save("buchungen", w, i)
                else:
                    self.db._save("buchungen", dict(w, art="einnahme", text="Gehalt", kategorie_id=kat, konto_id=konto))
        if weg:
            self.db.buchung_loeschen(weg)
        return None


class GrundgehaltDialog(Dlg):
    def __init__(self, parent, db, ab=None):
        r = db.one("SELECT * FROM grundgehalt WHERE ab=?", (ab,)) if ab else None
        super().__init__(parent, "Grundgehalt bearbeiten" if r else "Neues Grundgehalt", "gehalt", "#16a34a")
        self.db, self.alt = db, ab
        self.ab = DatumFeld(ab)
        self.brutto, self.netto = GeldFeld(r["brutto"] if r else None), GeldFeld(r["netto"] if r else None, "freiwillig")
        self.notiz = QLineEdit(r["notiz"] or "" if r else "")
        self.notiz.setPlaceholderText("z. B. KV-Erhöhung, neue Einstufung")
        for t, w in (("Gilt ab", self.ab), ("Brutto pro Monat", self.brutto), ("Netto pro Monat", self.netto), ("Notiz", self.notiz)):
            self.form.addRow(t, w)
        self.fertig()

    def speichern(self):
        if not self.brutto.cent() and not self.netto.cent():
            return "Bitte Brutto oder Netto eingeben."
        with self.db.con:
            if self.alt:
                self.db.con.execute("DELETE FROM grundgehalt WHERE ab=?", (self.alt,))
            self.db.con.execute("INSERT OR REPLACE INTO grundgehalt VALUES(?,?,?,?)", (self.ab.iso(), self.brutto.cent(), self.netto.cent(), text(self.notiz)))
        return None


class BankDialog(Dlg):
    """Kontoauszug: jede Zeile mit Vorschlag, vor dem Übernehmen alles änderbar."""
    WAS = [("ausgabe", "Ausgabe"), ("einnahme", "Einnahme"), ("umbuchung", "Umbuchung")]
    FEST = {"verbinden": "Schon eingetragen", "fix": "Fällig: bestätigen", "zahlung": "Mitzahler", "kauf": "Wertpapier-Kauf", "verkauf": "Wertpapier-Verkauf", "dividende": "Dividende"}

    def __init__(self, main, daten):
        super().__init__(main, f"{daten['bank']} übernehmen", "bank", "#2563eb", 1120)
        from . import bankimport as B
        self.main, self.db, self.B, self.d = main, main.db, B, daten
        us = daten["umsaetze"]
        h = QHBoxLayout()
        h.addWidget(label("Gehört zu Konto"))
        self.konto = QComboBox()
        self._konten()
        self.konto.activated.connect(self._konto)
        h.addWidget(self.konto)
        h.addSpacing(16)
        h.addWidget(label("ab"))
        self.ab = DatumFeld(us[0]["datum"])
        self.ab.geaendert.connect(self._fuellen)
        self.ab.setMaximumWidth(160)
        h.addWidget(self.ab)
        h.addStretch()
        self.l_ki = label("", "hint")
        self.b_ki = knopf("Mit KI sortieren", self._ki_start, "blitz", tip="Ordnet ein, was Monetly nicht kennt. Läuft nur auf diesem Computer")
        self.b_ki.setAutoDefault(False)
        self.lauf, self.wissen = 0, {}          # Nummer des Durchgangs; was die KI schon beantwortet hat
        h.addWidget(self.l_ki)
        h.addWidget(self.b_ki)
        self.aussen.addLayout(h)
        self.info = label("", umbruch=True)
        self.aussen.addWidget(self.info)
        t = self.t = QTableWidget(0, 6)
        t.setHorizontalHeaderLabels(["Datum", "Bezeichnung", "Betrag", "Was ist das?", "Kategorie / Konto", "Hinweis"])
        t.verticalHeader().hide()
        t.verticalHeader().setDefaultSectionSize(36)
        t.setShowGrid(False)
        t.setMinimumHeight(430)
        for s, b in ((0, 125), (1, 240), (2, 100), (3, 160), (4, 190)):
            t.setColumnWidth(s, b)
        t.horizontalHeader().setStretchLastSection(True)
        self.aussen.addWidget(t, 1)
        h = QHBoxLayout()
        self.saldo = GeldFeld(daten["saldo"][1] if daten["saldo"] else None, "freiwillig")
        h.addWidget(label("Kontostand laut Bank am"))
        self.saldo_tag = DatumFeld(daten["saldo"][0] if daten["saldo"] else us[-1]["datum"])
        h.addWidget(self.saldo_tag)
        h.addWidget(self.saldo)
        h.addWidget(label("Damit stimmt der Stand in Monetly danach genau, ohne Extra-Buchung.", "hint"), 1)
        self.aussen.addLayout(h)
        self.aussen.addWidget(label("Zugeordnet wird nur, was angehakt ist. Beim nächsten Import erkennt Monetly alles wieder und bucht nichts doppelt. Vorher wird eine Sicherung gemacht."
                                    + (" Ausgelassen: " + ", ".join(daten["ausgelassen"]) + "." if daten["ausgelassen"] else ""), "hint", True))
        self.fertig("Übernehmen")
        self._fuellen()

    def _konten(self, wahl=None):
        self.konto.clear()
        self.konto.addItem("Bitte wählen", None)
        for i, n, s, f in liste_aus(self.db, "konten"):
            self.konto.addItem(icons.icon(s or "bank", f, 16), n, i)
        self.konto.addItem(icons.icon("plus", "#6b7280", 16), "Neues Konto …", "neu")
        if wahl is None:                        # steht der Name der Bank im Kontonamen?
            wahl = next((i for i, n, _s, _f in liste_aus(self.db, "konten") if self.d["bank"].lower() in n.lower()), None)
        self.konto.setCurrentIndex(max(0, self.konto.findData(wahl)))

    def _konto(self, _):
        if self.konto.currentData() == "neu":
            d = KontoDialog(self, self.db, sparen=False)
            self._konten(self.db.wert("SELECT MAX(id) FROM konten") if d.exec() else None)
        self._fuellen()

    def _fuellen(self, *_):
        k, t = self.konto.currentData(), self.t
        t.setRowCount(0)
        self.zeilen = []
        self.lauf += 1
        self._ki_sicht()
        if not isinstance(k, int):
            self.info.setText(f"<b>{len(self.d['umsaetze'])} Umsätze</b> vom {datum(self.d['umsaetze'][0]['datum'])} bis {datum(self.d['umsaetze'][-1]['datum'])}. Wähle zuerst das Konto.")
            return
        us = [u for u in self.d["umsaetze"] if u["datum"] >= self.ab.iso()]
        self.B.vorschlagen(self.db, k, us)
        neu = [u for u in us if u["was"] != "da"]
        zaehl = {w: sum(u["was"] == w for u in us) for w in ("da", "verbinden", "fix")}
        self.info.setText(f"<b>Umsätze: {len(us)}</b>  ·  neu: {len(neu) - zaehl['verbinden'] - zaehl['fix']}  ·  schon eingetragen, wird nur verknüpft: {zaehl['verbinden']}  ·  "
                          f"fällig, wird bestätigt: {zaehl['fix']}  ·  aus früherem Import, ausgeblendet: {zaehl['da']}")
        ohne = [r["name"] for r in self.db.all("SELECT name FROM werte WHERE archiv=0 AND menge IS NOT NULL AND isin IS NULL")]
        if ohne and any(u["was"] == "kauf" and not u["wert"] for u in us):
            self.info.setText(self.info.text() + f"<br><b>Ohne ISIN in Monetly: {', '.join(ohne)}.</b> Ist eines davon hier dabei, brich ab und trage zuerst die ISIN ein, sonst wird es doppelt "
                              "angelegt.")
        kats = {a: liste_aus(self.db, "kategorien", None, "art=?", (a,)) for a in ("ausgabe", "einnahme")}
        andere = [x for x in liste_aus(self.db, "konten") if x[0] != k]
        self.namen = namen = {(r["name"], r["art"]): r["id"] for r in self.db.all("SELECT id, name, art FROM kategorien")}
        self.kats = {a: [x[1] for x in z] for a, z in kats.items()}
        t.setUpdatesEnabled(False)
        t.setRowCount(len(neu))
        for i, u in enumerate(neu):
            a = QTableWidgetItem(datum(u["datum"]))
            a.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            a.setCheckState(Qt.Checked if u["an"] else Qt.Unchecked)
            n = QTableWidgetItem(u["text"])
            n.setToolTip(u.get("zweck") or u["text"])
            b = QTableWidgetItem(euro(u["betrag"], True))
            b.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            b.setFlags(Qt.ItemIsEnabled)
            hi = QTableWidgetItem(u["hinweis"])
            hi.setToolTip(u["hinweis"])
            hi.setFlags(Qt.ItemIsEnabled)
            for s, x in ((0, a), (1, n), (2, b), (5, hi)):
                t.setItem(i, s, x)
            was, ziel = None, None
            if u["was"] in self.FEST:
                f = QTableWidgetItem(self.FEST[u["was"]])
                f.setFlags(Qt.ItemIsEnabled)
                t.setItem(i, 3, f)
            else:
                was, ziel = QComboBox(), QComboBox()
                for w, x in self.WAS:
                    if w != ("einnahme" if u["betrag"] < 0 else "ausgabe"):
                        was.addItem(x, w)
                was.setCurrentIndex(max(0, was.findData(u["was"])))

                def zeigen(_=None, u=u, was=was, ziel=ziel):
                    ziel.clear()
                    w = was.currentData()
                    if w == "umbuchung":
                        ziel.addItem("Welches Konto?", None)
                        for j, x, s, f in andere:
                            ziel.addItem(icons.icon(s or "bank", f, 16), x, j)
                        ziel.setCurrentIndex(max(0, ziel.findData(u["gegenkonto"])))
                    else:
                        ziel.addItem("Ohne Kategorie", None)
                        for j, x, s, f in kats[w]:
                            ziel.addItem(icons.icon(s or "tag", f, 16), x, j)
                        ziel.setCurrentIndex(max(0, ziel.findData(namen.get(u["kategorie"])) if u["kategorie"] else 0))
                zeigen()
                was.activated.connect(zeigen)
                t.setCellWidget(i, 3, was)
                t.setCellWidget(i, 4, ziel)
            self.zeilen.append((u, was, ziel))
        t.setUpdatesEnabled(True)
        self._ki_eintragen()
        from . import ki
        if ki.aktiv():
            self._ki_start()
        self._ki_sicht()

    # ------------------------------------------------------------ KI: nur Vorschläge in dieser Vorschau
    def _ki_offen(self):
        return {a: r for a, t in self.B.fuer_ki([z[0] for z in self.zeilen]).items() if (r := [x for x in t if (a, x) not in self.wissen])}

    def _ki_sicht(self, text_=""):
        self.l_ki.setText(text_)
        from . import ki
        offen = bool(self.zeilen) and not text_ and bool(self._ki_offen())
        self.b_ki.setVisible(offen and ki.aktiv())
        if offen and not ki.eingerichtet():
            self.l_ki.setText("Die KI von Quittly ist nicht mehr da" if ki.von_quittly() else "Freiwillig: Eine KI kann Unbekanntes einordnen (Einstellungen → Belege lesen)")

    def _ki_start(self):
        """Häppchenweise im Hintergrund fragen, damit die ersten Vorschläge schnell da sind."""
        offen = self._ki_offen()
        plan = [(a, t[i:i + 8]) for a, t in offen.items() for i in range(0, len(t), 8)]
        ges, nr = sum(len(t) for _a, t in plan), self.lauf
        if plan:
            self._ki_weiter(plan, 0, ges, nr)

    def _ki_weiter(self, plan, fertig, ges, nr):
        from . import ki, kurse
        if nr != self.lauf:                     # Fenster zu oder anderes Konto gewählt
            return
        if not plan:
            self._ki_sicht()
            return
        (art, texte), rest = plan[0], plan[1:]
        kats = [k for k in self.kats[art] if k != "Kontoabgleich"]
        self._ki_sicht(f"KI sortiert … {fertig} von {ges}")

        def da(antwort):
            gut = self.B.ki_pruefen(antwort, texte, kats)
            self.wissen.update({(art, t): gut.get(t, (None, None)) for t in texte})
            if nr == self.lauf:
                self._ki_eintragen()
            self._ki_weiter(rest, fertig + len(texte), ges, nr)

        def panne(t):
            if nr == self.lauf:
                self._ki_sicht()
                self.l_ki.setText(t)
        kurse.im_hintergrund(self, lambda: ki.umsaetze_sortieren(texte, kats, art), da, panne, eigener_text=True)

    def _ki_eintragen(self):
        """Vorschläge in die Tabelle setzen. Was schon eine Kategorie hat oder von Hand geändert wurde, bleibt."""
        for i, (u, was, ziel) in enumerate(self.zeilen):
            if was is None or was.currentData() != u["was"] or (name_kat := self.wissen.get((u["was"], self.B.ki_text(u)))) is None or u.get("ki"):
                continue
            name, kat = name_kat
            u["ki"], teile = True, []
            it = self.t.item(i, 1)
            if name and name != u["text"] and it.text() == u["text"] and self.B._unleserlich(u["text"]):
                u["original"] = u["text"]
                it.setText(name)
                it.setToolTip(f"Laut Bank: {u.get('zweck') or u['original']}")
                teile.append("Name")
            if kat and ziel.currentData() is None:
                ziel.setCurrentIndex(max(0, ziel.findData(self.namen.get((kat, u["was"])))))
                teile.append("Kategorie")
            if teile:
                hi = "Von der KI: " + " und ".join(teile) + (". Ohne km und Liter, fürs Tankbuch besser über „Tanken“" if kat == "Sprit" and "Kategorie" in teile else "")
                self.t.item(i, 5).setText(hi)
                self.t.item(i, 5).setToolTip(hi)

    def done(self, r):
        self.lauf += 1                          # laufende Fragen an die KI nicht mehr fortsetzen
        super().done(r)

    def speichern(self):
        k = self.konto.currentData()
        if not isinstance(k, int):
            return "Bitte zuerst das Konto wählen."
        out = []
        for i, (u, was, ziel) in enumerate(self.zeilen):
            v = dict(u, an=self.t.item(i, 0).checkState() == Qt.Checked, text=self.t.item(i, 1).text().strip() or u["text"])
            if was is not None:
                v["was"] = was.currentData()
                v["gegenkonto" if v["was"] == "umbuchung" else "kategorie"] = ziel.currentData()
                if v["an"] and v["was"] == "umbuchung" and not ziel.currentData():
                    return f"„{v['text']}“: Bitte das andere Konto wählen oder die Zeile abhaken."
            out.append(v)
        s = (self.saldo_tag.iso(), self.saldo.cent()) if self.saldo.cent() is not None else None
        if not any(v["an"] for v in out) and not s:
            return "Es ist nichts angehakt."
        try:
            if self.main.backup.has_data():
                self.main.backup._safety_backup()
            n = self.B.uebernehmen(self.db, k, out, s)
        except Exception as e:  # noqa: BLE001
            return f"Es wurde nichts übernommen: {e}"
        QMessageBox.information(self, "Kontoauszug übernommen", f"{n['neu']} neue Buchungen, {n['verbunden']} verknüpft, {n['bestaetigt']} fällige Zahlungen bestätigt.")
        return None


class FinanzImportDialog(Dlg):
    """Finanz-Excel: Jede Zeile ist nur ein Vorschlag und lässt sich vorher ändern oder abwählen."""

    def __init__(self, main, daten):
        super().__init__(main, "Finanz-Excel übernehmen", "import", breite=1040)
        from . import finanzimport as F
        self.main, self.F, self.d = main, F, daten
        g = daten["gehalt"]
        komisch = F.auffaellig(g)
        self.aussen.addWidget(label(f"<b>Gefunden:</b> {len(g)} Gehaltszeilen" + (f" ({datum(g[0]['datum'])} bis {datum(g[-1]['datum'])})" if g else "")
                                    + f", {len(daten['grund'])} Gehaltssprünge und {len(daten['posten'])} regelmäßige Posten.", umbruch=True))
        if komisch:
            self.aussen.addWidget(label("Netto höher als Brutto: " + ", ".join(datum(x) for x in komisch) + ". Wird übernommen, bitte später prüfen.", "hint", True))
        self.aussen.addWidget(label("Alles hier ist ein Vorschlag: Art, Betrag und Konto kannst du ändern, Unnötiges abhaken.", "hint", True))
        t = self.t = QTableWidget(len(daten["posten"]), 7)
        t.setHorizontalHeaderLabels(["Name", "Art", "Betrag", "Wie oft", "Konto", "Genauer", "Hinweis"])
        t.verticalHeader().hide()
        t.verticalHeader().setDefaultSectionSize(38)
        t.setShowGrid(False)
        t.setMinimumHeight(430)
        konten = list(dict.fromkeys(daten["konten"] + [r["name"] for r in main.db.all("SELECT name FROM konten WHERE archiv=0")]))
        fix = [p["name"] for p in daten["posten"] if p["art"] == "fix"]
        self.felder = []
        for i, p in enumerate(daten["posten"]):
            it = QTableWidgetItem(p["name"])
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsEditable)
            it.setCheckState(Qt.Checked if p["an"] else Qt.Unchecked)
            t.setItem(i, 0, it)
            art, konto, rh, bet = QComboBox(), QComboBox(), QComboBox(), GeldFeld(p["betrag"])
            for k, n in F.ARTEN.items():
                art.addItem(n, k)
            art.setCurrentIndex(art.findData(p["art"]))
            for n, r in (("monatlich", 1), ("jährlich", 12)):
                rh.addItem(n, r)
            rh.setCurrentIndex(rh.findData(p["rhythmus"]))
            konto.addItem("–", None)
            for n in konten:
                konto.addItem(n, n)
            konto.setCurrentIndex(max(0, konto.findData(p.get("konto"))))
            genau = QWidget()
            h = QHBoxLayout(genau)
            h.setContentsMargins(0, 0, 0, 0)
            monat, ziel, pers = QComboBox(), QComboBox(), QLineEdit()
            monat.addItem("Monat?", None)
            for m, n in enumerate(MONATE, 1):
                monat.addItem(n, m)
            monat.setCurrentIndex(max(0, monat.findData(p["monat"])))
            ziel.addItem("Wofür?", None)
            for n in fix:
                ziel.addItem(n, n)
            ziel.setCurrentIndex(max(0, ziel.findData(p["ziel"])))
            pers.setPlaceholderText("Wer?")
            for w in (monat, ziel, pers):
                h.addWidget(w)
            for s, w in ((1, art), (2, bet), (3, rh), (4, konto), (5, genau)):
                t.setCellWidget(i, s, w)
            t.setItem(i, 6, QTableWidgetItem(p["hinweis"]))
            t.item(i, 6).setToolTip(p["hinweis"])
            f = (art, bet, rh, konto, monat, ziel, pers)
            self.felder.append(f)

            def sicht(_=None, f=f):
                f[4].setVisible(f[0].currentData() == "fix" and f[2].currentData() == 12)
                f[5].setVisible(f[0].currentData() == "mitzahler")
                f[6].setVisible(f[0].currentData() == "mitzahler")
            art.currentIndexChanged.connect(sicht)
            rh.currentIndexChanged.connect(sicht)
            sicht()
        for s, b in ((0, 190), (1, 180), (2, 100), (3, 105), (4, 150), (5, 210)):
            t.setColumnWidth(s, b)
        t.horizontalHeader().setStretchLastSection(True)
        self.aussen.addWidget(t, 1)
        self.aussen.addWidget(label("Schon Vorhandenes wird übersprungen. Vorher wird eine Sicherung gemacht, deine Excel bleibt unverändert. Sparraten landen erst nur auf der "
                                    "Liste; wohin sie gehen (Konto, Ziel, ETF), stellst du danach bei jeder ein.", "hint", True))
        self.fertig("Übernehmen")

    def speichern(self):
        out = []
        for i, p in enumerate(self.d["posten"]):
            art, bet, rh, konto, monat, ziel, pers = self.felder[i]
            it = self.t.item(i, 0)
            q = dict(p, an=it.checkState() == Qt.Checked, name=it.text().strip(), art=art.currentData(), betrag=bet.cent(), rhythmus=rh.currentData(), konto=konto.currentData(),
                     monat=monat.currentData(), person=pers.text().strip() or None)
            if q["art"] == "mitzahler":
                q["ziel"] = ziel.currentData()
            if q["an"]:
                if not q["name"] or not q["betrag"]:
                    return f"Zeile {i + 1}: Name oder Betrag fehlt."
                if q["art"] == "mitzahler" and (not q["ziel"] or not q["person"]):
                    return f"„{q['name']}“: Bitte wählen, wofür und wer mitzahlt, oder die Zeile abhaken."
                if q["art"] == "fix" and q["rhythmus"] == 12 and not q["monat"]:
                    return f"„{q['name']}“: In welchem Monat wird bezahlt?"
            out.append(q)
        try:
            if self.main.backup.has_data():
                self.main.backup._safety_backup()
            n = self.F.uebernehmen(self.main.db, dict(self.d, posten=out))
        except Exception as e:  # noqa: BLE001
            return f"Der Import hat nicht geklappt, es wurde nichts übernommen: {e}"
        QMessageBox.information(self, "Import fertig", f"{n['gehalt']} Gehaltszeilen und {n['posten']} Posten übernommen."
                                + (f"\n{n['vorhanden']} waren schon da." if n["vorhanden"] else ""))
        return None


