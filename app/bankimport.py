"""Kontoauszug einlesen und mit Monetly abgleichen.

Erkannt werden CSV und Excel mit Überschriften (George, ELBA, N26 …), der Transaktionsexport von Trade Republic (mit Käufen und Dividenden), CAMT-XML und OFX.
lesen() → Umsätze, vorschlagen() → was damit geschehen soll, uebernehmen() schreibt das Bestätigte in einem Schritt.
Jeder Umsatz bekommt eine Kennung (buchungen.bank_id, je Konto „k<id>:<kennung>“). Dadurch wird beim nächsten Import nichts doppelt gebucht.
"""
import csv
import hashlib
import io
import re
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import date
from pathlib import Path

from . import rechnen as R
from .core import zahl_lesen
from .excelimport import _datum, _norm

SPALTEN = {"datum": ("buchungsdatum", "buchungstag", "booking date", "datum", "date", "buchung", "durchgeführt am", "completed date", "valutadatum", "valuta"),
           "betrag": ("betrag", "amount", "betrag (eur)", "amount (eur)", "betrag eur", "betrag in eur", "umsatz", "umsatz in eur"),
           "partner": ("partnername", "partner name", "partner", "auftraggeber/empfänger", "empfänger/auftraggeber", "beguenstigter/zahlungspflichtiger", "begünstigter/zahlungspflichtiger",
                       "zahlungsempfänger", "empfänger", "name", "payee"),
           "zweck": ("buchungs-details", "buchungsdetails", "verwendungszweck", "zahlungsreferenz", "payment reference", "buchungstext", "buchungs-info", "buchungsinfo", "umsatztext", "text",
                     "beschreibung", "description", "details"),
           "saldo": ("saldo", "kontostand", "balance", "saldo nach buchung"), "waehrung": ("währung", "waehrung", "currency", "whrg."),
           "soll": ("soll", "belastung", "ausgang"), "haben": ("haben", "gutschrift", "eingang")}
MCC = {"5411": "Lebensmittel", "5499": "Lebensmittel", "5812": "Essen gehen", "5814": "Essen gehen", "5813": "Essen gehen", "5541": "Sprit", "5542": "Sprit", "5912": "Gesundheit",
       "5651": "Kleidung", "5691": "Kleidung", "5661": "Kleidung", "7011": "Reisen", "4511": "Reisen", "4112": "Reisen", "5200": "Werkstatt & Hobby", "5251": "Werkstatt & Hobby"}
WORTE = [("Lebensmittel", r"\bbilla|\bspar\b|eurospar|interspar|\bhofer\b|\blidl\b|\bpenny\b|unimarkt|nah.?&.?frisch|\bbipa\b|\bdm\b|bäcker|baecker|metzger|fleischhauer"),
         ("Sprit", r"\bomv\b|turmöl|turmoel|\beni\b|\bshell\b|\bavanti\b|\bavia\b|tankstelle|\bjet tank|benzina|circle k"),
         ("Essen gehen", r"mcdonald|burger king|\bkfc\b|pizz|restaurant|gasthaus|gasthof|cafe|café|lieferando|foodora"),
         ("Versicherung", r"versicherung|uniqa|generali|allianz|wüstenrot|wiener städt"), ("Handy & Internet", r"\ba1\b|magenta|\bdrei\b|\bhot\b|spusu|liwest"),
         ("Abos & Mitgliedschaften", r"spotify|netflix|disney|paramount|amazon prime|öamtc|oeamtc|alpenverein|icloud|apple\.com/bill"), ("Vignette & Maut", r"asfinag|vignette|maut"),
         ("Werkstatt & Hobby", r"hornbach|\bobi\b|bauhaus|lagerhaus|hagebau|3djake|bambu"), ("Reisen", r"\böbb\b|oebb|westbahn|booking\.com|\bhotel\b|airbnb|ryanair|austrian"),
         ("Gesundheit", r"apotheke|\bdr\.|ordination"), ("Kleidung", r"zalando|\bh&m\b|c&a|about you|intersport|hervis|schuhhaus|deichmann")]
