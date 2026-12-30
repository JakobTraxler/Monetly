"""Import der Finanz-Excel: Gehaltsliste, Gehaltssprünge, Fixkosten, Sparraten, Beiträge anderer und Kontenlisten.

Blöcke werden an ihren Überschriften erkannt. lesen() liefert nur Vorschläge; was übernommen wird, entscheidet der Benutzer in der
Vorschau (dialoge_geld.FinanzImportDialog). Die Excel wird nie verändert.
"""
import re
from datetime import date

from .core import zahl_lesen
from .excelimport import _datum, _norm, _zahl

ARTEN = {"fix": "Fixkosten", "budget": "Budget", "sparen": "Sparrate", "gehalt": "Regelmäßiges Einkommen", "mitzahler": "Zahlt jemand dazu"}
BUDGETS = {"treibstoff": "Sprit", "sprit": "Sprit", "tanken": "Sprit", "essen": "Lebensmittel", "lebensmittel": "Lebensmittel", "einkaufen": "Lebensmittel"}
KATEGORIEN = [("versicherung", "Versicherung"), ("wohnung", "Wohnen"), ("miete", "Wohnen"), ("strom", "Wohnen"), ("wärme", "Wohnen"), ("internet", "Handy & Internet"),
              ("handy", "Handy & Internet"), ("pickerl", "Fahrzeug: Wartung"), ("reifen", "Fahrzeug: Zubehör"), ("vignette", "Vignette & Maut")]
MONATSNAMEN = ["jänner", "februar", "märz", "april", "mai", "juni", "juli", "august", "september", "oktober", "november", "dezember"]
SONDER = ("urlaubsgeld", "weihnachtsgeld", "bonus", "prämie")


def kategorie_fuer(name):
    n = _norm(name)
    return next((k for w, k in KATEGORIEN if w in n), "Abos & Mitgliedschaften")


def _block(z, r, c, notiz=False):
    """Zeilen (Name, Betrag) unter einer Überschrift, bis zwei leere Namen hintereinander oder eine neue Überschrift kommt."""
    leer = 0
    for i in range(r + 1, len(z)):
        n = z[i][c] if c < len(z[i]) else None
        if n in (None, ""):
            leer += 1
            if leer == 2:
                return
            continue
        leer = 0
        b = z[i][c + 1] if c + 1 < len(z[i]) else None
        if isinstance(b, str) and zahl_lesen(b) is None:
            if _norm(b) == "wert":
                continue
            return
        w = _zahl(b)
        if w is not None:
            yield str(n).strip(), round(w * 100), (str(z[i][c + 2]).strip() if notiz and c + 2 < len(z[i]) and z[i][c + 2] else None)


def _monat(name):
    n = _norm(name)
    return next((i for i, m in enumerate(MONATSNAMEN, 1) if m in n), None)


