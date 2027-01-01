"""Abrechnungen von Tankkarten einlesen: PDF mit Text, CSV oder Excel, egal von welchem Anbieter.

Eine Tankung wird nicht am Aussehen der Rechnung erkannt, sondern an den Zahlen: Liter × (Preis − Rabatt) muss den Betrag ergeben, Netto + Steuer das Brutto.
Was nicht aufgeht, wird gezeigt und nicht geraten. lesen() → Tankungen, vorschlagen() → Abgleich mit Monetly, uebernehmen() schreibt das Bestätigte.
"""
import hashlib
import re
from pathlib import Path

from . import rechnen as R
from .core import euro, zahl, zahl_lesen
from .bankimport import _csv, _iso, _sauber, _text
from .excelimport import _datum, _norm

SPRIT = re.compile(r"diesel|benzin|super|eurosuper|\bnormal\b|bleifrei|\be(5|10|85)\b|\bb7\b|\b(95|98|100)\s?(okt|roz)|\bhvo|gasoil|gasoline|petrol|unleaded|autogas|\blpg\b|\bcng\b|erdgas|v-?power|ultimate|"
                   r"maxx?motion|kraftstoff|treibstoff", re.I)
KEIN_SPRIT = re.compile(r"ad.?blue|wäsche|waschen|scheiben|motoröl|maut|vignette|gebühr|zinsen|shop", re.I)
SUMME = re.compile(r"gesamt|summe|total|zwischen|übertrag|saldo|rechnungsbetrag|zu zahlen", re.I)
LITER = r"(?:l|lt|ltr|lit|liter|litre|litres)\b\.?"
MARKEN = ("OMV", "Turmöl", "Eni", "Shell", "Avanti", "Avia", "BP", "Jet", "IQ", "Aral", "Esso", "Total", "Circle K", "Diskont", "Genol", "Lagerhaus", "Socar", "Agip", "MOL", "Orlen", "Q8", "Tamoil", "Champion", "Disk")
TAG = re.compile(r"\b(\d{1,2}[./]\d{1,2}[./](?:20)?\d{2}|20\d{2}-\d{2}-\d{2})\b")
DEZIMAL = re.compile(r"(?<![\d.,/])([-−+]?\s?\d{1,3}(?:[. ]\d{3})+,\d{1,4}|[-−+]?\d+[.,]\d{1,4})(-?)(?![\d.,/]*\d)")
SPALTEN = {"datum": ("datum", "tankdatum", "transaktionsdatum", "lieferdatum", "leistungsdatum", "belegdatum", "buchungsdatum", "date", "transaction date", "datum/zeit", "datum / uhrzeit", "datum/uhrzeit"),
           "ml": ("liter", "menge", "menge (l)", "menge in l", "menge in liter", "menge l", "quantity", "volume", "litres", "liters", "anzahl liter", "getankte liter"),
           "brutto": ("total brutto", "total brutto in eur", "brutto", "bruttobetrag", "betrag brutto", "brutto eur", "brutto in eur", "gesamtbetrag", "gesamt brutto", "gross amount", "total gross", "endbetrag"),
           "netto": ("total netto", "total netto in eur", "netto", "nettobetrag", "betrag netto", "netto eur", "netto in eur", "net amount", "total net"),
           "steuer": ("mwst betrag", "mwst", "ust", "ust betrag", "steuerbetrag", "steuer", "vat", "vat amount"), "betrag": ("betrag", "betrag eur", "betrag in eur", "betrag (eur)", "amount", "umsatz", "total", "summe"),
           "preis": ("preis", "preis/l", "preis pro liter", "literpreis", "preis je liter", "einzelpreis", "preis pro einheit", "unit price", "preis brutto"),
           "rabatt": ("rabatt", "rabatt brutto", "rabattbetrag", "nachlass", "discount"), "km": ("km", "km-stand", "km stand", "kilometerstand", "kilometer", "tachostand", "odometer", "mileage"),
           "ort": ("ort", "tankstelle", "station", "bezogen von", "standort", "stationsname", "location", "lieferstelle", "tankstellenort"), "marke": ("marke", "betreiber", "gesellschaft", "brand"),
           "produkt": ("produkt", "artikel", "ware", "warenart", "kraftstoff", "treibstoff", "sorte", "product", "produktname", "bezeichnung"),
           "karte": ("karte", "kartennummer", "kartennr", "kartennr.", "karten-nr.", "card number", "card"), "fzg": ("fahrzeug", "fahrzeugnr", "fahrzeugnr.", "fahrzeugnummer", "vehicle"),
           "kz": ("kennzeichen", "kfz kennzeichen", "kfz-kennzeichen", "license plate", "plate")}