TR_ART = {"BUY": "kauf", "SELL": "verkauf", "DIVIDEND": "dividende", "DISTRIBUTION": "dividende", "INTEREST_PAYMENT": "zinsen"}
TR_EIGEN = {"CUSTOMER_INBOUND", "CUSTOMER_INPAYMENT", "TRANSFER_IN", "TRANSFER_OUT", "CUSTOMER_OUTBOUND"}


class BankFehler(Exception):
    """Mit verständlichem Text für den Benutzer."""


# ---------------------------------------------------------------- Lesen
def _text(pfad):
    b = Path(pfad).read_bytes()
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return b.decode("utf-16")
    try:
        return b.decode("utf-8-sig")
    except UnicodeDecodeError:
        return b.decode("cp1252", "replace")


def _csv(text):
    probe = [z for z in text.splitlines() if z.strip()][:40]
    tr = max(";,\t|", key=lambda t: sum(min(len(r), 40) for r in csv.reader(probe, delimiter=t) if len(r) > 2))
    return [r for r in csv.reader(io.StringIO(text), delimiter=tr)]


def lesen(pfad):
    """→ dict(bank, umsaetze=[dict(datum, betrag, text, zweck, id, …)], saldo=(datum, cent) oder None, ausgelassen=[text])"""
    p = Path(pfad)
    e = p.suffix.lower()
    if e == ".pdf":
        raise BankFehler("Aus einem PDF lässt sich ein Kontoauszug nicht zuverlässig lesen. Bitte lade die Umsätze als CSV herunter: in George über die Umsatzliste → Exportieren, bei "
                         "Trade Republic unter Profil → Kontoauszüge → Transaktionsexport.")
    if e in (".xlsx", ".xlsm"):
        from openpyxl import load_workbook
        wb = load_workbook(p, data_only=True, read_only=True)
        try:
            d = _tabelle([list(r) for r in wb.worksheets[0].iter_rows(values_only=True)])
        finally:
            wb.close()
    else:
        t = _text(p)
        if "<OFX>" in t.upper()[:4000]:
            d = _ofx(t)
        elif t.lstrip()[:1] == "<":
            d = _camt(t)
        else:
            d = _tabelle(_csv(t))
    if not d["umsaetze"]:
        raise BankFehler("In dieser Datei wurden keine Umsätze gefunden. Gebraucht werden mindestens Datum, Betrag und ein Text.")
    zahl = Counter()
    for u in d["umsaetze"]:
        if not u.get("id"):                     # keine Kennung der Bank: aus dem Inhalt, gleiche Umsätze am selben Tag durchgezählt
            s = f"{u['datum']}|{u['betrag']}|{_norm(u['text'])}|{_norm(u.get('zweck'))}"
            zahl[s] += 1
            u["id"] = hashlib.sha1(f"{s}|{zahl[s]}".encode()).hexdigest()[:16]
    d["umsaetze"].sort(key=lambda u: u["datum"])
    d.setdefault("saldo", None)
    d.setdefault("ausgelassen", [])
    return d


def _tabelle(z):
    for nr, row in enumerate(z[:40]):
        k = [_norm(v) for v in row]
        if {"datetime", "category", "type", "amount"} <= set(k):
            return _trade_republic(k, z[nr + 1:])
        sp = {}
        for ziel, namen in SPALTEN.items():
            sp[ziel] = next((k.index(n) for n in namen if n in k), None)
        if sp["datum"] is not None and (sp["betrag"] is not None or sp["soll"] is not None):
            return _allgemein(sp, z[nr + 1:])
    return _allgemein(_raten(z), z)


