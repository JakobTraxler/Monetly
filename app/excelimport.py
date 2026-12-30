"""Import einer Auto-Kosten-Excel: Tankbücher, Kosten und Service.

Tabellen werden an ihren Überschriften erkannt, nicht an festen Zellen. Ablauf: lesen() → Vorschau → uebernehmen().
Gelesen wird nur, die Excel bleibt unverändert. Schon vorhandene Einträge werden übersprungen.
"""
import re
from collections import Counter
from datetime import date, datetime

from .core import zahl_lesen

KATEGORIEN = {"kauf": "Fahrzeug: Kauf", "anmeldung & gebühren": "Fahrzeug: Gebühren", "wartung": "Fahrzeug: Wartung",
              "reparatur": "Fahrzeug: Reparatur", "ausstattung & zubehör": "Fahrzeug: Zubehör"}
OHNE_FAHRZEUG = {"", "allgemein", "beide", "alle"}


def fixkosten_kategorie(text):
    """Vorschlag für laufende Fahrzeugkosten: Versicherung, Mitgliedschaft oder Vignette & Maut."""
    n = _norm(text)
    if any(w in n for w in ("versicher", "kasko", "haftpflicht")):
        return "Versicherung"
    if any(w in n for w in ("öamtc", "oeamtc", "arbö", "adac", "mitglied", "schutzbrief")):
        return "Abos & Mitgliedschaften"
    return "Vignette & Maut"


def _norm(v):
    return re.sub(r"\s+", " ", str(v or "")).strip().lower()


def _datum(v):
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    m = re.fullmatch(r"\s*(\d{1,2})\.(\d{1,2})\.(\d{4})\s*", str(v or ""))
    if m:
        try:
            return date(int(m[3]), int(m[2]), int(m[1])).isoformat()
        except ValueError:
            pass
    return None