class TankFehler(Exception):
    """Mit verständlichem Text für den Benutzer."""


# ---------------------------------------------------------------- Lesen
def pdf_text(pfad):
    """Text aller Seiten. TankFehler, wenn das PDF nur aus Bildern besteht oder sich nicht öffnen lässt."""
    from .ansicht import QPdfDocument
    if QPdfDocument is None:
        raise TankFehler("PDFs kann Monetly auf diesem Mac nicht lesen, dafür braucht es macOS 14. Gibt es die Abrechnung auch als CSV oder Excel?")
    d = QPdfDocument(None)
    try:
        f = d.load(str(pfad))
        if f == QPdfDocument.Error.IncorrectPassword:
            raise TankFehler("Dieses PDF ist mit einem Passwort geschützt.")
        if f != QPdfDocument.Error.None_:
            raise TankFehler("Dieses PDF lässt sich nicht öffnen.")
        t = "\n".join(d.getAllText(i).text() for i in range(d.pageCount()))
    finally:
        d.close()
    if len(t.strip()) < 30:
        raise TankFehler("Dieses PDF enthält nur ein Bild und keinen Text. Einzelne Tankbelege kannst du beim Tanken als Foto anhängen.")
    return t.replace("\r", "").replace("\u00a0", " ").replace("\u00ad", "-")


def lesen(pfad):
    """→ dict(tankungen=[dict(datum, km, ml, betrag, preis, rabatt, ort, betreiber, gruppe, sicher)], gruppen={schlüssel: text}, ausgelassen=[…], summe_passt=bool)
    oder None, wenn die Datei keine Tankungen enthält (z. B. ein Kontoauszug)."""
    p = Path(pfad)
    e = p.suffix.lower()
    if e == ".pdf":
        d = aus_text(pdf_text(p))
    elif e in (".xlsx", ".xlsm"):
        from openpyxl import load_workbook
        wb = load_workbook(p, data_only=True, read_only=True)
        try:
            d = aus_tabelle([list(r) for r in wb.worksheets[0].iter_rows(values_only=True)])
        finally:
            wb.close()
    elif e in (".csv", ".txt"):
        d = aus_tabelle(_csv(_text(p)))
    else:
        return None
    if not d or not d["tankungen"]:
        return None
    d["tankungen"].sort(key=lambda t: (t["datum"], t["km"] or 0))
    return d


def _tag(s):
    s = s.replace("/", ".")
    return _datum(s) or _iso(s)


def _dezimal(z):
    """[(Wert, Nachkommastellen, Anfang, Ende)]; „0,03-“ ist negativ."""
    out = []
    for m in DEZIMAL.finditer(z):
        s = m[1].replace(" ", "").replace("−", "-").replace("+", "")
        if "," in s:
            s = s.replace(".", "")
        s = s.replace(",", ".")
        out.append((-abs(float(s)) if m[2] else float(s), len(s.split(".")[1]), m.start(), m.end()))
    return out


