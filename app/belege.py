"""Tankbelege und Tachofotos deuten. Ergebnis sind immer nur Vorschläge, hier wird nichts gespeichert.

Zuerst feste Regeln auf dem erkannten Text: Findet sich Liter × Preis = Betrag, ist das Ergebnis sicher. Nur wenn das nicht klappt und die
freiwillige KI eingerichtet ist (ki.py), liest sie das Bild. Ihre Antwort wird genauso nachgerechnet.
"""
import re
import tempfile
from datetime import date, timedelta
from pathlib import Path

from . import texterkennung as T

MARKEN = ["OMV", "Turmöl", "Eni", "Shell", "BP", "Jet", "Avanti", "Avia", "Socar", "Genol", "Lagerhaus", "Champion", "Disk", "Diskont", "Rumpold", "Leitner", "Hofer", "Circle K",
          "IQ", "Star", "Aral", "Esso", "Total", "Agip", "Orlen", "Benzina", "MOL", "Tank ONO", "EuroOil", "Robin Oil", "Petrol", "Ina", "Q8", "IP", "Tamoil", "Slovnaft"]
SPRIT = re.compile(r"diesel|nafta|motorov|super|benzin|natural|eurosuper|\bROZ\b|kraftstoff|zapfs|s[äa]ule|stojan|tank", re.I)
ZAHL = re.compile(r"(?<![\d.,])(\d{1,3}(?:[ .]\d{3})+[,.]\d{2,3}|\d{1,5}\s?[,.]\s?\d{1,3})(?![\d]|[.,]\d)")


def _z(t):
    t = re.sub(r"\s", "", t)
    i = max(t.rfind(","), t.rfind("."))
    return float(re.sub(r"[.,]", "", t[:i]) + "." + t[i + 1:]), len(t) - i - 1


def _datum(text, heute=None):
    """Jüngstes Datum auf dem Beleg, das nicht in der Zukunft und nicht älter als 3 Jahre ist."""
    heute, out = heute or date.today(), []
    for m in re.finditer(r"(?<!\d)(\d{1,2})\s?[./-]\s?(\d{1,2})\s?[./-]\s?(20\d{2}|\d{2})(?!\d)", text):
        out.append((m[3], m[2], m[1]))
    out += [m.groups() for m in re.finditer(r"(?<!\d)(20\d{2})-(\d{2})-(\d{2})(?!\d)", text)]
    gut = []
    for j, m, t in out:
        try:
            d = date(int(j) + (2000 if len(j) == 2 else 0), int(m), int(t))
        except ValueError:
            continue
        if heute - timedelta(days=1100) <= d <= heute:
            gut.append(d)
    return max(gut).isoformat() if gut else None


def _waehrung(text):
    if re.search(r"\bCZK\b|K[čcé]\b", text, re.I) and not re.search(r"(€|\bEUR\b)\s*/\s*l", text, re.I):
        return "CZK"
    for w in ("HUF", "PLN", "CHF"):
        if re.search(rf"\b{w}\b", text) and not re.search(r"€|\bEUR\b", text):
            return w
    return "EUR"


GRENZEN = {"EUR": (0.7, 3.5), "CHF": (0.7, 3.5), "CZK": (18, 75), "PLN": (3, 14), "HUF": (250, 1200)}      # glaubhafter Literpreis


def passt(liter, preis, betrag):
    """Liter × Preis = Betrag, mit etwas Luft für Rundungen"""
    return abs(liter * preis - betrag) <= max(0.011, 0.0006 * betrag)


