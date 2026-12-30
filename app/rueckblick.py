"""Jahresrückblick auf einer Seite, auf Wunsch als PDF."""
import html
from datetime import date

from PySide6.QtCore import QMarginsF, Qt
from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument
from PySide6.QtWidgets import QComboBox, QFileDialog, QHBoxLayout, QMessageBox, QTextBrowser

from . import rechnen as R
from . import theme as T
from .core import datum, euro, zahl
from .widgets import Dlg, knopf


def als_html(db, jahr, akzent, grau="#6b7280", linie="#e5e7eb"):
    r, e = R.jahresrueckblick(db, jahr), html.escape
    s, v = r["summen"], r["vorjahr"]

    def vgl(k):
        return f"<br><span style='color:{grau}'>{jahr - 1}: {euro(v[k])}</span>" if v[k] else ""

    def tabelle(titel, zeilen):
        if not zeilen:
            return ""
        tr = "".join("<tr>" + "".join(f"<td {'align=right' if i else ''} style='padding:3px 8px; border-bottom:1px solid {linie}'>{x}</td>" for i, x in enumerate(z)) + "</tr>" for z in zeilen)
        return f"<h3 style='color:{akzent}'>{titel}</h3><table width='100%' cellspacing='0'>{tr}</table>"
    h = f"<h1 style='color:{akzent}'>Jahresrückblick {jahr}</h1>"
    if jahr == date.today().year:
        h += f"<p style='color:{grau}'>Stand {datum(date.today().isoformat())}, das Jahr läuft noch.</p>" if date.today().month < 12 or date.today().day < 31 else ""
    h += "<table width='100%'><tr>" + "".join(f"<td width='25%'><span style='color:{grau}'>{t}</span><br><b style='font-size:16pt'>{euro(s[k])}</b>{vgl(k)}</td>" for t, k in (
        ("Einnahmen", "einnahmen"), ("Ausgaben", "ausgaben"), ("Gespart", "gespart"), ("Übrig", "uebrig"))) + "</tr></table>"
    t = []
    if s["quote"] is not None:
        t.append(f"Von allem, was hereinkam, hast du <b>{zahl(s['quote'], 1)} %</b> gespart.")
    if r["brutto"]:
        t.append(f"Von {euro(r['brutto'])} brutto blieben {euro(r['netto'])} netto (Abzüge {zahl(100 * (r['brutto'] - r['netto']) / r['brutto'], 1)} %).")
    if s["einmalig"]:
        t.append(f"In den Ausgaben stecken {euro(s['einmalig'])} für große Anschaffungen.")
    h += f"<p>{' '.join(t)}</p>"
    h += tabelle("Wohin das Geld ging", [(e(k["name"]), euro(k["summe"]), f"{zahl(100 * k['summe'] / max(s['ausgaben'], 1), 0)} %") for k in r["kategorien"]])
    h += tabelle("Größte einzelne Ausgaben", [(e(x["text"]), datum(x["datum"]), euro(x["m"])) for x in r["groesste"]])
    h += tabelle("Fahrzeuge", [(e(f["name"]), f"{zahl(f['km'])} {f['einheit']}" if f["km"] else "–", f"{zahl(f['liter'], 0)} l" if f["liter"] else "–", euro(f["kosten"]),
                                f"{zahl(f['kosten'] / 100 / f['km'], 2)} €/{f['einheit']}" if f["km"] else "–") for f in r["fahrzeuge"]])
    h += tabelle("Preisänderungen bei Fixkosten", [(e(n), euro(d, True)) for n, d in r["preise"]])
    return h


class RueckblickDialog(Dlg):
    def __init__(self, main, jahr):
        super().__init__(main, "Jahresrückblick", "kalender", breite=780)
        self.main = main
        self.j = QComboBox()
        for x in main.db.jahre():
            self.j.addItem(f"Jahr {x}", x)
        self.j.setCurrentIndex(max(0, self.j.findData(jahr)))
        self.kopf.addWidget(self.j)
        self.b = QTextBrowser()
        self.b.setMinimumHeight(560)
        self.b.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.aussen.addWidget(self.b, 1)
        h = QHBoxLayout()
        h.addWidget(knopf("Als PDF speichern …", self._pdf, "export"))
        h.addStretch()
        h.addWidget(knopf("Schließen", self.accept, art="primary"))
        self.aussen.addLayout(h)
        self.j.currentIndexChanged.connect(lambda _: self._zeigen())
        self._zeigen()

    def _zeigen(self):
        self.b.setHtml(als_html(self.main.db, self.j.currentData(), T.accent(), T.d("#6b7280"), T.d("#e5e7eb")))

    def _pdf(self):
        f, _ = QFileDialog.getSaveFileName(self, "Als PDF speichern", f"Monetly Rückblick {self.j.currentData()}.pdf", "PDF (*.pdf)")
        if f:
            pdf(self.main.db, self.j.currentData(), f, T.accent())
            QMessageBox.information(self, "Gespeichert", f)


def pdf(db, jahr, pfad, akzent):
    w = QPdfWriter(str(pfad))
    w.setPageSize(QPageSize(QPageSize.A4))
    w.setPageMargins(QMarginsF(16, 14, 16, 14), QPageLayout.Millimeter)
    w.setTitle(f"Jahresrückblick {jahr}")
    d = QTextDocument()
    d.setDefaultStyleSheet("body{color:#111827}")
    d.documentLayout().setPaintDevice(w)
    f = d.defaultFont()
    f.setPointSizeF(10)
    d.setDefaultFont(f)
    d.setPageSize(w.pageLayout().paintRectPixels(w.resolution()).size().toSizeF())
    d.setHtml(f"<body>{als_html(db, jahr, akzent)}</body>")
    d.print_(w)