def loesen(zahlen, menge=None):
    """Aus den Zahlen einer Zeile Liter, Betrag und Rabatt bestimmen. → dict(ml, betrag, rabatt (Cent, brutto), sicher, netto) oder None
    zahlen: [(Wert, Nachkommastellen)], menge: Liter, falls „l“ danebensteht"""
    pos = [(i, w, n) for i, (w, n) in enumerate(zahlen) if w > 0]
    geld = [(i, w) for i, w, n in pos if n == 2]
    minus = sorted({0.0} | {-w for w, _n in zahlen if w < 0})
    best = None

    def brutto(i, a):
        """(Brutto, Steuersatz), wenn Netto + Steuer = Brutto in der Zeile steht"""
        for j, t in geld:
            if j != i and 0.04 * a < t < 0.28 * a:
                for k, g in geld:
                    if k not in (i, j) and abs(a + t - g) < 0.015:
                        return g, t / a
        return None
    for i, m, n in pos:
        if (menge is not None and abs(m - menge) > 1e-9) or not 1 <= m <= 2000:
            continue
        for j, p, np_ in pos:
            if j == i or np_ < 2 or not 0.3 <= p <= 5:
                continue
            for r in minus:
                for je_liter in (True, False) if r else (True,):
                    soll = m * (p - r) if je_liter else m * p - r
                    for k, a in geld:
                        if k in (i, j) or soll <= 0 or abs(soll - a) > 0.02 + m * 0.0006:
                            continue
                        b = brutto(k, a)
                        g, satz = b or (a, 0)
                        rabatt = (r * m if je_liter else r) * (1 + satz)
                        note = (bool(b), bool(r), menge is not None, -abs(soll - a))
                        if best is None or note > best[0]:
                            best = (note, dict(ml=round(m * 1000), betrag=round(g * 100), rabatt=round(rabatt * 100), sicher=True, netto=not b))
    if best:
        return best[1]
    if menge:                                   # Liter bekannt, aber kein Literpreis: nur mit vollständigem Netto + Steuer = Brutto
        for i, a in geld:
            b = brutto(i, a)
            if b and abs(a - menge) > 1e-9 and 0.4 <= b[0] / menge <= 5:
                return dict(ml=round(menge * 1000), betrag=round(b[0] * 100), rabatt=0, sicher=False, netto=False)
    return None


def _liter(z):
    m = re.search(r"(\d+[.,]\d{1,3})\s*" + LITER, z, re.I) or re.search(r"\b" + LITER + r"\s*(\d+[.,]\d{1,3})(?![.,\d])", z, re.I)
    return float(m[1].replace(",", ".")) if m else None


def _km(z, nach, kopf_km):
    """km-Stand in einer Zeile: neben „km“ oder, wenn die Rechnung eine km-Spalte hat, die ganze Zahl gleich nach Datum und Uhrzeit."""
    m = re.search(r"(?<![\d.,])(\d{1,3}(?:\.\d{3})+|\d{2,7})\s*km\b", z, re.I) or re.search(r"\bkm(?:[- ]?stand)?\s*:?\s*(\d{1,3}(?:\.\d{3})+|\d{2,7})(?![.,\d])", z, re.I)
    if not m and kopf_km:
        m = re.match(r"\s*(?:\d{1,2}:\d{2}(?::\d{2})?\s+)?(\d{1,3}(?:\.\d{3})+|\d{3,7})(?![\d.,:])", z[nach:])
    k = int(m[1].replace(".", "")) if m else None
    return k or None


def _ort(z, von):
    """Text zwischen Datum und Produkt: Name und Ort der Tankstelle. → (Betreiber, Ort)"""
    t = z[von:]
    s = SPRIT.search(t)
    vorne = t[:s.start()] if s else t
    vorne = vorne if re.search(r"[A-Za-zÄÖÜäöü]{3}", vorne) else t[s.end():] if s else t
    d = DEZIMAL.search(vorne)
    vorne = vorne[:d.start()] if d else vorne
    vorne = re.sub(r"^\s*(?:\d{1,2}:\d{2}(?::\d{2})?\s+)?(?:[\d./-]{3,}\s*(?:km\b)?\s+)*", "", vorne, flags=re.I)
    vorne = re.sub(r"^(?:TS|Tankstelle|SB)\s+", "", vorne)
    vorne = re.sub(r"(?:\s+[A-Z])+\s*$", "", vorne.rstrip())
    if not vorne.strip():                       # steht die Tankstelle ganz hinten?
        vorne = z[max((e for _w, _n, _a, e in _dezimal(z)), default=von):].strip(" €")
        vorne = re.sub(r"^(?:EUR|l)\b", "", vorne)
    return marke_ort(vorne)