def lesen(pfad):
    """→ dict(gehalt=[…], grund=[…], posten=[…], konten=[…])"""
    from openpyxl import load_workbook
    wb = load_workbook(pfad, data_only=True, read_only=True)
    d = dict(gehalt=[], grund=[], posten=[], konten=[])
    listen = {}
    try:
        for ws in wb.worksheets:
            z = [list(r) for r in ws.iter_rows(values_only=True)]
            for r, row in enumerate(z):
                k = [_norm(v) for v in row]
                if {"datum", "brutto", "netto"} <= set(k):
                    sp = {n: k.index(n) for n in ("datum", "brutto", "netto")}
                    sp["notiz"] = k.index("notiz") if "notiz" in k else None
                    for x in z[r + 1:]:
                        dt, n = _datum(x[sp["datum"]]), _zahl(x[sp["netto"]])
                        if dt and n:
                            b = _zahl(x[sp["brutto"]])
                            d["gehalt"].append(dict(datum=dt, brutto=round(b * 100) if b else None, netto=round(n * 100),
                                                    notiz=str(x[sp["notiz"]] or "").strip() or None if sp["notiz"] is not None else None))
                for c, t in enumerate(k):
                    if "sprünge" in t:
                        for x in z[r + 1:]:
                            ab, b, n = _datum(x[c]), _zahl(x[c + 1]), _zahl(x[c + 2]) if c + 2 < len(x) else None
                            if ab and b:
                                d["grund"].append(dict(ab=ab, brutto=round(b * 100), netto=round(n * 100) if n else None))
                    elif re.match(r"fix ?kosten monat", t):
                        for n, b, _x in _block(z, r, c):
                            if not _norm(n).startswith("jährliche"):
                                bud = BUDGETS.get(_norm(n))
                                d["posten"].append(dict(name=n, betrag=b, art="budget" if bud else "fix", rhythmus=1, monat=None, an=True, ziel=bud,
                                                        hinweis="Als Budget, damit einzelne Tankungen und Einkäufe nicht doppelt zählen" if bud else ""))
                    elif re.match(r"fix ?kosten jahr", t):
                        for n, b, _x in _block(z, r, c):
                            m = _monat(n)
                            name = re.sub(r"\s*\([^)]*\)", "", n) if m else n
                            d["posten"].append(dict(name=name, betrag=b, art="fix", rhythmus=12, monat=m, an=True, ziel=None,
                                                    hinweis="" if m else "In welchem Monat wird bezahlt?"))
                    elif t == "einnahmen":
                        for n, b, _x in _block(z, r, c):
                            g = "gehalt" in _norm(n)
                            d["posten"].append(dict(name=n, betrag=b, art="gehalt" if g else "mitzahler", rhythmus=1, monat=None, an=True, ziel=None, hinweis=""))
                    elif t == "bleibt über":
                        for n, b, x in _block(z, r, c, True):
                            if not _norm(n).startswith("fixkosten"):
                                d["posten"].append(dict(name=n, betrag=b, art="sparen", rhythmus=1, monat=None, an=True, ziel=None, hinweis=x or ""))
                    elif t.endswith(" konto") and any("wert" in [_norm(v) for v in q] for q in z[r + 1:r + 4]):
                        name = str(row[c]).strip()
                        d["konten"].append(name)
                        listen[name] = [(n, b) for n, b, _x in _block(z, next(i for i in range(r + 1, r + 4) if "wert" in [_norm(v) for v in z[i]]), c)]
    finally:
        wb.close()
    _konten_zuordnen(d, listen)
    _mitzahler_zuordnen(d)
    return d


def _worte(t):
    return {w for w in re.findall(r"[a-zäöüß0-9]{3,}", _norm(t))}


def _konten_zuordnen(d, listen):
    """Welche Fixzahlung läuft über welches Konto? Erst gleicher Name, dann fast gleicher Betrag. Übriges wird nur zum Anhaken angeboten."""
    for konto, liste in listen.items():
        for n, b in liste:
            frei = [p for p in d["posten"] if p["art"] in ("fix", "sparen", "budget") and not p.get("konto") and p["rhythmus"] == 1]
            t = next((p for p in frei if _norm(p["name"]) == _norm(n)), None) or next(
                (p for p in frei if _worte(p["name"]) & _worte(n) and abs(p["betrag"] - b) <= max(50, b * 0.02)), None) or next(
                (p for p in frei if abs(p["betrag"] - b) <= 30), None)
            if t:
                t["konto"] = konto
                if t["betrag"] != b:
                    t["hinweis"] = (t["hinweis"] + " · " if t["hinweis"] else "") + f"In der Liste „{konto}“ stehen {b / 100:.2f} €".replace(".", ",")
            else:
                bud = BUDGETS.get(_norm(n))
                d["posten"].append(dict(name=n, betrag=b, art="budget" if bud else "sparen", rhythmus=1, monat=None, an=False, ziel=bud, konto=konto,
                                        hinweis=f"Steht nur in der Liste „{konto}“"))


def _mitzahler_zuordnen(d):
    fix = [p for p in d["posten"] if p["art"] == "fix"]
    for p in d["posten"]:
        if p["art"] == "mitzahler":
            t = next((f for f in fix if _worte(f["name"]) & _worte(p["name"])), None)
            if not t and "miete" in _norm(p["name"]):
                t = next((f for f in fix if "wohnung" in _norm(f["name"])), None)
            p["ziel"], p["hinweis"] = (t["name"] if t else None), "" if t else "Bei welcher Zahlung? Bitte auswählen"
            p["an"] = bool(t)


def ist_sonder(z):
    n = _norm(z["notiz"])
    return any(s in n for s in SONDER)