def tankbeleg(zeilen, bekannt=(), heute=None):
    """bekannt: [(betreiber, ort)] aus früheren Tankungen. → dict oder None, wenn es kein Tankbeleg ist"""
    text = "\n".join(zeilen)
    w = _waehrung(text)
    lo, hi = GRENZEN[w]
    zahlen = []                                 # (wert, nachkommastellen, zeile, danach, davor)
    for nr, z in enumerate(zeilen):
        for m in ZAHL.finditer(z):
            x, st = _z(m[1])
            zahlen.append((x, st, nr, z[m.end():m.end() + 12].lower(), z[max(0, m.start() - 22):m.start()].lower()))
            if st == 3 and m[1].endswith("1") and not re.match(r"\s*(l\b|€|eur|kč|/)", zahlen[-1][3]):
                zahlen.append((int(x * 100 + 1e-6) / 100, 2, nr, "l", zahlen[-1][4]))      # „45,20 l“ wird oft als „45,201“ gelesen
    preise = [z for z in zahlen if lo <= z[0] <= hi and z[1] >= 2 or (w == "HUF" and lo <= z[0] <= hi)]
    liter = [z for z in zahlen if 0.5 <= z[0] <= 400 and z[1] >= 1]
    summen = [z for z in zahlen if z[0] >= 0.5 and z[1] <= 2]

    def punkte(li, p, b):
        s = 3 * (p[1] == 3) + 2 * (li[1] == 2) + (abs(li[2] - p[2]) <= 2)
        s += 3 * bool(re.match(r"\s*(l\b|ltr|lit)", li[3])) + 2 * bool(re.search(r"menge|liter|volum|množ|mnoz", li[4])) - 4 * bool(re.match(r"\s*%", li[3]))
        s += 3 * bool(re.match(r"\s*(€|eur|kč|kc|czk)?\s*/\s*l", p[3])) + 2 * bool(re.search(r"preis|cena", p[4]))
        s += 2 * bool(re.search(r"summe|total|gesamt|betrag|zahlen|celkem|eur|€|kč", b[4]))
        return s
    treffer = [(punkte(a, p, b), a[0], p[0], b[0]) for p in preise for a in liter if a is not p for b in summen if b is not p and b is not a and passt(a[0], p[0], b[0])
               and a[0] > 1]
    d = dict(waehrung=w, datum=_datum(text, heute), sicher=False, liter=None, preis=None, betrag=None)
    if treffer:
        _s, d["liter"], d["preis"], d["betrag"] = max(treffer)
        d["sicher"] = max(treffer)[0] >= 3 or bool(SPRIT.search(text))
    else:
        a = next((z for z in liter if re.match(r"\s*(l\b|ltr|lit)", z[3])), None)
        p = next((z for z in preise if re.match(r"\s*(€|eur|kč|kc|czk)?\s*/\s*l", z[3])), None) or next((z for z in preise if z[1] == 3), None)
        b = max((z for z in summen if re.search(r"summe|total|gesamt|betrag|zahlen|celkem", z[4])), default=None, key=lambda z: z[0])
        d.update(liter=a and a[0], preis=p and p[0], betrag=b and b[0])
        if sum(x is not None for x in (a, p, b)) < 2 or not SPRIT.search(text):
            return None
        if a and p and not b:
            d["betrag"] = round(a[0] * p[0], 2)
        elif a and b and not p:
            d["preis"] = round(b[0] / a[0], 3)
        elif p and b and not a:
            d["liter"] = round(b[0] / p[0], 2)
    d.update(_wo(zeilen, w, bekannt))
    return d


def _wo(zeilen, waehrung, bekannt):
    text = "\n".join(zeilen)
    kopf = "\n".join(zeilen[:14])
    d = dict(betreiber=None, ort=None, land={"CZK": "CZ", "HUF": "HU", "PLN": "PL", "CHF": "CH"}.get(waehrung))
    for be, ort in bekannt:                     # schon einmal dort getankt?
        if ort and re.search(rf"\b{re.escape(ort)}\b", text, re.I) and (not be or re.search(rf"\b{re.escape(be)}\b", text, re.I)):
            d.update(betreiber=be, ort=ort)
            break
    if not d["betreiber"]:
        d["betreiber"] = next((m for m in sorted(MARKEN, key=len, reverse=True) if re.search(rf"\b{re.escape(m)}\b", kopf, re.I if len(m) > 3 else 0)), None)
    if not d["land"]:
        d["land"] = "AT" if re.search(r"\bATU\s?\d{8}", text) else "DE" if re.search(r"\bDE\s?\d{9}\b", text) else "CZ" if re.search(r"\bCZ\s?\d{8}", text) else None
    if not d["ort"]:
        m = re.search(r"(?<!\d)(?:A[- ]?)?(\d{4})\s+([A-ZÄÖÜ][a-zäöüß]+(?:[ -](?:am|an|der|im|ob|bei|[A-ZÄÖÜ][a-zäöüß]+))*)", kopf) if d["land"] in (None, "AT", "CH", "HU") else None
        m = m or re.search(r"(?<!\d)(\d{5}|\d{3} \d{2})\s+([A-ZÁČĎÉĚÍŇÓŘŠŤÚŮÝŽÄÖÜ][^\W\d_]+(?:[ -][^\W\d_]+)?)", kopf)
        d["ort"] = re.split(r"\s{2,}", m[2])[0].strip() if m else None
    return d