def _raten(z):
    """Datei ohne Überschriften: Spalten am Inhalt erkennen."""
    z = [r for r in z if len(r) > 2][:60]
    sp = dict.fromkeys(SPALTEN)
    if not z:
        raise BankFehler("Diese Datei sieht nicht nach einem Kontoauszug aus.")
    n = min(len(r) for r in z)

    def anteil(i, fn):
        return sum(bool(fn(r[i])) for r in z) / len(z)
    sp["datum"] = next((i for i in range(n) if anteil(i, _datum) > 0.8), None)
    sp["betrag"] = next((i for i in range(n) if anteil(i, lambda v: re.fullmatch(r"\s*[+\-−]?[\d.]*\d,\d{2}\s*", str(v or "")) or isinstance(v, float)) > 0.8), None)
    texte = [i for i in range(n) if i not in (sp["datum"], sp["betrag"]) and anteil(i, _datum) < 0.5]
    sp["zweck"] = max(texte, key=lambda i: sum(len(str(r[i] or "")) for r in z), default=None)
    if sp["datum"] is None or sp["betrag"] is None:
        raise BankFehler("Die Spalten Datum und Betrag wurden nicht erkannt. Am besten als CSV mit Überschriften herunterladen.")
    return sp


def _allgemein(sp, zeilen):
    def c(v):
        x = float(v) if isinstance(v, (int, float)) else zahl_lesen(v)
        return None if x is None else round(x * 100)
    out, saldo, weg = [], None, 0
    for r in zeilen:
        def f(k):
            i = sp.get(k)
            return r[i] if i is not None and i < len(r) else None
        d = _datum(f("datum")) or _iso(f("datum"))
        b = c(f("betrag")) if sp.get("betrag") is not None else None
        if b is None and (sp.get("soll") is not None or sp.get("haben") is not None):
            b = abs(c(f("haben")) or 0) - abs(c(f("soll")) or 0)
        if not d or not b:
            continue
        if str(f("waehrung") or "EUR").strip().upper() not in ("EUR", "€", ""):
            weg += 1
            continue
        partner, zweck = _sauber(f("partner")), _sauber(f("zweck"))
        out.append(dict(datum=d, betrag=b, text=partner or _kurz(zweck) or "Umsatz", zweck=zweck if zweck != partner else ""))
        s = c(f("saldo"))
        if s is not None and (saldo is None or d > saldo[0]):
            saldo = (d, s)
    return dict(bank="Kontoauszug", umsaetze=out, saldo=saldo, ausgelassen=[f"{weg} Umsätze in Fremdwährung"] if weg else [])


def _iso(v):
    m = re.match(r"\s*(\d{4})-(\d{2})-(\d{2})", str(v or ""))
    k = re.fullmatch(r"\s*(\d{1,2})\.(\d{1,2})\.(\d{2})\s*", str(v or ""))
    try:
        return date(int(m[1]), int(m[2]), int(m[3])).isoformat() if m else date(2000 + int(k[3]), int(k[2]), int(k[1])).isoformat() if k else None
    except ValueError:
        return None


def _sauber(v):
    return re.sub(r"\s+", " ", str(v or "")).strip()


def _kurz(t):
    """Aus einem langen Banktext den lesbaren Anfang nehmen (ohne Kartennummern, Zeiten und Kürzel)."""
    t = re.sub(r"\b(POS|KARTENZAHLUNG|DEBITKARTE|BANKOMAT|SB-?EINKAUF|LASTSCHRIFT|SEPA|AT\d{18}|[A-Z]{2}/\d{6,}.*)\b", " ", t, flags=re.I)
    t = re.sub(r"\b\d{2}[.:]\d{2}([.:]\d{2,4})?\b|\bK\d+\b|\bUM\b|\b\d{4,}\b", " ", t)
    return _sauber(t)[:60].strip(" ,;/-")