def _zahl(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else zahl_lesen(v)


def _tabelle(ws, pflicht):
    """Zeilen unter der ersten Überschriftenzeile, die alle Pflichtspalten enthält: [(Excel-Zeile, {überschrift: wert})]."""
    kopf = None
    for nr, row in enumerate(ws.iter_rows(values_only=True), 1):
        if kopf is None:
            namen = [_norm(v) for v in row]
            if all(p in namen for p in pflicht):
                kopf = namen
            continue
        d = {k: v for k, v in zip(kopf, row) if k}
        if any(v not in (None, "") for v in d.values()):
            yield nr, d


def lesen(pfad):
    """→ dict(fahrzeuge={name: tank}, tanken=[...], kosten=[...], service=[...], fehler=[text])"""
    from openpyxl import load_workbook
    wb = load_workbook(pfad, data_only=True, read_only=True)
    out = dict(fahrzeuge={}, tanken=[], kosten=[], service=[], fehler=[])

    def fz(name):
        name = str(name or "").strip()
        if _norm(name) in OHNE_FAHRZEUG:
            return None
        out["fahrzeuge"].setdefault(name, None)
        return name
    try:
        for ws in wb.worksheets:
            m = re.match(r"\s*tank(?:en|buch)?[\s_-]+(.+)", ws.title, re.I)
            if m:
                name = fz(m[1])
                for nr, r in _tabelle(ws, ("datum", "km-stand", "liter", "preis/l")):
                    d, km, l, p = _datum(r["datum"]), _zahl(r["km-stand"]), _zahl(r["liter"]), _zahl(r["preis/l"])
                    if not d or not km or not l or not p or l <= 0 or p <= 0:
                        out["fehler"].append(f"{ws.title}, Zeile {nr}: Datum, km-Stand, Liter oder Preis fehlt")
                        continue
                    out["tanken"].append(dict(fahrzeug=name, datum=d, km=round(km), ml=round(l * 1000), preis=round(p * 1000),
                                              betrag=round(l * p * 100 + 1e-7), ort=r.get("ort"), land=r.get("land"),
                                              betreiber=r.get("betreiber"), notiz=r.get("notiz")))
                continue
            for nr, r in _tabelle(ws, ("fahrzeug", "kategorie", "bezeichnung", "betrag")):
                b = _zahl(r["betrag"])
                if b is None:
                    out["fehler"].append(f"{ws.title}, Zeile {nr}: Betrag fehlt ({r.get('bezeichnung') or '?'})")
                    continue
                km = _zahl(r.get("km-stand"))
                out["kosten"].append(dict(fahrzeug=fz(r["fahrzeug"]), kategorie=str(r["kategorie"] or "").strip(),
                                          text=str(r["bezeichnung"] or r["kategorie"] or "Ausgabe").strip(), betrag=round(b * 100),
                                          datum=_datum(r.get("datum")), km=round(km) if km else None, notiz=r.get("anmerkung")))
            for nr, r in _tabelle(ws, ("fahrzeug", "arbeit", "km-stand")):
                name = fz(r["fahrzeug"])
                if not name or not r["arbeit"]:
                    out["fehler"].append(f"{ws.title}, Zeile {nr}: Fahrzeug oder Arbeit fehlt")
                    continue
                km, iv = _zahl(r["km-stand"]), _zahl(r.get("intervall km"))
                out["service"].append(dict(fahrzeug=name, datum=_datum(r.get("datum")), km=round(km) if km else None,
                                           arbeit=str(r["arbeit"]).strip(), intervall_km=round(iv) if iv else None,
                                           notiz=r.get("notiz")))
            # Tankvolumen: Zeile „Tankvolumen“ unter einer Zeile mit Fahrzeugnamen
            kopf = None
            for row in ws.iter_rows(values_only=True, max_row=20):
                if row and _norm(row[0]) == "fahrzeug":
                    kopf = row
                elif kopf and row and _norm(row[0]).startswith("tankvolumen"):
                    for n, v in zip(kopf[1:], row[1:]):
                        if n and _zahl(v) and _norm(n) not in OHNE_FAHRZEUG and _norm(n) not in ("kategorien", "fahrzeuge"):
                            out["fahrzeuge"][str(n).strip()] = round(_zahl(v))
    finally:
        wb.close()
    return out


def uebernehmen(db, daten):
    """Schreibt alles in einem Schritt (ganz oder gar nicht). → dict(tanken=, kosten=, service=, vorhanden=)"""
    n = Counter(vorhanden=0, tanken=0, kosten=0, service=0)
    farben = ["#0F766E", "#2563EB", "#D97706", "#7C3AED", "#DB2777"]
    with db.con:
        ids = {}
        for i, (name, tank) in enumerate(daten["fahrzeuge"].items()):
            r = db.one("SELECT id, tank FROM fahrzeuge WHERE name=? COLLATE NOCASE", (name,))
            if r:
                ids[name] = r["id"]
                if tank and not r["tank"]:
                    db._save("fahrzeuge", dict(tank=tank), r["id"])
            else:
                ids[name] = db._save("fahrzeuge", dict(name=name, art="Auto", symbol="auto", farbe=farben[i % len(farben)], tank=tank))
        sprit = db.kategorie("Sprit")
        for t in daten["tanken"]:
            f = ids[t["fahrzeug"]]
            if db.one("SELECT 1 FROM tankungen WHERE fahrzeug_id=? AND km=? AND ml=?", (f, t["km"], t["ml"])):
                n["vorhanden"] += 1
                continue
            wo = t["betreiber"] or t["ort"]
            b = db._save("buchungen", dict(art="ausgabe", datum=t["datum"], betrag=t["betrag"], fahrzeug_id=f, km=t["km"],
                                           kategorie_id=sprit, text=f"Tanken {t['fahrzeug']}" + (f" – {wo}" if wo else ""), notiz=t["notiz"]))
            db._save("tankungen", dict(buchung_id=b, fahrzeug_id=f, **{k: t[k] for k in ("km", "ml", "preis", "ort", "land", "betreiber")}))
            n["tanken"] += 1
        # Gleiche Kosten dürfen in der Excel mehrfach vorkommen: gezählt wird, wie oft es sie schon gibt
        da = Counter((r["fahrzeug_id"], r["text"], r["m"], r["datum"]) for r in db.all(
            "SELECT fahrzeug_id, text, datum, CASE art WHEN 'einnahme' THEN -betrag ELSE betrag END m FROM buchungen"))
        for k in daten["kosten"]:
            f = ids.get(k["fahrzeug"])
            schl = (f, k["text"], k["betrag"], k["datum"])
            if da[schl] > 0:
                da[schl] -= 1
                n["vorhanden"] += 1
                continue
            ein = k["betrag"] < 0
            n_kat = _norm(k["kategorie"])
            kat = db.kategorie("Verkauf", "einnahme") if ein else db.kategorie(
                fixkosten_kategorie(k["text"]) if n_kat == "vignette & fixkosten" else KATEGORIEN.get(n_kat, k["kategorie"] or "Sonstiges"))
            rep = None
            if f and not ein and n_kat in ("wartung", "reparatur"):
                rep = db._save("reparaturen", dict(fahrzeug_id=f, name=k["text"], art="service" if n_kat == "wartung" else "reparatur", datum=k["datum"], km=k["km"], notiz=k["notiz"]))
            db._save("buchungen", dict(art="einnahme" if ein else "ausgabe", datum=k["datum"], betrag=abs(k["betrag"]), text=k["text"],
                                       kategorie_id=kat, fahrzeug_id=f, km=k["km"], notiz=k["notiz"], reparatur_id=rep,
                                       einmalig=int(_norm(k["kategorie"]) == "kauf")))
            n["kosten"] += 1
        for s in daten["service"]:
            f = ids[s["fahrzeug"]]
            if db.one("SELECT 1 FROM reparaturen r JOIN teile t ON t.reparatur_id=r.id WHERE r.fahrzeug_id=? AND t.name=? AND r.km IS ? AND r.datum IS ?",
                      (f, s["arbeit"], s["km"], s["datum"])):
                n["vorhanden"] += 1
                continue
            r = db._save("reparaturen", dict(fahrzeug_id=f, name=s["arbeit"], art="service", datum=s["datum"], km=s["km"], notiz=s["notiz"]))
            db._save("teile", dict(reparatur_id=r, name=s["arbeit"], intervall_km=s["intervall_km"]))
            n["service"] += 1
    return dict(n)
