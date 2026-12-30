"""Spritpreise: Tagesmedian je Bundesland, rückwirkend ab 9. März 2026.

Quelle: Spritpreisverlauf (spritpreisverlauf.at), Datenbasis E-Control, Lizenz CC BY 4.0. Die Quellenangabe muss in der Oberfläche
sichtbar bleiben. Die Schnittstelle der E-Control selbst ist nicht für andere Programme freigegeben und wird deshalb NICHT abgefragt.
Geladen wird höchstens einmal am Tag eine Datei mit allen Tagen; verpasste Tage füllen sich dadurch von selbst.
"""
import csv
import io
import urllib.request
from datetime import date

URL = "https://spritpreisverlauf.at/daten/spritpreise-oesterreich-taeglich.csv"
QUELLE = "Spritpreisverlauf (spritpreisverlauf.at), Datenbasis E-Control, CC BY 4.0"
QUELLE_LINK = "https://spritpreisverlauf.at/spritpreis-report"
GEBIETE = ["Oberösterreich", "Österreich", "Burgenland", "Kärnten", "Niederösterreich", "Salzburg", "Steiermark", "Tirol", "Vorarlberg", "Wien"]
SORTEN = {"diesel": "Diesel", "super95": "Super 95"}


def laden():
    from .core import VERSION
    req = urllib.request.Request(URL, headers={"User-Agent": f"Monetly/{VERSION} (+https://github.com/JakobTraxler/Monetly)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return lesen(r.read(20_000_000).decode("utf-8-sig"))


def lesen(text):
    """CSV → [(datum, sorte, gebiet, median, min, max)] in Zehntel-Cent. Unbrauchbare Zeilen werden ausgelassen."""
    out = []
    for z in csv.DictReader(io.StringIO(text)):
        try:
            d = date.fromisoformat(z["datum"]).isoformat()
            m, lo, hi = (round(float(z[k]) * 1000) for k in ("median_eur", "min_eur", "max_eur"))
        except (KeyError, TypeError, ValueError):
            continue
        if z.get("kraftstoff") in SORTEN and z.get("gebiet") and 300 < m < 6000:
            out.append((d, z["kraftstoff"], z["gebiet"], m, lo, hi))
    if not out:
        raise ValueError("Die Spritpreise ließen sich nicht lesen")
    return out


def speichern(db, zeilen):
    with db.con:
        db.con.executemany("INSERT OR REPLACE INTO spritpreise VALUES(?,?,?,?,?,?)", zeilen)
    return len(zeilen)