def marke_ort(t):
    t = _sauber(t).strip(" ,;|-")
    for m in MARKEN:
        k = re.match(rf"{re.escape(m)}\b[\s,:-]*", t, re.I)
        if k:
            return m, schoen(t[k.end():]) or None
    return None, schoen(t)[:60] or None


def schoen(t):
    """LINZ, HAUPTSTR. 1 → Linz, Hauptstr. 1"""
    return re.sub(r"[A-Za-zÄÖÜäöüß]+", lambda m: m[0].capitalize(), t) if t == t.upper() else t


def _schluessel(teile):
    return hashlib.sha1("|".join(teile).encode()).hexdigest()[:12]       # Kartennummern selbst merkt sich Monetly nicht


def _gruppe(k):
    """k: dict(karte, fzg, kz) → (Schlüssel, Text zum Anzeigen)"""
    text = [f"Karte …{k['karte'][-4:]}" if k.get("karte") else "", f"Fahrzeug {k['fzg']}" if k.get("fzg") else "", k.get("kz") or ""]
    return _schluessel([k.get(x) or "" for x in ("karte", "fzg", "kz")]), ", ".join(x for x in text if x)


def _kopfdaten(z, alt):
    """Zeile wie „Kartennr. … Fahrzeugnr. 2 Kennzeichen …“: gilt für alles, was darunter steht."""
    # Jeder Wert endet spätestens beim nächsten bekannten Wort, damit ein leeres Feld nicht das nächste verschluckt
    def f(muster, wert):
        m = re.search(rf"(?:{muster})\s*[:.]?\s*({wert})", z, re.I)
        return m[1].strip() if m else None
    neu = dict(karte=f(r"karten?[- ]?(?:nr|nummer|no)\.?|card (?:no|number)\.?", r"[\dXx*][\dXx* ]{3,}[\dXx*]"), fzg=f(r"fahrzeug[- ]?(?:nr|nummer)\.?|vehicle no\.?", r"[\w-]*\d[\w-]*"),
               kz=f(r"kennzeichen|license plate", r"[A-ZÄÖÜ]{1,3}[- ]?(?:\d[\dA-Z]{1,6}|[A-Z]{1,2}[- ]?\d{1,4})\b"))
    if not any(neu.values()):
        return alt
    neu = {k: re.sub(r"\s", "", v) if v and k == "karte" else v for k, v in neu.items()}
    if neu["karte"]:                            # neue Karte: nichts von der vorigen übernehmen
        return neu
    return dict(alt, **{k: v for k, v in neu.items() if v})


def aus_text(t):
    zeilen = [y for z in t.splitlines() if z.strip() for y in _trennen(_sauber(z))]
    d = _aus_zeilen(zeilen, t)
    if d["tankungen"]:
        return d
    bloecke, offen = [], None                   # manche PDFs liefern jede Zelle als eigene Zeile: von Datum zu Datum zusammenfassen
    for z in zeilen:
        if TAG.match(z):
            offen = len(bloecke)
            bloecke.append(z)
        elif offen is not None and not SUMME.search(z) and not _hat_kopfdaten(z) and len(bloecke[offen]) < 400:
            bloecke[offen] += " " + z
        else:
            offen = None
            bloecke.append(z)
    return _aus_zeilen(bloecke, t)


def _trennen(z):
    """PDFs kleben manchmal Zeilen zusammen. Steht weiter hinten noch ein Datum, beginnt dort eine neue."""
    out, ab = [], 0
    for m in TAG.finditer(z):
        if m.start() - ab > 40:
            out.append(z[ab:m.start()].strip())
            ab = m.start()
    return out + [z[ab:]]


def _hat_kopfdaten(z):
    return any(_kopfdaten(z, {}).values())


