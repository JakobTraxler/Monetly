"""Export aller Daten in eine Excel-Datei."""
from datetime import date

from . import rechnen as R
from .core import ARTEN, REPARATURARTEN, WERTARTEN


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
            c.fill = PatternFill("solid", fgColor="157D83")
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
    blatt("Buchungen", ["Datum", "Art", "Bezeichnung", "Kategorie", "Betrag", "Mein Anteil", "Konto", "Auf Konto", "Fahrzeug", "km-Stand", "Sparziel", "Notiz", "Stichwörter", "Brutto", "Gemeinsam mit", "Wertpapier", "Stück"],
          [[tag(r["datum"]), ARTEN[r["art"]], r["text"], r["kat"], r["betrag"] / 100, r["anteil"] / 100 if r["anteil"] is not None else None, r["konto"], r["ziel"],
            r["fz"], r["km"], r["sz"], r["notiz"], r["stichworte"], r["brutto"] / 100 if r["brutto"] else None, r["gr"], r["wp"], r["stueck"]] for r in db.all("""SELECT b.*, k.name kat, o.name konto, z.name ziel, f.name fz, s.name sz, g.name gr, w.name wp FROM buchungen b
              LEFT JOIN kategorien k ON k.id=b.kategorie_id LEFT JOIN konten o ON o.id=b.konto_id LEFT JOIN konten z ON z.id=b.ziel_konto_id
              LEFT JOIN fahrzeuge f ON f.id=b.fahrzeug_id LEFT JOIN sparziele s ON s.id=b.sparziel_id
              LEFT JOIN gruppen g ON g.id=b.gruppe_id LEFT JOIN werte w ON w.id=b.wert_id ORDER BY b.datum, b.id""")],
          [d, None, None, None, e, e, None, None, None, "#,##0", None, None, None, e, None, None, "0.######"])
    tank = []
    for f in db.all("SELECT * FROM fahrzeuge ORDER BY name"):
        for r in R.tankliste(db, f["id"]):
            tank.append([f["name"], tag(r["datum"]), r["km"], r["gefahren"], r["ml"] / 1000, r["preis"] / 1000, r["betrag"] / 100, r["verbrauch"],
                         "ja" if r["voll"] else "nein", r["betreiber"], r["ort"], r["land"], r["notiz"], r["karte"] or r["konto"], r["rabatt"] / 100 if r["rabatt"] else None, r["mein"] / 100])
    blatt("Tanken", ["Fahrzeug", "Datum", "km-Stand", "km gefahren", "Liter", "Preis/l", "Betrag", "l/100km", "Voll", "Betreiber", "Ort", "Land", "Notiz", "Bezahlt mit", "Rabatt", "Mein Anteil"], tank,
          [None, d, "#,##0", "#,##0", "0.00", "0.000", e, "0.00", None, None, None, None, None, None, e, e])
    fz = [[f["name"], f["art"], f["kennzeichen"], f["fin"], f["lack"], f["baujahr"], f["motor"], tag(f["kauf_datum"]), (R.kaufpreis(db, f["id"])[0] or 0) / 100 or None, f["kauf_km"],
           (R.fahrzeug_wert(db, f["id"]) or (0,))[0] / 100 or None, tag(f["verkauf_datum"]), f["verkauf_preis"] / 100 if f["verkauf_preis"] is not None else None, f["notiz"]]
          for f in db.all("SELECT * FROM fahrzeuge ORDER BY name")]
    blatt("Fahrzeuge", ["Name", "Art", "Kennzeichen", "FIN", "Farbe", "Baujahr", "Motor", "Gekauft am", "Kaufpreis", "km beim Kauf", "Geschätzter Wert", "Verkauft am", "Verkaufspreis", "Notiz"], fz,
          [None, None, None, None, None, None, None, d, e, "#,##0", e, d, e, None])
    rep = []
    for r in db.all("""SELECT r.*, f.name fz, (SELECT SUM(betrag) FROM buchungen WHERE reparatur_id=r.id) summe FROM reparaturen r JOIN fahrzeuge f ON f.id=r.fahrzeug_id
                       ORDER BY f.name, r.datum, r.id"""):
        kopf = [r["fz"], r["name"], REPARATURARTEN[r["art"]][0], r["status"], tag(r["datum"]), r["km"], r["summe"] / 100 if r["summe"] else None, r["notiz"]]
        teile = db.all("SELECT * FROM teile WHERE reparatur_id=? ORDER BY id", (r["id"],)) or [None]
        for i, t in enumerate(teile):           # Gesamtpreis nur in der ersten Zeile, damit eine Summe in Excel stimmt
            rep.append((kopf if not i else kopf[:6] + [None, None]) + ([t["name"], t["menge"], t["preis"] / 100 if t["preis"] is not None else None, t["nummer"], t["haendler"],
                                                                       t["intervall_km"], t["intervall_monate"]] if t else [None] * 7))
    blatt("Reparaturen und Service", ["Fahrzeug", "Name", "Art", "Status", "Datum", "km-Stand", "Gesamtpreis", "Notiz", "Teil oder Arbeit", "Menge", "Preis", "Teilenummer", "Händler",
                                      "Wieder nach km", "Wieder nach Monaten"], rep, [None, None, None, None, d, "#,##0", e, None, None, None, e, None, None, "#,##0", None])
    blatt("Regelmäßiges", ["Name", "Art", "Betrag", "Mein Anteil", "Wie oft", "Pro Monat", "Nächstes Mal", "Endet", "Notiz"],
          [[r["name"], {"ausgabe": "Fixkosten", "sparen": "Sparrate", "einnahme": "Einkommen"}[r["art"]], r["betrag"] / 100, r["anteil"] / 100 if r["anteil"] is not None else None,
            R.rhythmus_text(r["rhythmus"], r["einheit"]), R.pro_monat(r) / 100, tag(r["naechste"]), tag(r["ende"]), r["notiz"]]
           for r in db.all("SELECT * FROM fixkosten ORDER BY art, name")], [None, None, e, e, None, e, d, d, None])
    blatt("Mitzahler", ["Name", "Pro Monat", "Offen", "Seit", "Bisher bezahlt"], [[p["name"], p["monat"] / 100, p["offen"] / 100, tag(p["seit"]), p["gezahlt"] / 100] for p in R.personen_stand(db)],
          [None, e, e, d, e])
    werte = [[k["name"], "Konto", None, None, R.kontostand(db, k["id"]) / 100, None, None, None] for k in db.all("SELECT * FROM konten WHERE archiv=0")]
    for z in db.all("SELECT * FROM werte WHERE archiv=0"):
        w = R.wert_von(db, z)
        m, ein = R.bestand(db, z) if z["menge"] is not None else (None, None)
        werte.append([z["name"], WERTARTEN[z["art"]][0], m, z["kurs_eur"], None if w is None else (-w if z["art"] == "schuld" else w) / 100,
                      ein / 100 if ein else None, tag(z["kurs_zeit"]), z["isin"]])
    blatt("Vermögen", ["Name", "Art", "Stück", "Kurs", "Wert", "Bezahlt", "Kurs vom", "ISIN"], werte, [None, None, "0.######", e, e, e, d, None])
    wb.save(pfad)