def _trade_republic(k, zeilen):
    out, weg, i = [], Counter(), {n: j for j, n in enumerate(k)}

    def z(r, n):
        try:
            return float(str(r[i[n]]).replace(" ", "")) if n in i and i[n] < len(r) and str(r[i[n]] or "").strip() else 0.0
        except ValueError:
            return 0.0

    def t(r, n):
        return _sauber(r[i[n]]) if n in i and i[n] < len(r) else ""
    for r in zeilen:
        d = _iso(t(r, "date")) or _iso(t(r, "datetime"))
        art = t(r, "type").upper()
        if not d:
            continue
        geld = round((z(r, "amount") + z(r, "fee") + z(r, "tax")) * 100)
        if not geld or t(r, "category").upper() in ("CORPORATE_ACTION", "DELIVERY"):
            if art:
                weg[art] += 1
            continue
        if (t(r, "currency") or "EUR").upper() != "EUR":
            weg["Fremdwährung"] += 1
            continue
        name = t(r, "name") or t(r, "counterparty_name") or _kurz(t(r, "description")) or art.replace("_", " ").capitalize()
        u = dict(datum=d, betrag=geld, text=name, zweck=t(r, "payment_reference") or t(r, "description"), id=t(r, "transaction_id"), mcc=t(r, "mcc_code"), eigen=art in TR_EIGEN)
        if art in TR_ART:
            u.update(wert_art=TR_ART[art], isin=t(r, "symbol").upper(), papier=t(r, "name"), stueck=abs(z(r, "shares")) or None, klasse=t(r, "asset_class").upper())
            if TR_ART[art] in ("dividende", "zinsen") and z(r, "tax"):
                u["brutto"] = round(z(r, "amount") * 100)
        out.append(u)
    aus = [f"{n} × {a.replace('_', ' ').lower()}" for a, n in weg.items()]
    return dict(bank="Trade Republic", umsaetze=out, ausgelassen=aus)


def _camt(t):
    if "<!DOCTYPE" in t[:2000].upper() or "<!ENTITY" in t.upper():
        raise BankFehler("Diese XML-Datei ist kein Kontoauszug.")
    try:
        w = ET.fromstring(t.encode("utf-8") if "encoding" in t[:80] else t)
    except ET.ParseError as e:
        raise BankFehler("Diese XML-Datei ist beschädigt.") from e
    for x in w.iter():
        x.tag = x.tag.split("}")[-1]
    out, saldo = [], None

    def g(x, *pfade):
        return next((_sauber(y.text) for p in pfade for y in [x.find(p)] if y is not None and y.text), "")
    for n in w.iter("Ntry"):
        b = zahl_lesen(g(n, "Amt"))
        d = _iso(g(n, "BookgDt/Dt", "BookgDt/DtTm", "ValDt/Dt"))
        if not b or not d:
            continue
        ein = g(n, "CdtDbtInd") == "CRDT"
        pt = "Dbtr" if ein else "Cdtr"
        zweck = " ".join(_sauber(u.text) for u in n.iter("Ustrd"))
        out.append(dict(datum=d, betrag=round(float(g(n, "Amt")) * 100) * (1 if ein else -1), zweck=zweck, id=g(n, "AcctSvcrRef"),
                        text=g(n, f".//RltdPties/{pt}/Nm", f".//RltdPties/{pt}/Pty/Nm") or _kurz(zweck or g(n, "AddtlNtryInf")) or "Umsatz"))
    for x in w.iter("Bal"):
        if g(x, "Tp/CdOrPrtry/Cd") == "CLBD":
            saldo = (_iso(g(x, "Dt/Dt")), round(float(g(x, "Amt")) * 100) * (1 if g(x, "CdtDbtInd") == "CRDT" else -1))
    return dict(bank="Kontoauszug", umsaetze=out, saldo=saldo)


def _ofx(t):
    out = []
    for m in re.finditer(r"<STMTTRN>(.*?)(?=<STMTTRN>|</BANKTRANLIST>|$)", t, re.S | re.I):
        f = {k.upper(): _sauber(v) for k, v in re.findall(r"<(\w+)>([^<\r\n]*)", m[1])}
        d = f.get("DTPOSTED", "")
        try:
            out.append(dict(datum=date(int(d[:4]), int(d[4:6]), int(d[6:8])).isoformat(), betrag=round(float(f["TRNAMT"].replace(",", ".")) * 100), text=f.get("NAME") or _kurz(f.get("MEMO", ""))
                            or "Umsatz", zweck=f.get("MEMO", ""), id=f.get("FITID", "")))
        except (KeyError, ValueError):
            continue
    return dict(bank="Kontoauszug", umsaetze=out)


# ---------------------------------------------------------------- Vorschlagen
def _tage(a, b):
    return (date.fromisoformat(a) - date.fromisoformat(b)).days


def _worte(t):
    return {w for w in re.findall(r"[a-zäöüß]{3,}", _norm(t))} - {"gmbh", "und", "der", "die", "das", "sagt", "danke", "dankt", "co", "kg", "ag", "com", "www", "filiale", "linz", "wien"}