def auffaellig(gehalt):
    """Monate, bei denen etwas nicht zusammenpasst (nur zur Information)."""
    return [g["datum"] for g in gehalt if g["brutto"] and g["netto"] > g["brutto"]]


def uebernehmen(db, d, heute=None):
    """Schreibt alles Angehakte in einem Schritt. posten braucht: name, betrag, art, rhythmus, monat, konto, ziel, person. → Zählung"""
    from . import rechnen as R
    heute = heute or date.today()
    n = dict(gehalt=0, posten=0, vorhanden=0)
    erster = (heute.replace(day=1).replace(year=heute.year + (heute.month == 12), month=heute.month % 12 + 1)).isoformat()
    with db.con:
        for g in d["gehalt"]:
            if db.one("SELECT 1 FROM buchungen WHERE art='einnahme' AND datum=? AND betrag=?", (g["datum"], g["netto"])):
                n["vorhanden"] += 1
                continue
            zivil = any(w in _norm(g["notiz"]) for w in ("zivil", "bundesheer"))
            kat = "Zivildienst / Bundesheer" if zivil else "Gehalt"
            db._save("buchungen", dict(art="einnahme", datum=g["datum"], betrag=g["netto"], brutto=g["brutto"], text="Zivildienst" if zivil else "Gehalt",
                                       notiz=g["notiz"], sonder=int(ist_sonder(g)), kategorie_id=db.kategorie(kat, "einnahme")))
            n["gehalt"] += 1
        for g in d["grund"]:
            db.con.execute("INSERT OR REPLACE INTO grundgehalt(ab,brutto,netto) VALUES(?,?,?)", (g["ab"], g["brutto"], g["netto"]))
        konten, fix = {}, {}

        def konto(name):
            if name and name not in konten:
                konten[name] = db.wert("SELECT id FROM konten WHERE name=?", (name,)) or db._save("konten", dict(
                    name=name, symbol="bank", farbe="#2563eb", seit=heute.isoformat()))
            return konten.get(name)
        for p in sorted((p for p in d["posten"] if p["an"]), key=lambda p: p["art"] == "mitzahler"):
            if p["art"] == "budget":
                db.con.execute("UPDATE kategorien SET budget=? WHERE id=?", (p["betrag"], db.kategorie(p.get("ziel") or p["name"])))
                n["posten"] += 1
                continue
            if p["art"] == "mitzahler":
                f = fix.get(p["ziel"]) or db.wert("SELECT id FROM fixkosten WHERE name=? AND art='ausgabe'", (p["ziel"],))
                if f:
                    db.con.execute("INSERT OR REPLACE INTO fix_mitzahler VALUES(?,?,?)", (f, R.person(db, p.get("person") or "Mitzahler"), p["betrag"]))
                    db.con.execute("UPDATE fixkosten SET anteil=MAX(0, betrag-(SELECT SUM(betrag) FROM fix_mitzahler WHERE fixkosten_id=fixkosten.id)) WHERE id=?", (f,))
                    n["posten"] += 1
                continue
            art = {"fix": "ausgabe", "sparen": "sparen", "gehalt": "einnahme"}[p["art"]]
            alt = db.wert("SELECT id FROM fixkosten WHERE name=? AND art=?", (p["name"], art))
            if alt:
                fix[p["name"]] = alt
                n["vorhanden"] += 1
                continue
            naechste = erster
            if p["rhythmus"] == 12 and p.get("monat"):
                j = heute.year + (p["monat"] <= heute.month)
                naechste = date(j, p["monat"], 1).isoformat()
            i = db._save("fixkosten", dict(
                name=p["name"], art=art, betrag=p["betrag"], rhythmus=1 if p["rhythmus"] == 12 else p["rhythmus"], einheit="jahr" if p["rhythmus"] == 12 else "monat",
                naechste=naechste, tag=1, konto_id=konto(p.get("konto")), notiz=p["hinweis"] if art == "sparen" and p["hinweis"] and "Liste „" not in p["hinweis"] else None,
                kategorie_id=db.kategorie("Gehalt", "einnahme") if art == "einnahme" else db.kategorie(kategorie_fuer(p["name"])) if art == "ausgabe" else None))
            R.preis_merken(db, i, p["betrag"], heute.isoformat())
            fix[p["name"]] = i
            n["posten"] += 1
    return n