def _aus_zeilen(zeilen, ganz):
    kopf_km = bool(re.search(r"\bkm\b|kilometer", ganz, re.I))
    nur_netto = bool(re.search(r"netto|exkl|zzgl", ganz, re.I))
    out, weg, unklar, k, gruppen, summen = [], 0, [], {}, {}, set()
    for z in zeilen:
        zahlen = _dezimal(z)
        m = TAG.search(z[:40])
        if not m or SUMME.search(z[:m.start()]):
            if not m:
                k = _kopfdaten(z, k)
            if SUMME.search(z):
                summen |= {round(w * 100) for w, n, _a, _e in zahlen if n == 2}
            elif not m and len(zahlen) > 2 and (li := _liter(z)) and loesen([x[:2] for x in zahlen], li):
                unklar.append(f"ohne Datum: {z[:80]}")
            continue
        d = _tag(m[1])
        sprit, liter = SPRIT.search(z), _liter(z)
        if not d or not zahlen or not (sprit or liter):
            weg += bool(d and len(zahlen) > 1 and KEIN_SPRIT.search(z))
            continue
        if KEIN_SPRIT.search(z):
            weg += 1
            continue
        # Datum und Uhrzeit dürfen nicht als Zahl gelten
        x = loesen([(w, n) for w, n, a, _e in zahlen if a >= m.end()], liter)
        if not x or any(w < 0 and n == 2 and abs(w) * 100 >= x["betrag"] for w, n, _a, _e in zahlen):
            unklar.append(z[:90])
            continue
        marke, ort = _ort(z, m.end())
        g, text = _gruppe(k)
        gruppen[g] = text
        out.append(_tankung(x, d, _km(z, m.end(), kopf_km), marke, ort, g, nur_netto))
    return _ergebnis(out, gruppen, weg, unklar, summen)


def _tankung(x, d, km, marke, ort, g, nur_netto):
    return dict(datum=d, km=km, ml=x["ml"], betrag=x["betrag"], rabatt=x["rabatt"], preis=round(x["betrag"] * 10000 / x["ml"]), betreiber=marke, ort=ort, gruppe=g,
                sicher=x["sicher"] and not (x["netto"] and nur_netto), netto=x["netto"] and nur_netto)


def _ergebnis(out, gruppen, weg, unklar, summen):
    aus = ([f"{weg} andere Posten, zum Beispiel AdBlue oder Maut" if weg > 1 else "1 anderer Posten, zum Beispiel AdBlue oder Maut"] if weg else []) + [f"nicht verstanden: „{z}“" for z in unklar]
    return dict(tankungen=out, gruppen=gruppen, ausgelassen=aus, summe_passt=bool(out) and sum(t["betrag"] for t in out) in summen)


def aus_tabelle(z):
    """CSV und Excel: Spalten an den Überschriften erkennen. None, wenn Datum, Liter oder Betrag fehlen."""
    for nr, row in enumerate(z[:40]):
        k = [_norm(v) for v in row]
        sp = {ziel: next((k.index(n) for n in namen if n in k), None) for ziel, namen in SPALTEN.items()}
        if sp["datum"] is not None and sp["ml"] is not None and any(sp[x] is not None for x in ("brutto", "netto", "betrag")):
            break
    else:
        return None
    out, weg, unklar, gruppen = [], 0, [], {}
    for r in z[nr + 1:]:
        def f(n, r=r):
            i = sp[n]
            return r[i] if i is not None and i < len(r) and r[i] not in (None, "") else None

        def n(x):
            v = f(x)
            return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else zahl_lesen(v)
        t = str(f("datum") or "")
        d = _datum(f("datum")) or _iso(t) or (_tag(m[1]) if (m := TAG.search(t)) else None)
        li, pr = n("ml"), str(f("produkt") or "")
        if not d:
            continue
        if not li or KEIN_SPRIT.search(pr) or (pr and not SPRIT.search(pr)):
            weg += 1
            continue
        netto, steuer = n("netto"), n("steuer")
        b = n("brutto") or (netto + steuer if netto and steuer and steuer < netto * 0.3 else None) or n("betrag")
        nur_netto = not b and bool(netto)
        b = b or netto
        if li <= 0 or not b or b <= 0 or not 0.3 <= b / li <= 5:
            unklar.append(" ".join(str(v) for v in r if v not in (None, ""))[:90])
            continue
        rab = abs(n("rabatt") or 0)
        rab = rab * li if rab < 0.5 else rab    # unter 50 Cent ist es der Rabatt pro Liter
        g, text = _gruppe({x: _sauber(f(x)) for x in ("karte", "fzg", "kz")})
        gruppen[g] = text
        marke, ort = _sauber(f("marke")) or None, _sauber(f("ort"))
        if not marke:
            marke, ort = marke_ort(ort)
        km = n("km")
        out.append(_tankung(dict(ml=round(li * 1000), betrag=round(b * 100), rabatt=round(rab * 100), sicher=not nur_netto, netto=nur_netto), d, round(km) if km and km > 0 else None, marke, schoen(ort or "") or None, g, True))
    return _ergebnis(out, gruppen, weg, unklar, set())


