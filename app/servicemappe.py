"""Service-Mappe eines Fahrzeugs als PDF: alle Arbeiten der Reihe nach, auf Wunsch mit Fotos und Kosten – z. B. für den Verkauf."""
import html
import json
from datetime import date

from PySide6.QtCore import QMarginsF, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QImage, QImageReader, QPageLayout, QPageSize, QPdfWriter, QTextDocument
from PySide6.QtWidgets import QApplication, QCheckBox, QFileDialog

from . import rechnen as R
from . import theme as T
from .core import BILDENDUNGEN, HEIC, REPARATURARTEN, datum, euro, heic_lesen, zahl
from .widgets import Dlg, label


def _bild(pfad, kante=900):
    if pfad.suffix.lower() in HEIC:
        b = heic_lesen(pfad)
        return b.scaled(kante, kante, Qt.KeepAspectRatio, Qt.SmoothTransformation) if b is not None else QImage()
    r = QImageReader(str(pfad))
    r.setAutoTransform(True)
    s = r.size()
    if s.isValid() and max(s.width(), s.height()) > kante:
        r.setScaledSize(s.scaled(kante, kante, Qt.KeepAspectRatio))
    return r.read()


def erzeugen(db, fz, pfad, akzent, kosten=False, fotos=True, kennzeichen=True, notizen=True, daten=True, fin=False, kaufpreis=False):
    """Schreibt das PDF. Geplantes und Einnahmen (Verkauf …) kommen nicht hinein."""
    f, w, e = db.one("SELECT * FROM fahrzeuge WHERE id=?", (fz,)), R.fahrzeug_werte(db, fz), html.escape
    d = QTextDocument()
    schrift = d.defaultFont()
    schrift.setPointSizeF(10)
    d.setDefaultFont(schrift)
    grau, km = "#6b7280", f["einheit"]
    h = [f"<h1 style='color:{akzent}'>{e(f['name'])}</h1>",
         f"<p style='color:{grau}'>Service-Mappe, Stand {datum(date.today().isoformat())}" + (f" · Kennzeichen {e(f['kennzeichen'])}" if kennzeichen and f["kennzeichen"] else "") + "</p>"]
    zeigen, daten = daten, [("Aktueller Stand", f"{zahl(w['km'])} {km}")] if w["km"] else []
    if zeigen:
        daten = [(a, b) for a, b in (("Baujahr", f["baujahr"]), ("Farbe", f["lack"]), ("Motor", f["motor"])) if b] + daten
    if fin and f["fin"]:
        daten.append(("FIN", f["fin"]))
    if f["kauf_datum"] and zeigen:
        daten.append(("Gekauft am", datum(f["kauf_datum"]) + (f" mit {zahl(f['kauf_km'])} {km}" if f["kauf_km"] is not None else "")))
    if kaufpreis and R.kaufpreis(db, fz)[0]:
        daten.append(("Kaufpreis", euro(R.kaufpreis(db, fz)[0])))
    if w["verbrauch"]:
        daten.append(("Durchschnittsverbrauch", f"{zahl(w['verbrauch'], 1)} l/100 km" if km == "km" else f"{zahl(w['verbrauch'] / 100, 2)} l/h"))
    daten += [(a, b) for a, b in json.loads(f["felder"] or "[]") if b]
    h.append("<table cellspacing='0'>" + "".join(f"<tr><td style='padding:2px 18px 2px 0; color:{grau}'>{e(a)}</td><td><b>{e(b)}</b></td></tr>" for a, b in daten) + "</table>")
    rep = db.all("SELECT * FROM reparaturen WHERE fahrzeug_id=? AND status<>'geplant' ORDER BY datum IS NULL, datum DESC, km DESC, id DESC", (fz,))
    offen = [s for s in R.service_stand(db, fz) if s["stufe"]]
    if offen:
        h.append(f"<h2 style='color:{akzent}'>Als Nächstes fällig</h2><table cellspacing='0'>" + "".join(
            f"<tr><td style='padding:2px 18px 2px 0'>{e(s['arbeit'])}</td><td>{e(R.noch_text(s))}</td></tr>" for s in sorted(offen, key=lambda s: s["noch_tage"] if s["noch_tage"] is not None
                                                                                                                         else (s["noch_km"] or 0) / 40)) + "</table>")
    h.append(f"<h2 style='color:{akzent}'>Durchgeführte Arbeiten ({len(rep)})</h2>")
    n = 0
    for r in rep:
        summe = db.wert("SELECT SUM(betrag) FROM buchungen WHERE reparatur_id=?", (r["id"],))
        kopf = " · ".join(x for x in (datum(r["datum"]), f"{zahl(r['km'])} {km}" if r["km"] is not None else "", REPARATURARTEN[r["art"]][0], euro(summe) if kosten and summe else "") if x)
        h.append(f"<h3 style='margin-bottom:0'>{e(r['name'])}</h3><p style='color:{grau}; margin-top:0'>{kopf}</p>")
        teile = db.all("SELECT * FROM teile WHERE reparatur_id=? ORDER BY id", (r["id"],))
        if [t for t in teile if t["name"] != r["name"] or t["nummer"] or t["menge"]]:
            h.append("<table width='100%' cellspacing='0'>" + "".join("<tr>" + "".join(f"<td style='padding:2px 8px; border-bottom:1px solid #e5e7eb'>{e(str(x or ''))}</td>" for x in (
                t["name"], t["menge"], t["nummer"], t["haendler"], *([euro(t["preis"]) if t["preis"] else ""] if kosten else []))) + "</tr>" for t in teile) + "</table>")
        if notizen and r["notiz"]:
            h.append(f"<p>{e(r['notiz']).replace(chr(10), '<br>')}</p>")
        bilder, andere = [], []
        for x in db.all("SELECT DISTINCT name, pfad FROM dateien WHERE reparatur_id=? ORDER BY id", (r["id"],)):
            p = db.datei_pfad(x)
            if p.suffix.lower() in BILDENDUNGEN:
                bilder.append(p)
            else:
                andere.append(x["name"])
        if fotos and bilder:
            z = []
            for p in bilder:
                b = _bild(p)
                if not b.isNull():
                    n += 1
                    d.addResource(QTextDocument.ImageResource, QUrl(f"foto{n}"), b)
                    br = min(225, round(170 * b.width() / b.height()))
                    z.append(f"<img src='foto{n}' width='{br}'>")
            h.append("<p>" + "&nbsp; ".join(z) + "</p>")
        if andere:
            h.append(f"<p style='color:{grau}'>Weitere Unterlagen vorhanden: {e(', '.join(andere))}</p>")
    if kosten:
        s = db.wert("SELECT SUM(betrag) FROM buchungen WHERE reparatur_id IN (SELECT id FROM reparaturen WHERE fahrzeug_id=?)", (fz,)) or 0
        h.append(f"<p><b>Reparaturen und Service zusammen: {euro(s)}</b></p>")
    pdf = QPdfWriter(str(pfad))
    pdf.setResolution(96)
    pdf.setPageSize(QPageSize(QPageSize.A4))
    pdf.setPageMargins(QMarginsF(16, 14, 16, 14), QPageLayout.Millimeter)
    pdf.setTitle(f"Service-Mappe {f['name']}")
    d.documentLayout().setPaintDevice(pdf)
    d.setPageSize(pdf.pageLayout().paintRectPixels(pdf.resolution()).size().toSizeF())
    d.setHtml(f"<body style='color:#111827'>{''.join(h)}</body>")
    d.print_(pdf)
    return len(rep), n


