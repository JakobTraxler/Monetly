"""Monatsplan: Was kommt herein, wohin geht es, was bleibt übrig – und was wäre, wenn sich etwas ändert."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QGridLayout, QHBoxLayout, QHeaderView, QPushButton, QTableWidget, QTableWidgetItem, QToolTip,
                               QVBoxLayout, QWidget)

from . import dialoge as D
from . import dialoge_geld as DG
from . import icons
from . import rechnen as R
from . import theme as T
from .core import cent_lesen, euro, zahl
from .widgets import DUNKEL, GRAU, GRUEN, ROT, Dlg, GeldFeld, Kennzahl, Seite, farbpunkt, karte, knopf, label, leeren, neu_knopf, rollflaeche

VIOLETT = "#7c3aed"
REST = "Bleibt übrig"


class Stapel(QWidget):
    """Ein waagrechter Balken aus mehreren Teilen: [(name, farbe, cent)]. Ist mehr verplant als da ist, zeigt ein Strich das Einkommen."""

    def __init__(self):
        super().__init__()
        self.teile, self.ganz, self.ein = [], 1, 0
        self.setFixedHeight(40)
        self.setMouseTracking(True)

    def setzen(self, teile, einkommen):
        self.teile, self.ein = teile, einkommen
        self.ganz = max(sum(t[2] for t in teile), einkommen, 1)
        self.update()

    def _felder(self):
        x, b = 0.0, self.width()
        for n, f, c in self.teile:
            w = b * c / self.ganz
            yield QRectF(x, 5, max(1.5, w - 2), 30), n, f, c
            x += w

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        for r, n, f, c in self._felder():
            p.setBrush(QColor(T.d("#eef0f3") if n == REST else T.c(f or GRAU)))
            p.drawRoundedRect(r, 4, 4)
            t = f"{zahl(100 * c / (self.ein or self.ganz), 0)} %"
            if r.width() > p.fontMetrics().horizontalAdvance(t) + 10:
                p.setPen(QColor(T.c("#374151") if n == REST else "#ffffff"))
                p.drawText(r, Qt.AlignCenter, t)
                p.setPen(Qt.NoPen)
        if self.ein and self.ganz > self.ein:
            p.setPen(QPen(QColor(T.c(DUNKEL)), 2))
            x = self.width() * self.ein / self.ganz
            p.drawLine(int(x), 0, int(x), self.height())

    def mouseMoveEvent(self, e):
        for r, n, _f, c in self._felder():
            if r.contains(e.position()):
                QToolTip.showText(e.globalPosition().toPoint(), f"{n}\n{euro(c)} im Monat, {euro(c * 12)} im Jahr", self)
                return
        QToolTip.hideText()


class BudgetDialog(Dlg):
    """Was monatlich für Essen, Tanken und Ähnliches eingeplant ist. Steht als Budget bei der Kategorie."""

    def __init__(self, parent, db):
        super().__init__(parent, "Monatlich einplanen", "einkauf", "#16a34a")
        self.db = db
        self.kat = QComboBox()
        for k in db.all("SELECT * FROM kategorien WHERE art='ausgabe' AND archiv=0 ORDER BY name NOT IN ('Lebensmittel','Sprit','Essen gehen','Freizeit','Kleidung'), name"):
            self.kat.addItem(icons.icon(k["symbol"], k["farbe"], 16), k["name"], (k["id"], k["budget"]))
        self.betrag = GeldFeld(None)
        self.kat.currentIndexChanged.connect(self._zeigen)
        self.form.addRow("Wofür", self.kat)
        self.form.addRow("Pro Monat etwa", self.betrag)
        self.aussen.addWidget(label("Für alles, was jeden Monat anders ist, z. B. Einkaufen und Tanken. Fixe Beträge gehören zu den Fixkosten. Leer nimmt es wieder heraus.", "hint", True))
        self.fertig()
        self._zeigen()

    def _zeigen(self):
        b = (self.kat.currentData() or (0, None))[1]
        self.betrag.setText(euro(b) if b else "")

    def speichern(self):
        if self.betrag.text().strip() and self.betrag.cent() is None:
            return "Der Betrag ist keine Zahl."
        if (self.betrag.cent() or 0) < 0:
            return "Der Betrag darf nicht negativ sein."
        self.db.save("kategorien", dict(budget=self.betrag.cent() or None), self.kat.currentData()[0])
        return None


class Monatsplan(Seite):
    """probe: {key: neuer Monatsbetrag} – nur zum Ausprobieren, wird nie gespeichert."""

    def __init__(self, main):
        super().__init__(main, "plan", "Monatsplan", "Ein durchschnittlicher Monat: Jahreszahlungen sind umgerechnet, gezählt wird dein Anteil.")
        self.probe, self.baut = {}, False
        self.kopf.addWidget(neu_knopf([("Gehaltsliste", "gehalt", lambda: main.dialog(DG.GehaltDialog(self, self.db))),
                                       ("Laufendes Gehalt oder andere fixe Einnahme", "einnahmen", lambda: main.dialog(DG.FixDialog(self, self.db, art="einnahme"))),
                                       ("Fixkosten", "wiederholen", lambda: main.dialog(DG.FixDialog(self, self.db))),
                                       ("Essen, Tanken und anderes einplanen", "einkauf", lambda: main.dialog(BudgetDialog(self, self.db))),
                                       ("Sparrate", "sparschwein", lambda: main.dialog(DG.FixDialog(self, self.db, art="sparen")))]))
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 8, 0)
        v.setSpacing(10)
        h = QHBoxLayout()
        self.k = [Kennzahl(n) for n in ("Kommt herein", "Fixkosten", "Essen, Tanken …", "Sparraten", "Bleibt übrig")]
        for x in self.k:
            h.addWidget(x)
        v.addLayout(h)
        self.start, sv = karte("So fängst du an")
        sv.addWidget(label("Trage dein Gehalt, deine Fixkosten und Sparraten ein, oder übernimm sie aus deiner Excel. Dann siehst du hier, wohin dein Geld geht.", umbruch=True))
        h = QHBoxLayout()
        for t, s, fn in (("Gehalt eintragen", "gehalt", lambda: main.dialog(DG.GehaltDialog(self, self.db))), ("Fixkosten eintragen", "wiederholen", lambda: main.dialog(DG.FixDialog(self, self.db))),
                         ("Excel übernehmen …", "import", main.importieren)):
            h.addWidget(knopf(t, fn, s))
        h.addStretch()
        sv.addLayout(h)
        v.addWidget(self.start)
        self.f_balken, bv = karte("Wohin dein Geld geht")
        self.stapel = Stapel()
        bv.addWidget(self.stapel)
        self.legende = QGridLayout()
        self.legende.setHorizontalSpacing(22)
        bv.addLayout(self.legende)
        v.addWidget(self.f_balken)
        self.wenn = QWidget()
        h = QHBoxLayout(self.wenn)
        h.setContentsMargins(0, 0, 0, 0)
        self.l_wenn = label("", "infoText", True)
        h.addWidget(self.l_wenn, 1)
        h.addWidget(knopf("Zurücksetzen", self._zurueck, "zurueck"))
        v.addWidget(self.wenn)
        h = QHBoxLayout()
        self.f_posten, pv = karte("Alle Posten nach Größe")
        pv.addWidget(label("Was wäre, wenn? Häkchen weg oder bei „Pro Monat“ einen anderen Betrag eintippen. Gespeichert wird dabei nichts. Doppelklick auf den Namen öffnet den Eintrag.", "hint", True))
        t = self.t = QTableWidget(0, 6)
        t.setHorizontalHeaderLabels(["Posten", "Bereich", "Wie oft", "Pro Monat", "Pro Jahr", "Anteil"])
        t.verticalHeader().hide()
        t.verticalHeader().setDefaultSectionSize(34)
        t.setShowGrid(False)
        t.setWordWrap(False)
        t.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        t.horizontalHeaderItem(5).setToolTip("Anteil an deinem Einkommen")
        t.setSelectionMode(QAbstractItemView.SingleSelection)
        t.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        t.setEditTriggers(QTableWidget.DoubleClicked | QTableWidget.EditKeyPressed | QTableWidget.AnyKeyPressed)
        t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for s, b in ((1, 172), (2, 112), (3, 95), (4, 100), (5, 72)):
            t.setColumnWidth(s, b)
        t.itemChanged.connect(self._geaendert)
        t.cellDoubleClicked.connect(self._auf)
        pv.addWidget(t)
        h.addWidget(self.f_posten, 3, Qt.AlignTop)
        self.f_hinweis, self.hv = karte()
        h.addWidget(self.f_hinweis, 1, Qt.AlignTop)
        v.addLayout(h)
        v.addStretch()
        self.v.addWidget(rollflaeche(w), 1)

    # ------------------------------------------------------------
    def _mit_probe(self, plan):
        """Der Plan mit den ausprobierten Beträgen."""
        p = dict(plan, posten=[dict(x, monat=self.probe.get(x["key"], x["monat"])) for x in plan["posten"]])
        for a in ("fix", "budget", "sparen"):
            p[a] = sum(x["monat"] for x in p["posten"] if x["art"] == a)
        p["rest"] = p["einnahme"] - p["fix"] - p["budget"] - p["sparen"]
        return p

    def refresh(self):
        self.plan = R.monatsplan(self.db)
        da = {x["key"] for x in self.plan["posten"]}
        self.probe = {k: c for k, c in self.probe.items() if k in da}
        self._tabelle()
        leeren(self.hv)
        self.hv.addWidget(label("WAS AUFFÄLLT", "cardTitle"))
        h = R.plan_hinweise(self.db, self.plan)
        for farbe, text, ziel in h:
            if ziel:
                b = QPushButton()
                b.setObjectName("todoItem")
                b.clicked.connect(lambda _=0, z=ziel: self.main.go(z))
                bl = QVBoxLayout(b)
                bl.setContentsMargins(10, 7, 10, 7)
                x = label(text + "  →", umbruch=True)
                x.setAttribute(Qt.WA_TransparentForMouseEvents)
                bl.addWidget(x)
                b.setMinimumHeight(20)
                b.setSizePolicy(b.sizePolicy().horizontalPolicy(), b.sizePolicy().Policy.Minimum)
                b.setStyleSheet(f"QPushButton#todoItem {{ border-left: 3px solid {T.c(farbe)}; padding: 0; min-height: {38 if len(text) < 45 else 58 if len(text) < 90 else 78}px }}")
                self.hv.addWidget(b)
            else:
                x = label(text, umbruch=True)
                x.setStyleSheet(f"border-left: 3px solid {T.c(farbe)}; padding: 5px 8px")
                self.hv.addWidget(x)
        if not h:
            self.hv.addWidget(label("Nichts Besonderes.", "hint"))
        leer = not self.plan["posten"] and not self.plan["einnahmen"]
        self.start.setVisible(leer)
        for w in (self.f_balken, self.f_posten, self.f_hinweis):
            w.setVisible(not leer)
        self._rechnen()

    def _tabelle(self):
        self.baut = True
        t, ps = self.t, self.plan["posten"]
        t.setRowCount(len(ps))
        for z, p in enumerate(ps):
            it = QTableWidgetItem(icons.icon(p["symbol"] or "tag", p["farbe"] or GRAU, 16), p["name"])
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked if self.probe.get(p["key"]) == 0 else Qt.Checked)
            t.setItem(z, 0, it)
            for s, w in ((1, p["gruppe"]), (2, p["wie"]), (3, ""), (4, ""), (5, "")):
                it = QTableWidgetItem(w)
                it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | (Qt.ItemIsEditable if s == 3 else Qt.NoItemFlags))
                if s > 2:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                it.setToolTip(w)
                t.setItem(z, s, it)
        t.setFixedHeight(t.horizontalHeader().sizeHint().height() + 34 * max(len(ps), 1) + 6)
        self.baut = False

    def _rechnen(self):
        alt, p = self.plan, self._mit_probe(self.plan)
        ein = alt["einnahme"]
        mit = bool(ein)
        self.baut = True
        for z, x in enumerate(alt["posten"]):
            c = p["posten"][z]["monat"]
            anders = x["key"] in self.probe
            for s, w in ((3, euro(c)), (4, euro(c * 12)), (5, f"{zahl(100 * c / ein, 1)} %" if mit else "–")):
                it = self.t.item(z, s)
                it.setText(w)
                it.setForeground(QColor(T.c("#d97706" if anders else DUNKEL)))
                f = it.font()
                f.setBold(anders)
                it.setFont(f)
            self.t.item(z, 3).setToolTip(f"Eingetragen: {euro(x['monat'])}" if anders else "Zum Ausprobieren überschreiben")
        self.baut = False
        q = [e for e in alt["einnahmen"]]
        self.k[0].setzen(euro(ein) if mit else "–", GRUEN if mit else DUNKEL, (q[0]["name"] if len(q) == 1 else f"aus {len(q)} Einnahmen") if q else "Gehalt fehlt noch")
        for k, a, f in ((1, "fix", ROT), (2, "budget", "#d97706"), (3, "sparen", VIOLETT)):
            self.k[k].setzen(euro(p[a]), f if p[a] else DUNKEL, f"{zahl(100 * p[a] / ein, 0)} % vom Einkommen" if mit and p[a] else "über „+ Neu“ einplanen" if a == "budget" and not p[a] else "")
        self.k[4].setzen(euro(p["rest"]) if mit else "–", (GRUEN if p["rest"] >= 0 else ROT) if mit else DUNKEL, f"{euro(p['rest'] * 12)} im Jahr" if mit else "")
        teile = R.plan_gruppen(p)
        if p["rest"] > 0:
            teile.append((REST, None, p["rest"]))
        self.stapel.setzen(teile, ein)
        leeren(self.legende)
        basis = ein or self.stapel.ganz
        for i, (n, f, c) in enumerate(teile):
            w = QWidget()
            h = QHBoxLayout(w)
            h.setContentsMargins(0, 2, 0, 2)
            s = label()
            s.setPixmap(farbpunkt(T.d("#d1d5db") if n == REST else T.c(f or GRAU), 10).pixmap(10, 10))
            h.addWidget(s)
            h.addWidget(label(n))
            h.addStretch()
            h.addWidget(label(f"<b>{euro(c)}</b>  <span style='color:{T.c(GRAU)}'>{zahl(100 * c / basis, 0)} %</span>"))
            self.legende.addWidget(w, i // 3, i % 3)
        for s in range(3):
            self.legende.setColumnStretch(s, 1)
        d = p["rest"] - alt["rest"]
        self.wenn.setVisible(bool(self.probe))
        self.l_wenn.setText("<b>Ausprobiert, nicht gespeichert:</b> " + (f"Es bleiben <b>{euro(abs(d))}</b> im Monat {'mehr' if d > 0 else 'weniger'} übrig, das sind <b>{euro(abs(d) * 12)}</b> im Jahr."
                                                                          if d else "Am Ergebnis ändert sich nichts."))

    def _geaendert(self, it):
        if self.baut:
            return
        p = self.plan["posten"][it.row()]
        if it.column() == 0:
            if it.checkState() == Qt.Unchecked:
                self.probe[p["key"]] = 0
            else:
                self.probe.pop(p["key"], None)
        elif it.column() == 3:
            c = cent_lesen(it.text())
            if c is None or c < 0 or c == p["monat"]:
                self.probe.pop(p["key"], None)
            else:
                self.probe[p["key"]] = c
            self.baut = True
            self.t.item(it.row(), 0).setCheckState(Qt.Unchecked if self.probe.get(p["key"]) == 0 else Qt.Checked)
            self.baut = False
        self._rechnen()

    def _zurueck(self):
        self.probe = {}
        self._tabelle()
        self._rechnen()

    def _auf(self, z, s):
        if s != 3:
            p = self.plan["posten"][z]
            self.main.dialog(D.KategorieDialog(self, self.db, p["id"]) if p["art"] == "budget" else DG.FixDialog(self, self.db, p["id"]))