# ---------------------------------------------------------------- Vorschlagen
def fahrzeug_raten(db, daten, g, gemerkt=None):
    """Welches Fahrzeug gehört zur Gruppe? Zuerst das gemerkte, dann das einzige, zu dem die km-Stände passen, dann das Kennzeichen. Sonst None."""
    alle = {r["id"]: r for r in db.all("SELECT id, kennzeichen FROM fahrzeuge WHERE archiv=0")}
    if gemerkt in alle:
        return gemerkt
    ts = [t for t in daten["tankungen"] if t["gruppe"] == g and t["km"]]
    passt = [i for i in alle if ts and (stand := R.aktueller_km(db, i)) and all(abs(t["km"] - stand) <= 15000 and not R.km_problem(db, i, t["datum"], t["km"]) for t in ts)]
    if len(passt) == 1:
        return passt[0]

    def kz(s):
        return re.sub(r"[^A-Z0-9]", "", (s or "").upper())
    texte = {x: kz(t.split(", ")[-1]) for x, t in daten["gruppen"].items()}
    if texte[g] and list(texte.values()).count(texte[g]) == 1:      # zwei Autos mit demselben Kennzeichen (Wechselkennzeichen): nicht raten
        treffer = [i for i, r in alle.items() if r["kennzeichen"] and kz(r["kennzeichen"]) == texte[g]]
        if len(treffer) == 1:
            return treffer[0]
    return None


def vorschlagen(db, tankungen, fahrzeuge):
    """fahrzeuge: {gruppe: fahrzeug_id oder None}. → neue Liste, ergänzt um fahrzeug_id, was ('neu'|'da'|'anders'|'ohne'), tank_id, hinweis"""
    out, belegt = [], set()
    for t in tankungen:
        t = dict(t, fahrzeug_id=fahrzeuge.get(t["gruppe"]), was="neu", tank_id=None, hinweis="")
        out.append(t)
        if not t["fahrzeug_id"]:
            t["was"], t["hinweis"] = "ohne", "Kein Fahrzeug gewählt"
            continue
        alt = next((a for a in db.all("""SELECT t.id, t.km, t.ml, t.rabatt, b.betrag, b.fremd FROM tankungen t JOIN buchungen b ON b.id=t.buchung_id WHERE t.fahrzeug_id=:f AND b.datum IS NOT NULL AND
                ((t.km=:km AND ABS(julianday(b.datum)-julianday(:d))<=7) OR (ABS(t.ml-:ml)<=60 AND ABS(julianday(b.datum)-julianday(:d))<=1)) ORDER BY ABS(t.ml-:ml)""",
                                      dict(f=t["fahrzeug_id"], km=t["km"], d=t["datum"], ml=t["ml"])) if a["id"] not in belegt), None)
        if alt:
            belegt.add(alt["id"])
            gleich = abs(alt["betrag"] - t["betrag"]) <= 1 or alt["fremd"]
            km_neu = bool(alt["km"] is None and t["km"]) and not db.one("SELECT 1 FROM tankungen WHERE fahrzeug_id=? AND km=?", (t["fahrzeug_id"], t["km"]))
            t.update(was="da" if gleich and not km_neu else "anders", tank_id=alt["id"], km=t["km"] if km_neu else alt["km"], km_neu=km_neu, betrag_neu=not gleich)
            t["hinweis"] = ". ".join(([] if gleich else [f"Eingetragen mit {euro(alt['betrag'])}, wird angepasst"]) + (["Der km-Stand wird ergänzt"] if km_neu else [])) or "Schon eingetragen"
            continue
        t["hinweis"] = hinweis(db, t)
    return out