class MappenDialog(Dlg):
    def __init__(self, parent, db, fz):
        super().__init__(parent, "Service-Mappe als PDF", "export", breite=520)
        self.db, self.fz = db, fz
        self.aussen.addWidget(label("Alle eingetragenen Reparaturen und Services mit Datum, km-Stand und Teilen. Praktisch beim Verkauf oder für die Werkstatt.", umbruch=True))
        self.q = {}
        for k, t, an in (("fotos", "Fotos mitnehmen", True), ("notizen", "Notizen mitnehmen", True), ("kosten", "Preise zeigen", False), ("daten", "Fahrzeugdaten zeigen (Baujahr, Farbe, Motor, Kaufdatum)", True), ("kennzeichen", "Kennzeichen zeigen", True), ("fin", "FIN zeigen", False), ("kaufpreis", "Kaufpreis zeigen", False)):
            self.q[k] = QCheckBox(t)
            self.q[k].setChecked(an)
            self.aussen.addWidget(self.q[k])
        self.fertig("PDF speichern …")

    def speichern(self):
        n = self.db.wert("SELECT name FROM fahrzeuge WHERE id=?", (self.fz,))
        f, _ = QFileDialog.getSaveFileName(self, "Service-Mappe speichern", f"Service-Mappe {n}.pdf".replace("/", "-"), "PDF (*.pdf)")
        if not f:
            return "Es wurde noch nichts gespeichert."
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            erzeugen(self.db, self.fz, f, T.accent(), **{k: q.isChecked() for k, q in self.q.items()})
        except OSError as e:
            return f"Das PDF konnte nicht gespeichert werden: {e}"
        finally:
            QApplication.restoreOverrideCursor()
        QDesktopServices.openUrl(QUrl.fromLocalFile(f))
        return None