def vorschlagen(db, konto, umsaetze):
    """Ergänzt jeden Umsatz um: was ('da'|'verbinden'|'fix'|'zahlung'|'ausgabe'|'einnahme'|'umbuchung'|'kauf'|'verkauf'|'dividende'|'aus'), an, hinweis
    und je nachdem buchung, fix, person, kategorie, wert, gegenkonto."""
    kz = f"k{konto}:"
    fertig = {x for t in ("buchungen", "zahlungen") for r in db.all(f"SELECT bank_id FROM {t} WHERE bank_id IS NOT NULL") for x in r["bank_id"].split(" ")}
    offen = [u for u in umsaetze if kz + u["id"] not in fertig]
    for u in umsaetze:
        u.update(was="da", an=False, hinweis="Schon übernommen", kategorie=None, buchung=None, fix=None, person=None, wert=None, gegenkonto=None)
    if not offen:
        return umsaetze
    frei = {id(u): u for u in offen}
    # 1. Schon eingetragen? Gleicher Betrag (bei Fremdwährung bis 3 % daneben), Datum nahe, jede Buchung nur einmal
    paare = []
    for b in db.all("SELECT * FROM buchungen WHERE datum IS NOT NULL AND (konto_id IS NULL OR konto_id=:k OR ziel_konto_id=:k) AND datum BETWEEN date(:a,'-8 days') AND date(:z,'+4 days') "
                    "AND NOT (konto_id IS NULL AND id IN (SELECT buchung_id FROM tankungen WHERE karte_id IS NOT NULL))",     # mit Tankkarte oder von der Firma bezahlt: nie am Bankkonto
                    dict(k=konto, a=offen[0]["datum"], z=offen[-1]["datum"])):
        if b["bank_id"] and any(x.startswith(kz) for x in b["bank_id"].split(" ")):
            continue
        if b["bank_id"] and b["art"] not in ("umbuchung", "sparen"):
            continue                            # gehört schon zu einem anderen Konto
        wirkung = b["betrag"] if b["ziel_konto_id"] == konto or b["art"] == "einnahme" else -b["betrag"]
        for u in offen:
            t = _tage(u["datum"], b["datum"])
            if not -4 <= t <= 8 or (u["betrag"] > 0) != (wirkung > 0):
                continue
            ab = abs(abs(u["betrag"]) - abs(wirkung))
            if ab == 0 or (b["fremd"] and ab <= 0.03 * abs(wirkung)):
                gleich = bool(_worte(u["text"] + " " + (u.get("zweck") or "")) & _worte(b["text"]))
                paare.append((ab > 0, abs(t) - 3 * gleich, b["id"], id(u), b))
    vergeben = set()
    for ab, _t, bid, uid, b in sorted(paare, key=lambda x: x[:3]):
        if uid in frei and bid not in vergeben:
            vergeben.add(bid)
            u = frei.pop(uid)
            u.update(was="verbinden", an=True, buchung=bid, hinweis=f"Schon eingetragen: {b['text']}" + (", der echte Betrag wird übernommen" if ab else ""))
    # 2. Fällige Fixkosten, Sparraten, Gehalt – der Reihe nach, damit kein älterer Termin übersprungen wird
    gesperrt = set()
    for f, d in R.faellige(db, max(offen[-1]["datum"], date.today().isoformat())):
        if f["id"] in gesperrt or (f["konto_id"] not in (None, konto)):
            continue
        if f["wert_id"]:                        # ETF-Sparplan: Kauf desselben Papiers mit (fast) gleichem Betrag
            isin = db.wert("SELECT isin FROM werte WHERE id=?", (f["wert_id"],))
            u = min((u for u in frei.values() if u.get("wert_art") == "kauf" and u.get("stueck") and isin and u["isin"] == isin and -5 <= _tage(u["datum"], d) <= 10
                     and abs(abs(u["betrag"]) - f["betrag"]) <= 0.02 * f["betrag"]), key=lambda u: abs(_tage(u["datum"], d)), default=None)
            if u:
                frei.pop(id(u))
                u.update(was="fix", an=True, fix=(f["id"], d), hinweis=f"Fällige Sparrate: {f['name']}")
            else:
                gesperrt.add(f["id"])
            continue
        soll = f["betrag"] if f["art"] == "einnahme" else -f["betrag"]
        u = min((u for u in frei.values() if u["betrag"] == soll and -5 <= _tage(u["datum"], d) <= 10 and not u.get("wert_art")), key=lambda u: abs(_tage(u["datum"], d)), default=None)
        if u:
            frei.pop(id(u))
            u.update(was="fix", an=True, fix=(f["id"], d), hinweis=f"Fällige Zahlung: {f['name']}")
        else:
            gesperrt.add(f["id"])
    # 3. Neues
    personen = db.all("SELECT * FROM personen")
    papiere = {r["isin"]: r for r in db.all("SELECT * FROM werte WHERE isin IS NOT NULL AND archiv=0")}
    gelernt = _gelernt(db)
    neue = {}                                   # ISIN → erster Kauf in dieser Datei: Dividenden und Verkäufe danach gehören dazu
    for u in frei.values():
        if u.get("wert_art") == "kauf" and u.get("stueck") and u["isin"] and u["isin"] not in papiere:
            neue[u["isin"]] = min(u["datum"], neue.get(u["isin"], "9"))
    konten = [r["id"] for r in db.all("SELECT id FROM konten WHERE archiv=0 AND id<>?", (konto,))]
    for u in frei.values():
        u.update(was="einnahme" if u["betrag"] > 0 else "ausgabe", an=True, hinweis="")
        art = u.get("wert_art")
        if art == "zinsen":
            u.update(kategorie=("Zinsen", "einnahme"), text="Zinsen")
        elif art:
            r = papiere.get(u["isin"])
            u.update(was=art, wert=r["id"] if r else None)
            if not r:
                dabei = neue.get(u["isin"], "9") <= u["datum"]
                u["hinweis"] = "Wird als neues Wertpapier angelegt" if art == "kauf" else "Gehört zum neuen Wertpapier" if dabei else "Wertpapier noch nicht in Monetly"
                u["an"] = art == "kauf" or dabei
            elif art != "dividende" and r["seit"] and u["datum"] <= r["seit"] and r["menge"]:
                u.update(an=False, hinweis=f"Vermutlich schon in deinem Anfangsbestand vom {r['seit'][8:]}.{r['seit'][5:7]}.{r['seit'][:4]}")
            if art == "verkauf" and not u.get("stueck"):
                u["an"] = False
        elif u["betrag"] > 0 and (p := next((p for p in personen if _norm(p["name"]) and re.search(rf"\b{re.escape(_norm(p['name']))}\b", _norm(u["text"] + " " + (u.get("zweck") or "")))), None)):
            u.update(was="zahlung", person=p["id"], hinweis=f"Mitzahler {p['name']}")
        elif u.get("eigen") and konten:
            u.update(was="umbuchung", gegenkonto=konten[0], hinweis="Vermutlich von deinem anderen Konto. Bitte prüfen")
        else:
            u["kategorie"] = _kategorie(u, gelernt)
            if u["kategorie"] and u["kategorie"][0] == "Sprit":
                u["hinweis"] = "Ohne km und Liter. Für das Tankbuch besser über „Tanken“ eintragen"
    return umsaetze