def hinweis(db, t):
    teile = []
    if not t["km"]:
        teile.append("km-Stand fehlt, wird markiert")
    elif p := R.km_problem(db, t["fahrzeug_id"], t["datum"], t["km"]):
        teile.append(f"Passt der km-Stand? {p}")
    if t["netto"]:
        teile.append("Ist das der Betrag ohne Steuer? Bitte prüfen")
    elif not t["sicher"]:
        teile.append("Bitte prüfen")
    if t["rabatt"] > 0:
        teile.append(rabatt_text(t))
    return ". ".join(teile)


def rabatt_text(t):
    return f"{euro(t['rabatt'])} Rabatt, an der Säule {zahl((t['betrag'] + t['rabatt']) * 10 / t['ml'], 3)} €/l"


def uebernehmen(db, liste, karte=None, konto=None):
    """liste: Tankungen aus vorschlagen() mit an=True/False und voll, karte oder konto: womit bezahlt wurde. Ganz oder gar nicht. → dict(neu, angepasst)"""
    n = dict(neu=0, angepasst=0)
    liste = [t for t in liste if t["an"] and t["was"] in ("neu", "anders")]
    gesehen = set()
    for t in liste:
        if t["was"] == "neu" and t["km"]:
            wo = (t["fahrzeug_id"], t["km"])
            if wo in gesehen or db.one("SELECT 1 FROM tankungen WHERE fahrzeug_id=? AND km=?", wo):
                raise TankFehler(f"Beim km-Stand {zahl(t['km'])} gibt es für dieses Fahrzeug schon eine Tankung.")
            gesehen.add(wo)
    with db.con:
        sprit = db.kategorie("Sprit")
        for t in liste:
            if t["was"] == "anders":
                a = db.one("SELECT b.*, t.karte_id FROM buchungen b JOIN tankungen t ON t.buchung_id=b.id WHERE t.id=?", (t["tank_id"],))
                w = {}
                if t["betrag_neu"]:             # es gelten Betrag und Rabatt der Abrechnung
                    w["betrag"] = t["betrag"]
                    if a["anteil"]:
                        w["anteil"] = max(0, min(t["betrag"], a["anteil"] + t["betrag"] - a["betrag"]))
                    db.con.execute("UPDATE tankungen SET rabatt=?, preis=CAST(ROUND(?*10000.0/ml) AS INTEGER) WHERE id=?", (t["rabatt"] or None, t["betrag"] + t["rabatt"], t["tank_id"]))
                if t["km_neu"]:
                    w["km"] = t["km"]
                    db.con.execute("UPDATE tankungen SET km=? WHERE id=?", (t["km"], t["tank_id"]))
                if not a["karte_id"] and not a["konto_id"] and (karte or konto):       # noch keine Angabe, womit bezahlt wurde
                    w.update(db.zahlung(karte, konto))
                    db.con.execute("UPDATE tankungen SET karte_id=? WHERE id=?", (karte, t["tank_id"]))
                db._save("buchungen", w, a["id"])
                n["angepasst"] += 1
                continue
            name = db.wert("SELECT name FROM fahrzeuge WHERE id=?", (t["fahrzeug_id"],))
            wo = t["betreiber"] or t["ort"]
            b = db._save("buchungen", dict(art="ausgabe", datum=t["datum"], betrag=t["betrag"], text=f"Tanken {name}" + (f" – {wo}" if wo else ""), fahrzeug_id=t["fahrzeug_id"], km=t["km"],
                                           kategorie_id=sprit, **db.zahlung(karte, konto)))
            db._save("tankungen", dict(buchung_id=b, fahrzeug_id=t["fahrzeug_id"], km=t["km"], ml=t["ml"], preis=round((t["betrag"] + t["rabatt"]) * 10000 / t["ml"]), voll=int(t["voll"]), ort=t["ort"],
                                       betreiber=t["betreiber"], rabatt=t["rabatt"] or None, karte_id=karte))
            n["neu"] += 1
    return n