def tacho(zeilen, fahrzeuge):
    """km-Stand auf einem Tachofoto. fahrzeuge: [(id, letzter km-Stand oder None)].
    Gesucht wird die Zahl, die am besten an den letzten Stand anschließt. → dict(km, fahrzeug_id, sicher) oder None"""
    zahlen = {}
    for z in zeilen:
        for m in re.finditer(r"(?<![\d,:])(\d{1,3}(?:[ .]\d{3})+|\d{3,7})(?![\d:]|,\d)\s*(km)?", z, re.I):
            n = int(re.sub(r"\D", "", m[1]))
            zahlen[n] = zahlen.get(n) or bool(m[2])
    beste = []
    for n, km in zahlen.items():
        for f, stand in fahrzeuge:
            if stand is not None and 0 <= n - stand <= 5000:
                beste.append((n - stand - (3000 if km else 0), n, f))
    if beste:
        _a, n, f = min(beste)
        return dict(km=n, fahrzeug_id=f, sicher=True)
    mit = [n for n, km in zahlen.items() if km and n >= 1000]
    return dict(km=max(mit), fahrzeug_id=None, sicher=False) if mit else None


def auswerten(datei, bekannt, fahrzeuge, mit_ki=False):
    """Ein Foto lesen (läuft im Hintergrund). → dict(art='beleg'|'tacho'|None, …, quelle='text'|'ki')"""
    from . import ki
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        bild = T.als_bild(datei, t)
        fehler = None
        try:
            zeilen = T.zeilen(T.woerter(bild))
        except T.LeseFehler as e:
            zeilen, fehler = [], e
        b = tankbeleg(zeilen, bekannt)
        k = None if b else tacho(zeilen, fahrzeuge)
        fund = dict(b, art="beleg", quelle="text") if b else dict(k, art="tacho", quelle="text") if k else None
        if mit_ki and not (fund and fund["sicher"]):
            aus_ki = ki_pruefen(ki.beleg_lesen(bild), zeilen, bekannt, fahrzeuge)
            if aus_ki and (aus_ki["sicher"] or not fund):
                fund = aus_ki
        if fund:
            return fund
        if fehler:
            raise fehler
    return dict(art=None)


def _ki_zahl(v):
    """„45,20 l“, „1.639“ oder 45.2 → float; das letzte Trennzeichen ist das Komma"""
    m = re.search(r"\d[\d.,]*", str(v if v is not None else ""))
    t = m[0].rstrip(".,") if m else ""
    x = _z(t)[0] if re.search(r"[.,]", t) else float(t) if t else 0
    return x if x > 0 else None


def ki_pruefen(a, zeilen, bekannt, fahrzeuge):
    """Antwort der KI nachrechnen; Unglaubhaftes fliegt raus."""
    a = {k: "" if isinstance(v, str) and v.strip().lower() in ("leer", "null", "none", "unbekannt", "-") else v for k, v in a.items()}
    if a.get("art") == "tacho" and a.get("km_stand"):
        n = int(a["km_stand"])
        nah = [(n - s, f) for f, s in fahrzeuge if s is not None and 0 <= n - s <= 5000]
        if nah:
            return dict(art="tacho", km=n, fahrzeug_id=min(nah)[1], sicher=True, quelle="ki")
        return dict(art="tacho", km=n, fahrzeug_id=None, sicher=False, quelle="ki") if 0 < n < 3_000_000 else None
    if a.get("art") != "tankbeleg":
        return None
    w = str(a.get("waehrung") or "EUR").upper()
    w = {"€": "EUR", "KČ": "CZK", "KC": "CZK"}.get(w, w)
    w = w if w in GRENZEN else "EUR"
    li, p, b = (_ki_zahl(a.get(k)) for k in ("liter", "preis_pro_liter", "betrag"))
    if p and p > GRENZEN[w][1] and GRENZEN[w][0] <= p / 1000 <= GRENZEN[w][1]:
        p /= 1000                               # Komma übersehen: 1639 statt 1,639
    if p and not GRENZEN[w][0] <= p <= GRENZEN[w][1]:
        p = None
    sicher = bool(li and p and b and passt(li, p, b))
    if sum(x is not None for x in (li, p, b)) < 2:
        return None
    if not p:
        p = round(b / li, 3)
    li, b = li or round(b / p, 2), b or round(li * p, 2)
    d = dict(art="beleg", quelle="ki", waehrung=w, liter=li, preis=p, betrag=b, sicher=sicher, datum=_datum(str(a.get("datum") or "")) or _datum("\n".join(zeilen)))
    d.update(_wo(zeilen + [str(a.get("tankstelle") or ""), str(a.get("ort") or "")], w, bekannt))
    for k, q in (("betreiber", "tankstelle"), ("ort", "ort")):
        d[k] = d[k] or (str(a.get(q) or "").strip()[:40] or None)
    return d


def bekannte_orte(db):
    return [(r["betreiber"], r["ort"]) for r in db.all("SELECT betreiber, ort, COUNT(*) n FROM tankungen WHERE ort IS NOT NULL GROUP BY betreiber, ort ORDER BY n DESC")]


def lesbar(datei):
    return Path(datei).suffix.lower() in T.LESBAR