def _gelernt(db):
    """Wörter aus bisherigen Buchungen und Fixkosten → Kategorie (die jüngste gewinnt)"""
    out = {"einnahme": {}, "ausgabe": {}}
    for r in db.all("SELECT b.art, b.text, k.name FROM buchungen b JOIN kategorien k ON k.id=b.kategorie_id WHERE b.art IN ('ausgabe','einnahme') UNION ALL "
                    "SELECT f.art, f.name, k.name FROM fixkosten f JOIN kategorien k ON k.id=f.kategorie_id WHERE f.art IN ('ausgabe','einnahme')"):
        for w in _worte(r["text"]):
            out[r["art"]].setdefault(w, Counter())[r["name"]] += 1
    return out


def _kategorie(u, gelernt):
    art = "einnahme" if u["betrag"] > 0 else "ausgabe"
    s = Counter()
    for w in _worte(u["text"]):
        z = gelernt[art].get(w)
        if z and len(z) <= 2:                   # Wörter, die überall vorkommen, sagen nichts aus
            s.update(z)
    if s:
        return s.most_common(1)[0][0], art
    alles = _norm(u["text"] + " " + (u.get("zweck") or ""))
    if art == "einnahme":
        return ("Gehalt", art) if re.search(r"\bgehalt|\blohn|bezüge", alles) else None
    if u.get("mcc") in MCC:
        return MCC[u["mcc"]], art
    return next(((k, art) for k, m in WORTE if re.search(m, alles)), None)


