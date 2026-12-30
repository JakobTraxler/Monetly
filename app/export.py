"""Export aller Daten in eine Excel-Datei."""
from datetime import date

from . import rechnen as R
from .core import ARTEN, WERTARTEN


def excel(db, pfad):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    wb.remove(wb.active)

    def tag(iso):
        return date.fromisoformat(iso[:10]) if iso else None

    def blatt(name, kopf, zeilen, formate):
        ws = wb.create_sheet(name[:31])
        ws.append(kopf)
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="0F766E")
        for z in zeilen:
            ws.append(z)
            for c in ws[ws.max_row]:
                if isinstance(c.value, str) and c.value[:1] in "=+-@":   # Text soll nie als Formel laufen
                    c.data_type = "s"
        for i, (titel, f) in enumerate(zip(kopf, formate), 1):
            b = get_column_letter(i)
            ws.column_dimensions[b].width = max(12, len(titel) + 4, 30 if titel in ("Bezeichnung", "Notiz", "Name", "Arbeit") else 0)
            if f:
                for c in ws[b][1:]:
                    c.number_format = f
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions

    e, d = '#,##0.00 "€"', "dd.mm.yyyy"
    blatt("Buchungen", ["Datum", "Art", "Bezeichnung", "Kategorie", "Betrag", "Mein Anteil", "Konto", "Auf Konto", "Fahrzeug", "km-Stand", "Sparziel", "Notiz"],
          [[tag(r["datum"]), ARTEN[r["art"]], r["text"], r["kat"], r["betrag"] / 100, r["anteil"] / 100 if r["anteil"] is not None else None, r["konto"], r["ziel"],
            r["fz"], r["km"], r["sz"], r["notiz"]] for r in db.all("""SELECT b.*, k.name kat, o.name konto, z.name ziel, f.name fz, s.name sz FROM buchungen b
              LEFT JOIN kategorien k ON k.id=b.kategorie_id LEFT JOIN konten o ON o.id=b.konto_id LEFT JOIN konten z ON z.id=b.ziel_konto_id
              LEFT JOIN fahrzeuge f ON f.id=b.fahrzeug_id LEFT JOIN sparziele s ON s.id=b.sparziel_id ORDER BY b.datum, b.id""")],
          [d, None, None, None, e, e, None, None, None, "#,##0", None, None])
    tank = []
    for f in db.all("SELECT * FROM fahrzeuge ORDER BY name"):
        for r in R.tankliste(db, f["id"]):
            tank.append([f["name"], tag(r["datum"]), r["km"], r["gefahren"], r["ml"] / 1000, r["preis"] / 1000, r["betrag"] / 100, r["verbrauch"],
                         "ja" if r["voll"] else "nein", r["betreiber"], r["ort"], r["land"], r["notiz"]])
    blatt("Tanken", ["Fahrzeug", "Datum", "km-Stand", "km gefahren", "Liter", "Preis/l", "Betrag", "l/100km", "Voll", "Betreiber", "Ort", "Land", "Notiz"], tank,
          [None, d, "#,##0", "#,##0", "0.00", "0.000", e, "0.00", None, None, None, None, None])
    blatt("Service", ["Fahrzeug", "Arbeit", "Datum", "km-Stand", "Intervall km", "Intervall Monate", "Fällig bei", "Fällig am", "Notiz"],
          [[r["fahrzeug"], r["arbeit"], tag(r["datum"]), r["km"], r["intervall_km"], r["intervall_monate"], r["bei_km"], tag(r["bei_datum"]), r["notiz"]]
           for r in R.service_stand(db)], [None, None, d, "#,##0", "#,##0", None, "#,##0", d, None])
    blatt("Fixkosten", ["Name", "Art", "Betrag", "alle Monate", "Pro Monat", "Nächste Zahlung", "Endet", "Notiz"],
          [[r["name"], ARTEN[r["art"]], r["betrag"] / 100, r["rhythmus"], R.pro_monat(r) / 100, tag(r["naechste"]), tag(r["ende"]), r["notiz"]]
           for r in db.all("SELECT * FROM fixkosten ORDER BY name")], [None, None, e, None, e, d, d, None])
    werte = [[k["name"], "Konto", None, None, R.kontostand(db, k["id"]) / 100, None, None] for k in db.all("SELECT * FROM konten WHERE archiv=0")]
    for z in db.all("SELECT * FROM werte WHERE archiv=0"):
        w = R.wert_von(z)
        werte.append([z["name"], WERTARTEN[z["art"]][0], z["menge"], z["kurs_eur"], None if w is None else (-w if z["art"] == "schuld" else w) / 100,
                      z["einstand"] / 100 if z["einstand"] else None, tag(z["kurs_zeit"])])
    blatt("Vermögen", ["Name", "Art", "Stück", "Kurs", "Wert", "Bezahlt", "Kurs vom"], werte, [None, None, "0.######", e, e, e, d])
    wb.save(pfad)