# ---------------------------------------------------------------- Mit KI sortieren
def _unleserlich(t):
    """Sieht der Name nach Banktext statt nach einem Geschäft aus?"""
    return bool(re.search(r"\d{3,}|[*/\\]|\s{2,}", t)) or len(t) > 32 or (len(t) > 14 and t.upper() == t)


def fuer_ki(umsaetze):
    """{art: [text]} – was die Regeln nicht einordnen konnten oder schlecht lesbar ist; gleiche Texte nur einmal."""
    out = {}
    for u in umsaetze:
        if u["was"] in ("ausgabe", "einnahme") and (not u["kategorie"] or _unleserlich(u["text"])):
            t = ki_text(u)
            if t not in out.setdefault(u["was"], []):
                out[u["was"]].append(t)
    return {a: t for a, t in out.items() if t}


def ki_text(u):
    """Was die KI zu sehen bekommt: Name und Verwendungszweck, ohne Kontonummern, Beträge und Datum"""
    z = u.get("zweck") or ""
    t = u["text"] if not z or _norm(z).startswith(_norm(u["text"])) and len(u["text"]) > 12 else f"{u['text']} | {z}"
    return _sauber(re.sub(r"\b[A-Z]{2}\d{2}[ \dA-Z]{11,30}\b|\b\d{5,}\b", " ", t))[:110]


def ki_pruefen(antwort, texte, kategorien):
    """Antwort der KI auf das Glaubhafte kürzen. → {text: (name oder None, kategorie oder None)}
    Ein Name zählt nur, wenn jedes Wort wirklich im Banktext steht; erfundene Kategorien fallen weg."""
    out = {}
    for z in antwort:
        if not isinstance(z, dict) or not isinstance(z.get("nr"), int) or not 1 <= z["nr"] <= len(texte):
            continue
        t = texte[z["nr"] - 1]
        name = _kurz(_sauber(z.get("name")))      # ohne Bankkürzel wie „POS“
        worte = re.findall(r"\w+", _norm(name))
        if len(name) < 2 or not worte or not re.search(r"[^\W\d]", name) or any(w not in _norm(t) for w in worte):
            name = None
        elif name.upper() == name and len(name) > 4:
            name = " ".join(w if len(w) <= 3 else w.capitalize() for w in name.split(" "))
        kat = z.get("kategorie") if z.get("kategorie") in kategorien else None
        if t not in out and (name or kat):
            out[t] = (name, kat)
    return out


# ---------------------------------------------------------------- Übernehmen
def uebernehmen(db, konto, umsaetze, saldo=None):
    """Schreibt alles Angehakte (ganz oder gar nicht). saldo: (datum, cent) laut Bank – dann wird der Anfangsstand des Kontos so gesetzt, dass es stimmt.
    → dict(neu, verbunden, bestaetigt)"""
    n = Counter(neu=0, verbunden=0, bestaetigt=0)
    kz, papiere = f"k{konto}:", {}
    an = [u for u in umsaetze if u["an"] and u["was"] not in ("da", "aus")]
    with db.con:
        for u in sorted(an, key=lambda u: (u["datum"], u["was"] != "kauf")):
            kenn, b, was = kz + u["id"], abs(u["betrag"]), u["was"]
            if was == "verbinden":
                _verbinden(db, konto, u, kenn)
                n["verbunden"] += 1
                continue
            if was == "fix":
                f = db.one("SELECT * FROM fixkosten WHERE id=?", (u["fix"][0],))
                i = R._fix_buchen(db, f, u["fix"][1], b, u.get("stueck"), None)
                db._save("buchungen", dict(datum=u["datum"], konto_id=konto, bank_id=kenn), i)
                n["bestaetigt"] += 1
                continue
            if was == "zahlung":
                db._save("zahlungen", dict(person_id=u["person"], datum=u["datum"], betrag=b, konto_id=konto, notiz=u.get("zweck") or None, bank_id=kenn))
                n["neu"] += 1
                continue
            w = dict(datum=u["datum"], betrag=b, text=u["text"], konto_id=konto, bank_id=kenn, notiz=next((x for x in (u.get("zweck"), u.get("original")) if x and x != u["text"]), None))
            if was in ("ausgabe", "einnahme"):
                k = u.get("kategorie")
                w.update(art=was, kategorie_id=k if isinstance(k, int) else db.kategorie(*k) if k else None, brutto=u.get("brutto"))
            elif was == "umbuchung":
                g = u.get("gegenkonto")
                if not g:
                    raise ValueError(f"„{u['text']}“: Bitte das andere Konto wählen.")
                w.update(art="umbuchung", konto_id=konto if u["betrag"] < 0 else g, ziel_konto_id=g if u["betrag"] < 0 else konto)
            else:
                wid = u.get("wert") or papiere.get(u["isin"])
                if not wid:
                    if was != "kauf":
                        raise ValueError(f"„{u['text']}“: Das Wertpapier gibt es in Monetly noch nicht.")
                    etf = u.get("klasse") == "FUND"
                    wid = papiere[u["isin"]] = db._save("werte", dict(name=u.get("papier") or u["text"], art="etf" if etf else "krypto" if u.get("klasse") == "CRYPTO" else "aktie", isin=u["isin"] or None,
                                                                      menge=0, einstand=0, seit=u["datum"], symbol="diagramm" if etf else "verlauf", farbe="#7c3aed" if etf else "#2563eb"))
                w["wert_id"] = wid
                if was == "dividende":
                    w.update(art="einnahme", kategorie_id=db.kategorie("Dividende", "einnahme"), brutto=u.get("brutto"), text=f"Dividende {u['text']}")
                else:
                    if not u.get("stueck"):
                        raise ValueError(f"„{u['text']}“: Die Stückzahl fehlt.")
                    s = 1 if was == "kauf" else -1
                    w.update(art="sparen", betrag=s * b, stueck=s * u["stueck"], text=f"{'Kauf' if s > 0 else 'Verkauf'} {u['text']}")
            db._save("buchungen", w)
            n["neu"] += 1
        if saldo:
            db.con.execute("UPDATE konten SET start=start+? WHERE id=?", (saldo[1] - R.kontostand(db, konto, saldo[0]), konto))
        if umsaetze:
            db.con.execute("UPDATE konten SET seit=MIN(COALESCE(seit,?),?) WHERE id=?", (umsaetze[0]["datum"], umsaetze[0]["datum"], konto))
    return dict(n)


def _verbinden(db, konto, u, kenn):
    b = db.one("SELECT * FROM buchungen WHERE id=?", (u["buchung"],))
    w = dict(bank_id=f"{b['bank_id']} {kenn}" if b["bank_id"] else kenn)
    if b["konto_id"] is None and b["ziel_konto_id"] != konto:
        w["konto_id"] = konto
    if b["wert_id"] and u.get("stueck") and b["art"] == "sparen" and b["betrag"] > 0:
        w["stueck"] = u["stueck"]               # genaue Stückzahl statt Betrag ÷ Kurs
    neu = abs(u["betrag"])
    if b["fremd"] and neu != b["betrag"]:       # die Bank weiß den Euro-Betrag genau
        w.update(betrag=neu, fremd_kurs=round(b["fremd"] / neu, 5))
        if b["anteil"] is not None:
            w["anteil"] = max(0, b["anteil"] + neu - b["betrag"])
        db.con.execute("UPDATE tankungen SET preis=CAST(ROUND((?+COALESCE(rabatt,0))*10000.0/ml) AS INTEGER) WHERE buchung_id=?", (neu, b["id"]))
    db._save("buchungen", w, b["id"])
