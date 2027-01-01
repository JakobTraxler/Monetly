"""Alle Berechnungen: Monatszahlen, Fixkosten, Verbrauch, Service, Hinweise. Ohne Oberfläche, vollständig getestet.

Grundregeln:
* Jeder Euro ist genau einmal eine Buchung. Tanken, Fixkosten und Sparen zeigen Buchungen nur aus ihrem Blickwinkel.
* In Auswertungen zählt der eigene Anteil (anteil), am Konto der volle Betrag (betrag).
* Sparen und Umbuchungen sind keine Ausgaben.
* Stückzahl und Einstand eines Wertpapiers = Anfangsbestand (werte) + alle Käufe (buchungen.wert_id/stueck, Art „sparen“). Einnahmen mit wert_id sind Dividenden.
* Gemeinsame Kosten (gruppe_id) stehen einmal in den Buchungen; auf die Fahrzeuge werden sie nur in der Auswertung verteilt.
"""
import calendar
from bisect import bisect_right
from datetime import date, timedelta

from .core import EINHEITEN, datum, euro, monate_dazu, zahl

MEIN = "COALESCE(anteil,betrag)"


# ---------------------------------------------------------------- Monat und Jahr
def _zeitraum(jahr, monat):
    if jahr is None:
        return "1=1", []
    return "datum LIKE ?", [f"{jahr}-{monat:02d}-%" if monat else f"{jahr}-%"]


def summen(db, jahr=None, monat=None):
    wo, args = _zeitraum(jahr, monat)
    r = db.one(f"""SELECT COALESCE(SUM(CASE WHEN art='einnahme' THEN {MEIN} END),0) einnahmen,
        COALESCE(SUM(CASE WHEN art='ausgabe' THEN {MEIN} END),0) ausgaben,
        COALESCE(SUM(CASE WHEN art='ausgabe' AND einmalig=1 THEN {MEIN} END),0) einmalig,
        COALESCE(SUM(CASE WHEN art='ausgabe' AND erspart=1 THEN {MEIN} END),0) erspart,
        COALESCE(SUM(CASE WHEN art='sparen' THEN {MEIN} END),0) gespart FROM buchungen WHERE {wo}""", args)
    d = dict(r)
    d["uebrig"] = d["einnahmen"] - d["ausgaben"] - d["gespart"] + d["erspart"]     # aus Erspartem Bezahltes belastet den Monat nicht
    d["quote"] = 100 * d["gespart"] / d["einnahmen"] if d["einnahmen"] > 0 else None
    return d


def monatsreihe(db, jahr):
    return [summen(db, jahr, m) for m in range(1, 13)]


def nach_kategorie(db, jahr=None, monat=None, art="ausgabe"):
    wo, args = _zeitraum(jahr, monat)
    return db.all(f"""SELECT k.id, COALESCE(k.name,'Ohne Kategorie') name, k.symbol, k.farbe, k.budget, SUM({MEIN}) summe, COUNT(*) n
        FROM buchungen b LEFT JOIN kategorien k ON k.id=b.kategorie_id WHERE b.art=? AND {wo}
        GROUP BY k.id ORDER BY summe DESC""", [art] + args)


def kontostand(db, konto_id, bis=None):
    """Startwert + alles, was auf dem Konto passiert ist (voller Betrag, auch Einträge ohne Datum). bis: Stand an diesem Tag."""
    return db.wert("""SELECT start + COALESCE((SELECT SUM(CASE art WHEN 'einnahme' THEN betrag ELSE -betrag END)
        FROM buchungen WHERE konto_id=k.id AND (datum IS NULL OR datum<=:d)),0)
        + COALESCE((SELECT SUM(betrag) FROM buchungen WHERE ziel_konto_id=k.id AND (datum IS NULL OR datum<=:d)),0)
        + COALESCE((SELECT SUM(betrag) FROM zahlungen WHERE konto_id=k.id AND datum<=:d),0)
        FROM konten k WHERE id=:k""", dict(k=konto_id, d=bis or "9999-12-31"))


def abgleichen(db, konto_id, soll, d):
    """Kontostand auf den echten Wert bringen: Der Unterschied wird als Buchung eingetragen. → Unterschied in Cent"""
    diff = soll - kontostand(db, konto_id)
    if diff:
        with db.con:
            art = "einnahme" if diff > 0 else "ausgabe"
            db._save("buchungen", dict(art=art, datum=d, betrag=abs(diff), text="Kontostand abgeglichen", konto_id=konto_id,
                                       kategorie_id=db.kategorie("Kontoabgleich", art)))
    return diff


def sparstand(db, ziel_id):
    return db.wert("SELECT start + COALESCE((SELECT SUM(betrag) FROM buchungen WHERE sparziel_id=z.id AND art='sparen'),0) "
                   "FROM sparziele z WHERE id=?", (ziel_id,))


# ---------------------------------------------------------------- Vermögen
def bestand(db, z, bis=None):
    """(Stückzahl, Einstand) eines Wertpapiers, auf Wunsch an einem bestimmten Tag."""
    r = db.one("SELECT COALESCE(SUM(stueck),0) s, COALESCE(SUM(betrag),0) b FROM buchungen WHERE art='sparen' AND wert_id=? AND (datum IS NULL OR datum<=?)",
               (z["id"], bis or "9999-12-31"))
    ein = z["einstand"]
    return (z["menge"] or 0) + r["s"], (None if ein is None and not r["b"] else (ein or 0) + r["b"])


def wert_von(db, z):
    """Aktueller Wert in Cent: Stückzahl × Kurs, sonst der eingetragene Wert. None, solange kein Kurs da ist."""
    if z["menge"] is not None:
        m = bestand(db, z)[0]
        return 0 if not m else round(m * z["kurs_eur"] * 100) if z["kurs_eur"] is not None else None
    return z["wert"]


def vermoegen(db):
    """Konten + Wertpapiere + andere Werte − Schulden. Sparziele zählen nicht extra: Das Geld liegt ja auf einem Konto."""
    v = dict(konten=sum(kontostand(db, k["id"]) for k in db.all("SELECT id FROM konten WHERE archiv=0")), papiere=0, sonst=0, schulden=0,
             gewinn=0, ohne_kurs=0)
    for z in db.all("SELECT * FROM werte WHERE archiv=0"):
        w = wert_von(db, z)
        if w is None:
            v["ohne_kurs"] += 1
            continue
        v["schulden" if z["art"] == "schuld" else "papiere" if z["menge"] is not None else "sonst"] += w
        ein = bestand(db, z)[1] if z["menge"] is not None else None
        if ein:
            v["gewinn"] += w - ein
    v["sonst"] += sum(fahrzeug_wert(db, f["id"])[0] for f in db.all("SELECT id FROM fahrzeuge WHERE archiv=0 AND im_vermoegen=1") if fahrzeug_wert(db, f["id"]))
    v["gesamt"] = v["konten"] + v["papiere"] + v["sonst"] - v["schulden"]
    return v


def kurs_merken(db, wid, kurs_eur, d=None):
    """Tageskurs festhalten (bei Werten ohne Stückzahl: der ganze Wert in Euro). Grundlage für den Verlauf."""
    if kurs_eur is not None:
        db.con.execute("INSERT OR REPLACE INTO kurse VALUES(?,?,?)", (wid, d or date.today().isoformat(), kurs_eur))


def nachkauf(db, wid, menge, betrag, verkauf=False):
    """Kauf/Verkauf ohne eigene Buchung: ändert den Anfangsbestand. Verkauf mindert den Einstand im Verhältnis. Fehlertext oder None."""
    z = db.one("SELECT * FROM werte WHERE id=?", (wid,))
    m, ein = bestand(db, z)
    if verkauf:
        if menge > m + 1e-9:
            return "So viele Stück hast du nicht."
        neu = dict(menge=round(z["menge"] - menge, 8))
        if ein:
            neu["einstand"] = (z["einstand"] or 0) - round(ein * menge / m)
    else:
        neu = dict(menge=round(z["menge"] + menge, 8), einstand=(z["einstand"] or 0) + betrag)
    db.save("werte", neu, wid)
    return None


def tage(von, bis, hoechstens=140):
    """Stützstellen für Diagramme: jeden Tag, bei langen Zeiträumen gleichmäßig weniger. Erster und letzter Tag immer dabei."""
    a, z = date.fromisoformat(von), date.fromisoformat(bis)
    n = max((z - a).days, 1)
    schritt = max(1, -(-n // hoechstens))
    out = [a + timedelta(days=i) for i in range(0, n, schritt)] + [z]
    return [d.isoformat() for d in out]


def _stufen(rows):
    """[(datum, änderung)] → Funktion: Summe aller Änderungen bis zum Tag."""
    rows = sorted(rows)
    d, s, x = [], [], 0
    for t, w in rows:
        x += w
        d.append(t)
        s.append(x)
    return lambda tag: s[bisect_right(d, tag) - 1] if d and d[0] <= tag else 0


def _zuletzt(rows):
    """[(datum, wert)] → Funktion: letzter bekannter Wert bis zum Tag, davor der erste bekannte."""
    d, w = [r[0] for r in rows], [r[1] for r in rows]
    return lambda tag: w[max(bisect_right(d, tag) - 1, 0)] if d else None


def dividenden(db, wid, seit=None):
    """Summe der Dividenden (netto) eines Wertpapiers, auf Wunsch ab einem Tag."""
    return db.wert("SELECT COALESCE(SUM(betrag),0) FROM buchungen WHERE art='einnahme' AND wert_id=? AND (? IS NULL OR datum>=?)", (wid, seit, seit))


def eingezahlt(db, z, tg):
    """Einstand eines Wertpapiers an jedem der Tage (Anfangsbestand plus Käufe)."""
    seit = z["seit"] or tg[0]
    k = [(r["datum"] or seit, r["betrag"]) for r in db.all("SELECT datum, betrag FROM buchungen WHERE art='sparen' AND wert_id=?", (z["id"],))]
    f = _stufen(k + [(seit, z["einstand"] or 0)])
    return [f(t) for t in tg]


def beginn(db):
    """Ab wann es überhaupt Vermögen gibt."""
    return db.wert("SELECT MIN(d) FROM (SELECT MIN(seit) d FROM konten WHERE archiv=0 UNION ALL SELECT MIN(seit) FROM werte WHERE archiv=0 "
                   "UNION ALL SELECT MIN(datum) FROM buchungen WHERE art='sparen' AND wert_id IS NOT NULL "
                   "UNION ALL SELECT MIN(w.datum) FROM fahrzeug_werte w JOIN fahrzeuge f ON f.id=w.fahrzeug_id WHERE f.archiv=0 AND f.im_vermoegen=1)")


def verlauf(db, von, bis=None):
    """Verlauf je Konto und Wert aus Buchungen und Tageskursen nachgerechnet.
    → dict(tage, linien={schlüssel: dict(name, farbe, art, werte, kurs)}, gesamt=[…], kursgewinn, geld) – Geld in Cent.
    Schlüssel: 'k<id>' Konto, 'w<id>' Wert, 'f<id>' Fahrzeug. kursgewinn = Veränderung durch Kurse, geld = alles andere (Einzahlungen, Ausgaben …)."""
    bis = bis or date.today().isoformat()
    tg, linien = tage(von, bis), {}
    for k in db.all("SELECT * FROM konten WHERE archiv=0"):
        bew = [(r["datum"] or k["seit"] or von, r["b"]) for r in db.all(
            "SELECT datum, CASE art WHEN 'einnahme' THEN betrag ELSE -betrag END b FROM buchungen WHERE konto_id=:k "
            "UNION ALL SELECT datum, betrag FROM buchungen WHERE ziel_konto_id=:k UNION ALL SELECT datum, betrag FROM zahlungen WHERE konto_id=:k",
            dict(k=k["id"]))]
        f = _stufen(bew + [(min([k["seit"] or von] + [x[0] for x in bew]), k["start"])])
        linien[f"k{k['id']}"] = dict(name=k["name"], farbe=k["farbe"], art="konto", werte=[f(t) for t in tg], kurs=None)
    gewinn = 0
    for z in db.all("SELECT * FROM werte WHERE archiv=0"):
        kf = _zuletzt([(r["datum"], r["kurs_eur"]) for r in db.all("SELECT * FROM kurse WHERE wert_id=? ORDER BY datum", (z["id"],))])
        seit = z["seit"] or von
        if z["menge"] is None:
            w = [round((kf(t) if kf(t) is not None else (z["wert"] or 0) / 100) * 100) if t >= seit else 0 for t in tg]
            linien[f"w{z['id']}"] = dict(name=z["name"], farbe=z["farbe"], art=z["art"], werte=[-x if z["art"] == "schuld" else x for x in w], kurs=None)
            continue
        kaeufe = [(r["datum"] or seit, r["stueck"] or 0) for r in db.all("SELECT datum, stueck FROM buchungen WHERE art='sparen' AND wert_id=?", (z["id"],))]
        mf = _stufen(kaeufe + [(seit, z["menge"])])
        k = [kf(t) if kf(t) is not None else z["kurs_eur"] for t in tg]
        if k[0] is None:
            continue                            # noch nie ein Kurs: Der Wert wäre geraten
        linien[f"w{z['id']}"] = dict(name=z["name"], farbe=z["farbe"], art=z["art"], werte=[round(mf(t) * x * 100) for t, x in zip(tg, k)], kurs=k)
        gewinn += sum(mf(a) * (y - x) * 100 for a, x, y in zip(tg, k, k[1:]))
    for z in db.all("SELECT * FROM fahrzeuge WHERE archiv=0 AND im_vermoegen=1"):
        f = _zuletzt([(r["datum"], r["wert"]) for r in db.all("SELECT * FROM fahrzeug_werte WHERE fahrzeug_id=? ORDER BY datum", (z["id"],))])
        w = [f(t) or 0 for t in tg]
        if any(w):
            linien[f"f{z['id']}"] = dict(name=z["name"], farbe=z["farbe"], art="fahrzeug", werte=w, kurs=None)
    ges = [sum(x["werte"][i] for x in linien.values()) for i in range(len(tg))]
    return dict(tage=tg, linien=linien, gesamt=ges, kursgewinn=round(gewinn), geld=ges[-1] - ges[0] - round(gewinn))


# ---------------------------------------------------------------- Regelmäßiges: Fixkosten, Gehalt, Sparraten
def rhythmus_text(n, einheit):
    fest = {(1, "monat"): "monatlich", (3, "monat"): "vierteljährlich", (6, "monat"): "halbjährlich", (12, "monat"): "jährlich", (1, "jahr"): "jährlich",
            (1, "woche"): "wöchentlich", (1, "tag"): "täglich"}
    return fest.get((n, einheit), f"alle {n} {EINHEITEN[einheit][1]}")


def mal_im_jahr(z):
    return {"tag": 365.25, "woche": 365.25 / 7, "monat": 12, "jahr": 1}[z["einheit"]] / z["rhythmus"]


def pro_monat(z, voll=False):
    """Auf den Monat umgerechnet – über das Jahr, darum sind 2 Wochen rund 26 × im Jahr. voll: ohne Abzug der Mitzahler."""
    b = z["betrag"] if voll or z["anteil"] is None else z["anteil"]
    return round(b * mal_im_jahr(z) / 12)


def fix_aktiv(z, heute=None):
    return not z["pause"] and (not z["ende"] or z["ende"] >= (heute or date.today().isoformat()))


def naechster_termin(f, ab):
    """Nächste Fälligkeit; hält den ursprünglichen Tag (31.) auch nach kurzen Monaten."""
    n, e = f["rhythmus"], f["einheit"]
    if e in ("tag", "woche"):
        return (date.fromisoformat(ab) + timedelta(days=n * (7 if e == "woche" else 1))).isoformat()
    d = monate_dazu(ab, n * (12 if e == "jahr" else 1))
    erster = date.fromisoformat(d[:8] + "01")
    return erster.replace(day=min(f["tag"] or int(ab[8:]), calendar.monthrange(erster.year, erster.month)[1])).isoformat()


def faellige(db, bis=None, art=None):
    """[(Zeile, datum)] – jede offene Fälligkeit bis zum Stichtag, auch mehrere pro Eintrag."""
    bis = bis or date.today().isoformat()
    out = []
    for f in db.all("SELECT * FROM fixkosten WHERE pause=0 AND (? IS NULL OR art=?)", (art, art)):
        d, n = f["naechste"], 0
        while d <= bis and (not f["ende"] or d <= f["ende"]) and n < 400:
            out.append((f, d))
            d, n = naechster_termin(f, d), n + 1
    return sorted(out, key=lambda x: x[1])


def neu_beginnen(db, heute=None):
    """Offene Termine aus der Vergangenheit überspringen, z. B. nach einer Zeit nur mit dem Monatsplan. → Anzahl"""
    n = 0
    for f, d in faellige(db, heute):
        fix_ueberspringen(db, f, d)
        n += 1
    return n


def fix_buchen(db, f, d, betrag=None, stueck=None, kurs=None):
    """Eine Fälligkeit als Buchung übernehmen und den nächsten Termin setzen. Bei Wertpapieren: stueck oder kurs angeben,
    sonst zählt der Kurs von diesem Tag. Weicht der Betrag ab, ändern sich die Anteile der Mitzahler nicht (sie zahlen fix)."""
    with db.con:
        return _fix_buchen(db, f, d, betrag, stueck, kurs)


def _fix_buchen(db, f, d, betrag, stueck, kurs):
    """Wie fix_buchen, innerhalb von „with db.con:“."""
    b = f["betrag"] if betrag is None else betrag
    mit = db.all("SELECT * FROM fix_mitzahler WHERE fixkosten_id=?", (f["id"],))
    anteil = f["anteil"]
    if mit:
        anteil = max(0, b - sum(m["betrag"] for m in mit))
    elif anteil is not None and b != f["betrag"]:
        anteil = round(b * anteil / f["betrag"]) if f["betrag"] else b
    w = dict(art=f["art"], datum=d, betrag=b, anteil=anteil, text=f["name"], fixkosten_id=f["id"], erspart=0,
             **{k: f[k] for k in ("kategorie_id", "konto_id", "ziel_konto_id", "fahrzeug_id", "gruppe_id", "sparziel_id", "wert_id")})
    if f["wert_id"]:
        if stueck is None:
            kurs = kurs or kurs_am(db, f["wert_id"], d)
            stueck = b / 100 / kurs if kurs else None
        if not stueck:
            raise ValueError(f"„{f['name']}“: Es gibt noch keinen Kurs. Bitte Stückzahl eintragen.")
        w["stueck"] = round(stueck, 8)
    i = db._save("buchungen", w)
    for m in mit:
        db.con.execute("INSERT INTO mitzahler VALUES(?,?,?)", (i, m["person_id"], m["betrag"]))
    _weiter(db, f["id"], d)
    return i


def kurs_am(db, wid, d):
    """Kurs am Tag d (oder dem letzten davor), sonst der aktuelle."""
    return db.wert("SELECT kurs_eur FROM kurse WHERE wert_id=? AND datum<=? ORDER BY datum DESC LIMIT 1", (wid, d)) or db.wert(
        "SELECT kurs_eur FROM werte WHERE id=?", (wid,))


def automatisch_buchen(db, heute=None):
    """Bucht nur, was der Benutzer selbst auf „automatisch“ gestellt hat. → [(name, datum)]"""
    fertig, gesperrt = [], set()
    for f, d in faellige(db, heute):
        if f["auto"] and f["id"] not in gesperrt:
            try:
                fix_buchen(db, f, d)
                fertig.append((f["name"], d))
            except ValueError:                  # kein Kurs: bleibt fällig und wird von Hand bestätigt
                gesperrt.add(f["id"])
    return fertig


def fix_ueberspringen(db, f, d):
    with db.con:
        _weiter(db, f["id"], d)


def _weiter(db, fid, d):
    f = db.one("SELECT * FROM fixkosten WHERE id=?", (fid,))
    n = naechster_termin(f, d)
    if n > f["naechste"]:
        db._save("fixkosten", dict(naechste=n), fid)


def preis_merken(db, fid, betrag, ab):
    """Preisverlauf eines Fixpostens fortschreiben (nur bei echter Änderung)."""
    alt = db.one("SELECT betrag, ab FROM fix_preise WHERE fixkosten_id=? ORDER BY ab DESC LIMIT 1", (fid,))
    if not alt or alt["betrag"] != betrag:
        db.con.execute("INSERT OR REPLACE INTO fix_preise VALUES(?,?,?)", (fid, ab, betrag))


def preisverlauf(db, fid):
    """[(ab, betrag, Änderung oder None)] – älteste zuerst"""
    out, vor = [], None
    for r in db.all("SELECT * FROM fix_preise WHERE fixkosten_id=? ORDER BY ab", (fid,)):
        out.append((r["ab"], r["betrag"], r["betrag"] - vor if vor is not None else None))
        vor = r["betrag"]
    return out


def kontenplan(db):
    """Wie viel pro Monat von welchem Konto abgeht. → [(konto-Zeile oder None, summe, [(name, art, pro Monat)])], volle Beträge."""
    out = {}
    for f in db.all("SELECT * FROM fixkosten WHERE art IN ('ausgabe','sparen')"):
        if fix_aktiv(f):
            out.setdefault(f["konto_id"], []).append((f["name"], f["art"], pro_monat(f, voll=True)))
    konten = {k["id"]: k for k in db.all("SELECT * FROM konten")}
    return sorted(((konten.get(k), sum(x[2] for x in p), sorted(p, key=lambda x: -x[2])) for k, p in out.items()), key=lambda x: (x[0] is None, -x[1]))


# ---------------------------------------------------------------- Mitzahler
def person(db, name):
    """id einer Person; legt sie an, wenn es sie noch nicht gibt. Innerhalb von „with db.con:“."""
    return db.wert("SELECT id FROM personen WHERE name=? COLLATE NOCASE", (name.strip(),)) or db._save("personen", dict(name=name.strip()))


def personen_stand(db):
    """Je Person: monatlicher Anteil, offener Betrag und seit wann. Minus = Guthaben. Zahlungen decken die ältesten Anteile zuerst."""
    out = []
    for p in db.all("SELECT * FROM personen ORDER BY name COLLATE NOCASE"):
        soll = db.all("SELECT b.datum, m.betrag, b.text FROM mitzahler m JOIN buchungen b ON b.id=m.buchung_id WHERE m.person_id=? "
                      "ORDER BY COALESCE(b.datum,''), b.id", (p["id"],))
        ist = db.wert("SELECT COALESCE(SUM(betrag),0) FROM zahlungen WHERE person_id=?", (p["id"],))
        rest, seit = ist, None
        for s in soll:
            rest -= s["betrag"]
            if rest < 0 and seit is None:
                seit = s["datum"]
        mon = 0
        for r in db.all("SELECT f.*, m.betrag mb FROM fix_mitzahler m JOIN fixkosten f ON f.id=m.fixkosten_id WHERE m.person_id=?", (p["id"],)):
            if fix_aktiv(r):
                mon += round(r["mb"] * mal_im_jahr(r) / 12)
        out.append(dict(id=p["id"], name=p["name"], monat=mon, offen=sum(s["betrag"] for s in soll) - ist, seit=seit, gezahlt=ist))
    return out


# ---------------------------------------------------------------- Fahrzeuge
def tankliste(db, fz):
    """Tankungen nach km sortiert, mit gefahrenen km und Verbrauch.
    Verbrauch nur von Volltankung zu Volltankung; Teilbetankungen dazwischen zählen mit. Die erste ist der Startpunkt.
    Fehlt der km-Stand, zählen Liter und Kosten nach dem Datum mit. mein = eigene Kosten, firma = von der Firma bezahlt,
    grenze = Volltankung, an der ein Abschnitt beginnen oder enden darf."""
    alle = [dict(r) for r in db.all("""SELECT t.*, b.datum, b.betrag, b.anteil, b.notiz, b.konto_id, k.name karte, o.name konto FROM tankungen t JOIN buchungen b ON b.id=t.buchung_id
        LEFT JOIN tankkarten k ON k.id=t.karte_id LEFT JOIN konten o ON o.id=b.konto_id WHERE t.fahrzeug_id=? ORDER BY t.km, b.datum, t.id""", (fz,))]
    for r in alle:
        r["mein"] = r["betrag"] if r["anteil"] is None else r["anteil"]
        r["firma"] = bool(r["karte_id"]) and r["anteil"] == 0
        r["grenze"] = bool(r["voll"]) and r["km"] is not None
    rows = _ohne_km_einordnen([r for r in alle if r["km"] is not None], [r for r in alle if r["km"] is None])
    voll_km, ml, cent, davor = None, 0, 0, None
    for r in rows:
        r["gefahren"] = r["km"] - davor if davor is not None and r["km"] is not None else None
        r["verbrauch"] = r["kosten100"] = None
        davor = davor if r["km"] is None else r["km"]
        ml, cent = ml + r["ml"], cent + r["mein"]
        if r["grenze"]:
            if voll_km is not None and r["km"] > voll_km:
                strecke = r["km"] - voll_km
                r["verbrauch"] = ml / 1000 / strecke * 100
                r["kosten100"] = cent / strecke * 100
            voll_km, ml, cent = r["km"], 0, 0
    return rows


def _ohne_km_einordnen(mit, ohne):
    """Tankungen ohne km-Stand nach Datum zwischen die anderen reihen. Ist nicht klar, ob sie vor oder nach einer Volltankung waren (selber Tag, Datum fehlt),
    endet dort kein Abschnitt: Der Verbrauch wird dann über beide gemeinsam gerechnet und nicht falsch aufgeteilt."""
    plaetze = []
    for r in ohne:
        if not r["datum"]:
            plaetze.append((len(mit), r))
            for x in mit:
                x["grenze"] = False
            continue
        lo = max((i for i, x in enumerate(mit) if x["datum"] and x["datum"] < r["datum"]), default=-1)
        hi = min((i for i, x in enumerate(mit) if x["datum"] and x["datum"] > r["datum"]), default=len(mit))
        for x in mit[min(lo + 1, hi):max(lo + 1, hi)]:
            x["grenze"] = False
        plaetze.append((lo + 1, r))
    out = list(mit)
    for i, r in sorted(plaetze, key=lambda p: (p[0], p[1]["datum"] or "9", p[1]["id"]), reverse=True):
        out.insert(i, r)
    return out


def verbrauch_bis(db, fz, d, km, liter, ausser=None):
    """Verbrauch seit der letzten Volltankung, wenn bei km vollgetankt wird. None, wenn er sich nicht sicher rechnen lässt."""
    v = db.one("SELECT t.km, b.datum FROM tankungen t JOIN buchungen b ON b.id=t.buchung_id WHERE t.fahrzeug_id=? AND t.km<? AND t.voll=1 AND t.id IS NOT ? ORDER BY t.km DESC LIMIT 1", (fz, km, ausser))
    if not v or not liter:
        return None
    ml = db.wert("SELECT COALESCE(SUM(ml),0) FROM tankungen WHERE fahrzeug_id=? AND km>? AND km<? AND id IS NOT ?", (fz, v["km"], km, ausser))
    for o in db.all("SELECT t.ml, b.datum FROM tankungen t JOIN buchungen b ON b.id=t.buchung_id WHERE t.fahrzeug_id=? AND t.km IS NULL AND t.id IS NOT ?", (fz, ausser)):
        if not o["datum"] or not d or not v["datum"] or o["datum"] in (d, v["datum"]):
            return None
        if v["datum"] < o["datum"] < d:
            ml += o["ml"]
    return (liter + ml / 1000) / (km - v["km"]) * 100


def karten_rabatt(db, karte, marke=None, d=None):
    """Rabatt einer Tankkarte in Zehntel-Cent pro Liter. Einer für die Marke geht vor, sonst gilt der neueste."""
    m = (marke or "").strip().lower()
    passt = [r for r in db.all("SELECT * FROM karten_rabatte WHERE karte_id=?", (karte,))
             if (not r["ab"] or not d or r["ab"] <= d) and (not r["marke"] or r["marke"].strip().lower() in m)]
    return max(passt, key=lambda r: (bool(r["marke"]), r["ab"] or "", r["id"]))["je_liter"] if passt else 0


def aktueller_km(db, fz):
    return db.wert("SELECT MAX(k) FROM (SELECT MAX(km) k FROM buchungen WHERE fahrzeug_id=? UNION ALL "
                   "SELECT MAX(km) FROM reparaturen WHERE fahrzeug_id=?)", (fz, fz))


def _staende(db, fz):
    """[(datum, km)] aus Tankungen, aufsteigend."""
    out = []
    for r in db.all("SELECT b.datum, MAX(t.km) km FROM tankungen t JOIN buchungen b ON b.id=t.buchung_id WHERE t.fahrzeug_id=? AND b.datum IS NOT NULL "
                    "AND t.km IS NOT NULL GROUP BY b.datum ORDER BY b.datum", (fz,)):
        if not out or r["km"] >= out[-1][1]:
            out.append((r["datum"], r["km"]))
    return out


def _km_am(st, d):
    """km-Stand am Tag d, zwischen zwei Tankungen gleichmäßig verteilt."""
    i = bisect_right([x[0] for x in st], d)
    if i == 0:
        return st[0][1]
    if i == len(st):
        return st[-1][1]
    (d0, k0), (d1, k1) = st[i - 1], st[i]
    t = (date.fromisoformat(d) - date.fromisoformat(d0)).days / max((date.fromisoformat(d1) - date.fromisoformat(d0)).days, 1)
    return k0 + (k1 - k0) * t


def anteile(db, gruppe, d=None):
    """{fahrzeug_id: Anteil 0..1} für gemeinsame Kosten vom Tag d. Leer/unter 1 zusammen: Der Rest bleibt bei der Gruppe.
    Nach km zählt das Kalenderjahr, aber nur der Zeitraum, in dem alle Fahrzeuge schon erfasst sind."""
    d = d or date.today().isoformat()
    g = db.one("SELECT * FROM gruppen WHERE id=?", (gruppe,))
    mit = [m for m in db.all("SELECT g.*, f.einheit FROM gruppe_fahrzeuge g JOIN fahrzeuge f ON f.id=g.fahrzeug_id WHERE gruppe_id=?", (gruppe,))
           if (not m["ab"] or m["ab"] <= d) and (not m["bis"] or d <= m["bis"])]
    if not mit or not g or g["modus"] == "keine":
        return {}
    if g["modus"] == "prozent":
        return {m["fahrzeug_id"]: (m["prozent"] or 0) / 100 for m in mit}
    if g["modus"] == "gleich" or len(mit) == 1:
        return {m["fahrzeug_id"]: 1 / len(mit) for m in mit}
    st = {m["fahrzeug_id"]: _staende(db, m["fahrzeug_id"]) for m in mit}
    if any(len(x) < 2 for x in st.values()) or any(m["einheit"] != "km" for m in mit):
        return {}
    von = max([d[:4] + "-01-01"] + [x[0][0] for x in st.values()])
    bis = d[:4] + "-12-31"
    km = {f: _km_am(x, bis) - _km_am(x, von) for f, x in st.items()} if von < bis else {}
    ges = sum(km.values())
    return {f: k / ges for f, k in km.items()} if ges > 0 else {}


def gemeinsame(db, fz):
    """[(buchung-Zeile, Anteil in Cent)] aus allen Gruppen, zu denen das Fahrzeug gehört."""
    out, merk = [], {}
    for b in db.all(f"""SELECT b.*, k.name kat, k.symbol, k.farbe, g.name gruppe, CASE b.art WHEN 'einnahme' THEN -{MEIN} ELSE {MEIN} END m
            FROM buchungen b JOIN gruppen g ON g.id=b.gruppe_id LEFT JOIN kategorien k ON k.id=b.kategorie_id
            WHERE b.art IN ('ausgabe','einnahme') AND b.gruppe_id IN (SELECT gruppe_id FROM gruppe_fahrzeuge WHERE fahrzeug_id=?)""", (fz,)):
        s = (b["gruppe_id"], b["datum"])
        if s not in merk:
            merk[s] = anteile(db, b["gruppe_id"], b["datum"])
        a = merk[s].get(fz)
        if a:
            out.append((b, round(b["m"] * a)))
    return out


def fahrzeug_werte(db, fz):
    t = tankliste(db, fz)
    w = dict(km=aktueller_km(db, fz), tankungen=len(t), liter=sum(r["ml"] for r in t) / 1000, sprit=sum(r["mein"] for r in t),
             sprit_firma=sum(r["betrag"] for r in t if r["firma"]), rabatt=sum(r["rabatt"] or 0 for r in t if not r["firma"]), ohne_km=sum(r["km"] is None for r in t),
             gefahren=None, verbrauch=None, letzter=None, bester=None, sprit100=None, reichweite=None, start_km=None,
             start_datum=None, betrieb_km=None)
    w["preis"] = sum(r["betrag"] for r in t) / 100 / w["liter"] if w["liter"] else None
    mk = [i for i, r in enumerate(t) if r["km"] is not None]
    if mk:
        w["start_km"], w["start_datum"] = t[mk[0]]["km"], min((t[i]["datum"] for i in mk if t[i]["datum"]), default=None)
        w["gefahren"] = t[mk[-1]]["km"] - t[mk[0]]["km"]
    voll = [i for i, r in enumerate(t) if r["grenze"]]
    if len(voll) > 1 and t[voll[-1]]["km"] > t[voll[0]]["km"]:
        a, z = voll[0], voll[-1]
        strecke = t[z]["km"] - t[a]["km"]
        w["verbrauch"] = sum(r["ml"] for r in t[a + 1:z + 1]) / 1000 / strecke * 100
        w["sprit100"] = sum(r["mein"] for r in t[a + 1:z + 1]) / strecke * 100
        werte = [r["verbrauch"] for r in t if r["verbrauch"]]
        w["letzter"], w["bester"] = werte[-1], min(werte)
        tank = db.wert("SELECT tank FROM fahrzeuge WHERE id=?", (fz,))
        if tank:
            w["reichweite"] = tank / w["verbrauch"] * 100
    # Kosten nach Kategorie; Einnahmen (Verkauf von Teilen) mindern die Kosten
    w["kategorien"] = db.all(f"""SELECT COALESCE(k.name,'Ohne Kategorie') name, k.symbol, k.farbe,
        SUM(CASE b.art WHEN 'einnahme' THEN -{MEIN} ELSE {MEIN} END) summe FROM buchungen b LEFT JOIN kategorien k
        ON k.id=b.kategorie_id WHERE b.fahrzeug_id=? AND b.art IN ('ausgabe','einnahme') GROUP BY k.id ORDER BY summe DESC""", (fz,))
    kat = {r["name"]: dict(r) for r in w["kategorien"]}
    teil = gemeinsame(db, fz)
    for b, m in teil:                          # Anteil an gemeinsamen Kosten (Wechselkennzeichen, ÖAMTC …)
        k = kat.setdefault(b["kat"] or "Ohne Kategorie", dict(name=b["kat"] or "Ohne Kategorie", symbol=b["symbol"], farbe=b["farbe"], summe=0))
        k["summe"] += m
    w["kategorien"] = sorted(kat.values(), key=lambda r: -r["summe"])
    w["gemeinsam"] = sum(m for _b, m in teil)
    w["gesamt"] = sum(r["summe"] for r in w["kategorien"])
    # Laufende Kosten seit der ersten Tankung (ohne Anschaffungen); davor und ohne Datum/km getrennt ausweisen
    laufend = davor = unklar = 0
    tank_buch = {r["buchung_id"] for r in t}
    for b in db.all(f"SELECT id,datum,km,einmalig,CASE art WHEN 'einnahme' THEN -{MEIN} ELSE {MEIN} END m FROM buchungen "
                    "WHERE fahrzeug_id=? AND art IN ('ausgabe','einnahme')", (fz,)):
        if b["id"] in tank_buch or b["einmalig"]:
            continue
        if w["start_km"] is None or (not b["datum"] and b["km"] is None):
            unklar += b["m"]
        elif (b["km"] < w["start_km"]) if b["km"] is not None else (b["datum"] < (w["start_datum"] or "")):
            davor += b["m"]
        else:
            laufend += b["m"]
    for b, m in teil:
        if b["einmalig"]:
            continue
        if w["start_datum"] is None or not b["datum"]:
            unklar += m
        elif b["datum"] < w["start_datum"][:4]:
            davor += m
        else:
            laufend += m
    w.update(laufend=laufend, davor=davor, unklar=unklar)
    if w["gefahren"]:
        w["betrieb_km"] = (sum(r["mein"] for r in t[mk[0] + 1:]) + laufend) / 100 / w["gefahren"]
    return w


# ---------------------------------------------------------------- Was das Fahrzeug wert ist
def kaufpreis(db, fz):
    """(Cent oder None, 'eingetragen' | 'buchung' | None) – eingetragen beim Fahrzeug, sonst die Buchungen der Kategorie „Fahrzeug: Kauf“"""
    p = db.wert("SELECT kauf_preis FROM fahrzeuge WHERE id=?", (fz,))
    if p is not None:
        return p, "eingetragen"
    b = db.wert("SELECT SUM(b.betrag) FROM buchungen b JOIN kategorien k ON k.id=b.kategorie_id WHERE b.fahrzeug_id=? AND b.art='ausgabe' AND k.name='Fahrzeug: Kauf'", (fz,))
    return (b, "buchung") if b else (None, None)


def fahrzeug_wert(db, fz):
    """(Cent, Datum) der letzten Schätzung oder None"""
    r = db.one("SELECT wert, datum FROM fahrzeug_werte WHERE fahrzeug_id=? ORDER BY datum DESC LIMIT 1", (fz,))
    return (r["wert"], r["datum"]) if r else None


def aus_vergleich(preise, abschlag=0):
    """Mittlerer Preis (Median) aus Vergleichspreisen in Cent, abzüglich Abschlag in %, auf 50 € gerundet"""
    p = sorted(preise)
    m = p[len(p) // 2] if len(p) % 2 else (p[len(p) // 2 - 1] + p[len(p) // 2]) / 2
    return round(m * (1 - abschlag / 100) / 5000) * 5000


def wertverlust(db, fz):
    """dict(kauf, quelle, wert, stand, verkauft, verlust, jahr, je_km) – fehlt etwas, steht dort None"""
    f = db.one("SELECT * FROM fahrzeuge WHERE id=?", (fz,))
    kauf, quelle = kaufpreis(db, fz)
    verkauft = f["verkauf_preis"] is not None
    w = (f["verkauf_preis"], f["verkauf_datum"]) if verkauft else fahrzeug_wert(db, fz) or (None, None)
    r = dict(kauf=kauf, quelle=quelle, wert=w[0], stand=w[1], verkauft=verkauft, verlust=None, jahr=None, je_km=None)
    if kauf is None or w[0] is None:
        return r
    r["verlust"] = kauf - w[0]
    ab = f["kauf_datum"] or (db.wert("SELECT MIN(b.datum) FROM buchungen b JOIN kategorien k ON k.id=b.kategorie_id WHERE b.fahrzeug_id=? AND k.name='Fahrzeug: Kauf'", (fz,))
                             if quelle == "buchung" else None)
    if ab and w[1]:
        tage_ = (date.fromisoformat(w[1]) - date.fromisoformat(ab)).days
        if tage_ >= 90:                         # nach ein paar Tagen wäre „pro Jahr“ geraten
            r["jahr"] = round(r["verlust"] * 365.25 / tage_)
    km = aktueller_km(db, fz)
    if f["kauf_km"] is not None and km and km - f["kauf_km"] >= 500:
        r["je_km"] = r["verlust"] / 100 / (km - f["kauf_km"])
    return r


def km_problem(db, fz, d, km, ausser_buchung=None):
    """Passt der km-Stand zum Datum? Vergleicht mit den Tankungen davor und danach. Text oder None.
    Auf volle Tausend gerundete Stände (54.000) dürfen bis zu 1.000 abweichen."""
    if not d or km is None:
        return None
    luft = 999 if km % 1000 == 0 else 0
    sql = """SELECT t.km, b.datum FROM tankungen t JOIN buchungen b ON b.id=t.buchung_id
             WHERE t.fahrzeug_id=? AND t.km IS NOT NULL AND b.id IS NOT ? AND b.datum{}? ORDER BY t.km {} LIMIT 1"""
    vor = db.one(sql.format("<", "DESC"), (fz, ausser_buchung, d))
    nach = db.one(sql.format(">", "ASC"), (fz, ausser_buchung, d))
    if vor and km + luft < vor["km"]:
        return f"Am {datum(vor['datum'])} waren es schon {zahl(vor['km'])}."
    if nach and km - luft > nach["km"]:
        return f"Am {datum(nach['datum'])} waren es erst {zahl(nach['km'])}."
    return None


def service_stand(db, fz=None, heute=None):
    """Alle Teile/Arbeiten mit Fälligkeit. stufe: 'faellig' | 'bald' | 'ok' | '' (ohne Intervall, erledigt oder schon neu gemacht)."""
    heute = heute or date.today().isoformat()
    rows = [dict(r) for r in db.all("""SELECT t.*, t.name arbeit, r.fahrzeug_id, r.datum, r.km, r.name reparatur, r.status, f.name fahrzeug, f.einheit
        FROM teile t JOIN reparaturen r ON r.id=t.reparatur_id JOIN fahrzeuge f ON f.id=r.fahrzeug_id
        WHERE (? IS NULL OR r.fahrzeug_id=?) AND r.status='fertig' AND f.archiv=0 ORDER BY COALESCE(r.datum,''), COALESCE(r.km,0), t.id""", (fz, fz))]
    neueste, km_stand = {}, {}
    for r in rows:
        neueste[(r["fahrzeug_id"], r["arbeit"].strip().lower())] = r["id"]
    for r in rows:
        f = r["fahrzeug_id"]
        if f not in km_stand:
            km_stand[f] = aktueller_km(db, f)
        r["bei_km"] = r["km"] + r["intervall_km"] if r["km"] is not None and r["intervall_km"] else None
        r["bei_datum"] = monate_dazu(r["datum"], r["intervall_monate"]) if r["datum"] and r["intervall_monate"] else None
        r["noch_km"] = r["bei_km"] - km_stand[f] if r["bei_km"] is not None and km_stand[f] is not None else None
        r["noch_tage"] = (date.fromisoformat(r["bei_datum"]) - date.fromisoformat(heute)).days if r["bei_datum"] else None
        r["ueberholt"] = neueste[(f, r["arbeit"].strip().lower())] != r["id"]
        r["stufe"] = ""
        if not r["ueberholt"] and not r["erledigt"] and (r["noch_km"] is not None or r["noch_tage"] is not None):
            k, t = r["noch_km"], r["noch_tage"]
            r["stufe"] = ("faellig" if (k is not None and k <= 0) or (t is not None and t <= 0) else
                          "bald" if (k is not None and k <= 1000) or (t is not None and t <= 30) else "ok")
    return rows


def noch_text(s):
    """„noch 3.200 km / 2 Monate“ bzw. „107 km überfällig“."""
    t = []
    if s["noch_km"] is not None:
        t.append(f"{zahl(-s['noch_km'])} {s['einheit']} überfällig" if s["noch_km"] <= 0 else f"noch {zahl(s['noch_km'])} {s['einheit']}")
    if s["noch_tage"] is not None:
        n = abs(s["noch_tage"])
        w = f"{n} Tag{'e' if n != 1 else ''}" if n < 62 else f"{round(n / 30.44)} Monate"
        t.append(f"seit {w.replace('Monate', 'Monaten').replace('Tage', 'Tagen')} überfällig" if s["noch_tage"] <= 0 else f"noch {w}")
    return ", ".join(t)


# ---------------------------------------------------------------- Reparaturen
def zusammenfassen(db, name, buchungen, reparaturen):
    """Mehrere Kosten und/oder Reparaturen zu einer machen. Buchungen bleiben als einzelne Zahlungen, die Summen ändern sich nicht.
    → id der neuen Reparatur. Fehler, wenn verschiedene Fahrzeuge betroffen sind."""
    qb, qr = ",".join("?" * len(buchungen)), ",".join("?" * len(reparaturen))
    b = db.all(f"SELECT * FROM buchungen WHERE id IN ({qb}) OR reparatur_id IN ({qr})", list(buchungen) + list(reparaturen))
    r = db.all(f"SELECT * FROM reparaturen WHERE id IN ({qr})", list(reparaturen))
    fz = {x["fahrzeug_id"] for x in b + r}
    if len(fz) != 1 or None in fz:
        raise ValueError("Alle Einträge müssen zum selben Fahrzeug gehören.")
    if any(x["art"] != "ausgabe" for x in b):
        raise ValueError("Einnahmen lassen sich nicht in eine Reparatur aufnehmen.")
    daten = [x["datum"] for x in r + b if x["datum"]]
    kms = [x["km"] for x in r + b if x["km"] is not None]
    notizen = list(dict.fromkeys(x["notiz"] for x in r + b if x["notiz"]))
    with db.con:
        i = db._save("reparaturen", dict(fahrzeug_id=fz.pop(), name=name, datum=max(daten, default=None), km=max(kms, default=None),
                                         notiz="\n".join(notizen) or None))
        mit_teilen = {x[0] for x in db.con.execute(f"SELECT DISTINCT reparatur_id FROM teile WHERE reparatur_id IN ({qr})", list(reparaturen))}
        for x in b:                             # aus jeder Zahlung ohne eigene Teile wird ein Teil mit Preis
            if x["reparatur_id"] not in mit_teilen:
                db._save("teile", dict(reparatur_id=i, name=x["text"], preis=x["betrag"]))
            db._save("buchungen", dict(reparatur_id=i), x["id"])
            db.con.execute("UPDATE dateien SET reparatur_id=? WHERE buchung_id=?", (i, x["id"]))
        for x in r:
            db.con.execute("UPDATE teile SET reparatur_id=? WHERE reparatur_id=?", (i, x["id"]))
            db.con.execute("UPDATE dateien SET reparatur_id=? WHERE reparatur_id=?", (i, x["id"]))
            db.con.execute("DELETE FROM reparaturen WHERE id=?", (x["id"],))
    return i


# ---------------------------------------------------------------- Spritpreise
def getankt_verglichen(db, gebiet, sorte="diesel", fz=None):
    """Tankungen mit dem Median im Gebiet am selben Tag: [dict(…, median, unterschied (Zehntel-Cent/l), gespart (Cent))]"""
    out = []
    for t in db.all("""SELECT t.*, b.datum, b.betrag, f.name fahrzeug, f.farbe, p.median FROM tankungen t JOIN buchungen b ON b.id=t.buchung_id
            JOIN fahrzeuge f ON f.id=t.fahrzeug_id LEFT JOIN spritpreise p ON p.datum=b.datum AND p.sorte=f.sorte AND p.gebiet=?
            WHERE b.datum IS NOT NULL AND f.sorte=? AND (? IS NULL OR t.fahrzeug_id=?) ORDER BY b.datum""", (gebiet, sorte, fz, fz)):
        d = dict(t)
        d["unterschied"] = t["preis"] - t["median"] if t["median"] else None
        d["gespart"] = round(-d["unterschied"] * t["ml"] / 1000 / 10) if t["median"] else None
        out.append(d)
    return out


# ---------------------------------------------------------------- „Was ist noch zu tun?“
def hinweise(db, heute=None, termine=True):
    """[(farbe, text, ziel)] – ziel ist ein Bereich oder (Bereich, Zusatz). termine=False: nur Monatsplan, nichts zum Bestätigen."""
    out = []
    n = len(faellige(db, heute)) if termine else 0
    if n:
        out.append(("#dc2626", f"{n} regelmäßige Zahlung{'en' if n > 1 else ''} fällig – bestätigen", ("faellig", None)))
    for s in service_stand(db, heute=heute):
        if s["stufe"] in ("faellig", "bald"):
            out.append(("#dc2626" if s["stufe"] == "faellig" else "#d97706", f"{s['fahrzeug']}: {s['arbeit']} – {noch_text(s)}", ("fahrzeuge", s["fahrzeug_id"])))
    gemeldet = set()
    for b in db.all("SELECT b.*, f.name fz FROM buchungen b JOIN fahrzeuge f ON f.id=b.fahrzeug_id WHERE b.km IS NOT NULL "
                    "AND b.datum IS NOT NULL"):
        p = km_problem(db, b["fahrzeug_id"], b["datum"], b["km"], b["id"])
        s = b["reparatur_id"] or -b["id"]
        if p and s not in gemeldet:
            gemeldet.add(s)
            out.append(("#d97706", f"{b['fz']}: km-Stand bei „{b['text']}“ prüfen. {p}", ("buchung", b["id"])))
    for f in db.all("SELECT f.id, f.name, COUNT(*) n FROM tankungen t JOIN fahrzeuge f ON f.id=t.fahrzeug_id WHERE t.km IS NULL AND f.archiv=0 GROUP BY f.id ORDER BY f.name"):
        out.append(("#d97706", f"{f['name']}: {f['n']} Tankung{'en' if f['n'] > 1 else ''} ohne km-Stand", ("tanken", f["id"])))
    for z in db.all("SELECT * FROM sparziele WHERE archiv=0 AND ziel IS NOT NULL"):
        if sparstand(db, z["id"]) >= z["ziel"] and any(fix_aktiv(f) for f in db.all("SELECT * FROM fixkosten WHERE sparziel_id=?", (z["id"],))):
            out.append(("#16a34a", f"Sparziel „{z['name']}“ ist erreicht – Sparrate umleiten?", ("sparen", 0)))
    for p in personen_stand(db):
        if p["offen"] > 0:
            out.append(("#6b7280", f"{p['name']}: {euro(p['offen'])} offen" + (f" seit {datum(p['seit'])}" if p["seit"] else ""), ("fixkosten", 1)))
    n = db.wert("SELECT COUNT(*) FROM buchungen WHERE datum IS NULL")
    if n:
        out.append(("#6b7280", f"{n} Buchung{'en' if n > 1 else ''} ohne Datum – fehlen in den Monatszahlen", ("buchungen", "ohne_datum")))
    n = db.wert("SELECT COUNT(*) FROM buchungen WHERE kategorie_id IS NULL AND art IN ('ausgabe','einnahme')")
    if n:
        out.append(("#6b7280", f"{n} Buchung{'en' if n > 1 else ''} ohne Kategorie", ("buchungen", "ohne_kategorie")))
    heute = heute or date.today().isoformat()
    for k in nach_kategorie(db, int(heute[:4]), int(heute[5:7])):
        if k["budget"] and k["summe"] > k["budget"]:
            out.append(("#d97706", f"Budget {k['name']}: {euro(k['summe'])} von {euro(k['budget'])} diesen Monat", ("sparen", 2)))
    return out


# ---------------------------------------------------------------- Monatsplan
AUTO = ("Sprit", "Vignette & Maut")


def _gruppe(kategorie, fahrzeug=False):
    k = kategorie or "Ohne Kategorie"
    return "Fahrzeuge" if fahrzeug or k in AUTO or k.startswith("Fahrzeug") else k


def monatsplan(db, heute=None):
    """Ein Durchschnittsmonat: dict(einnahmen=[…], posten=[…], einnahme, fix, budget, sparen, rest) in Cent.
    posten: dict(key, id, art fix|budget|sparen, name, gruppe, farbe, symbol, monat, wie). Es zählt der eigene Anteil.
    Deckt sich ein Budget mit Fixkosten derselben Kategorie, zählt nur, was darüber hinausgeht."""
    ein, posten, je_kat = [], [], {}
    for x in db.all("""SELECT x.*, k.name kat, k.symbol, k.farbe FROM fixkosten x LEFT JOIN kategorien k ON k.id=x.kategorie_id ORDER BY x.name"""):
        if not fix_aktiv(x, heute):
            continue
        m, wie = pro_monat(x), rhythmus_text(x["rhythmus"], x["einheit"])
        if x["art"] == "einnahme":
            ein.append(dict(id=x["id"], name=x["name"], kat=x["kat"], monat=m, quelle="regelmaessig"))
            continue
        spar = x["art"] == "sparen"
        if not spar:
            je_kat[x["kategorie_id"]] = je_kat.get(x["kategorie_id"], 0) + m
        posten.append(dict(key=f"x{x['id']}", id=x["id"], art="sparen" if spar else "fix", name=x["name"], gruppe="Sparen" if spar else _gruppe(x["kat"], x["fahrzeug_id"] or x["gruppe_id"]),
                           farbe="#7c3aed" if spar else x["farbe"], symbol="sparschwein" if spar else x["symbol"], monat=m, wie=wie))
    if not any(e["kat"] == "Gehalt" for e in ein):      # noch kein laufendes Gehalt angelegt: das letzte normale Gehalt nehmen
        g = letztes_gehalt(db)
        if g:
            ein.insert(0, dict(id=g["id"], name=f"Letztes Gehalt vom {datum(g['datum'])}", kat="Gehalt", monat=g["betrag"], quelle="letztes"))
    for k in db.all("SELECT * FROM kategorien WHERE art='ausgabe' AND archiv=0 AND budget>0 ORDER BY name"):
        m = k["budget"] - je_kat.get(k["id"], 0)
        if m > 0:
            posten.append(dict(key=f"b{k['id']}", id=k["id"], art="budget", name=k["name"], gruppe=_gruppe(k["name"]), farbe=k["farbe"], symbol=k["symbol"], monat=m,
                               wie="Budget" + (" über die Fixkosten hinaus" if k["id"] in je_kat else "")))
    r = dict(einnahmen=ein, posten=sorted(posten, key=lambda p: -p["monat"]), einnahme=sum(e["monat"] for e in ein))
    for a in ("fix", "budget", "sparen"):
        r[a] = sum(p["monat"] for p in posten if p["art"] == a)
    r["rest"] = r["einnahme"] - r["fix"] - r["budget"] - r["sparen"]
    return r


def letztes_gehalt(db):
    return db.one("SELECT b.* FROM buchungen b JOIN kategorien k ON k.id=b.kategorie_id WHERE b.art='einnahme' AND k.name='Gehalt' AND b.sonder=0 AND b.datum IS NOT NULL "
                  "ORDER BY b.datum DESC, b.id DESC LIMIT 1")


def plan_gruppen(plan):
    """[(name, farbe, cent)] – Fixkosten und Budgets je Gruppe nach Größe, danach Sparen"""
    g = {}
    for p in plan["posten"]:
        z = g.setdefault(p["gruppe"], [p["gruppe"], p["farbe"], 0])     # Farbe des größten Postens
        z[2] += p["monat"]
    g = [z for z in sorted(g.values(), key=lambda z: (z[0] == "Sparen", -z[2])) if z[2] > 0]
    belegt = {"#7c3aed"} if g and g[-1][0] == "Sparen" else set()
    for z in g:                                 # gleiche Farben im Balken wären nicht zu unterscheiden
        if z[0] != "Sparen" and (z[1] or "").lower() in belegt | {""}:
            z[1] = next((f for f in ("#2563eb", "#16a34a", "#d97706", "#0891b2", "#db2777", "#65a30d", "#92400e", "#dc2626", "#374151") if f not in belegt), "#6b7280")
        belegt.add(z[1].lower())
    return [tuple(z) for z in g]


def plan_hinweise(db, plan, heute=None):
    """[(farbe, text, ziel oder None)] – nur Tatsachen aus den eigenen Zahlen, keine Ratschläge"""
    h, out = heute or date.today().isoformat(), []
    ein, posten = plan["einnahme"], plan["posten"]
    if ein and plan["rest"] < 0:
        out.append(("#dc2626", f"Verplant ist mehr, als hereinkommt: es fehlen {euro(-plan['rest'])} im Monat", None))
    g = letztes_gehalt(db)
    fest = [e for e in plan["einnahmen"] if e["kat"] == "Gehalt" and e["quelle"] == "regelmaessig"]
    if g and len(fest) == 1 and abs(g["betrag"] - fest[0]["monat"]) > max(500, fest[0]["monat"] / 100) and g["datum"] >= monate_dazu(h, -3):
        out.append(("#d97706", f"Dein letztes Gehalt war {euro(g['betrag'])}, im Plan stehen {euro(fest[0]['monat'])}", ("fix", fest[0]["id"])))
    ab = monate_dazu(h, -12)
    for p in posten:
        if p["art"] != "fix":
            continue
        v = [x for x in preisverlauf(db, p["id"]) if x[2]]
        if v and v[-1][2] > 0 and ab <= v[-1][0] <= h:
            f = db.one("SELECT * FROM fixkosten WHERE id=?", (p["id"],))
            out.append(("#dc2626", f"{p['name']} wurde am {datum(v[-1][0])} um {euro(v[-1][2])} teurer, das sind {euro(round(v[-1][2] * mal_im_jahr(f)))} im Jahr", ("fix", p["id"])))
    kosten = [p for p in posten if p["art"] != "sparen"]
    if ein and len(kosten) > 3:
        drei = kosten[:3]
        out.append(("#2563eb", f"Die drei größten Posten ({', '.join(p['name'] for p in drei)}) brauchen {zahl(100 * sum(p['monat'] for p in drei) / ein, 0)} % deines Einkommens", None))
    abos = [p for p in kosten if p["gruppe"] == "Abos & Mitgliedschaften" and p["art"] == "fix"]
    if len(abos) > 1:
        out.append(("#db2777", f"{len(abos)} Abos und Mitgliedschaften kosten zusammen {euro(sum(p['monat'] for p in abos) * 12)} im Jahr", None))
    selten = [x for x in db.all("SELECT * FROM fixkosten WHERE art='ausgabe'") if fix_aktiv(x, h) and mal_im_jahr(x) <= 4.01]
    if selten:
        out.append(("#0891b2", f"Für Zahlungen, die nur ein paar Mal im Jahr kommen, brauchst du im Schnitt {euro(sum(pro_monat(x) for x in selten))} im Monat auf der Seite", None))
    erster = date.fromisoformat(h).replace(day=1)
    drei_monate = [monate_dazu(erster.isoformat(), -i)[:7] for i in (1, 2, 3)]
    for k in db.all("SELECT * FROM kategorien WHERE art='ausgabe' AND budget>0"):
        s = [db.wert(f"SELECT COALESCE(SUM({MEIN}),0) FROM buchungen WHERE art='ausgabe' AND kategorie_id=? AND datum LIKE ?", (k["id"], m + "%")) for m in drei_monate]
        if all(s) and sum(s) / 3 > k["budget"] * 1.05:
            out.append(("#d97706", f"{k['name']}: im Schnitt {euro(round(sum(s) / 3))} in den letzten drei Monaten, geplant sind {euro(k['budget'])}", ("sparen", 2)))
    return out


# ---------------------------------------------------------------- Jahresrückblick
def jahresrueckblick(db, jahr):
    r = dict(jahr=jahr, summen=summen(db, jahr), vorjahr=summen(db, jahr - 1), kategorien=nach_kategorie(db, jahr)[:8],
             groesste=db.all(f"SELECT text, datum, {MEIN} m FROM buchungen WHERE art='ausgabe' AND datum LIKE ? AND fixkosten_id IS NULL ORDER BY m DESC LIMIT 5",
                             (f"{jahr}-%",)), fahrzeuge=[], preise=[])
    brutto = db.one("SELECT SUM(brutto) b, SUM(CASE WHEN brutto IS NOT NULL THEN betrag END) n FROM buchungen WHERE art='einnahme' AND datum LIKE ?", (f"{jahr}-%",))
    r["brutto"], r["netto"] = brutto["b"], brutto["n"]
    for f in db.all("SELECT * FROM fahrzeuge ORDER BY name"):
        k = db.wert(f"SELECT SUM(CASE art WHEN 'einnahme' THEN -{MEIN} ELSE {MEIN} END) FROM buchungen WHERE fahrzeug_id=? AND datum LIKE ?", (f["id"], f"{jahr}-%")) or 0
        k += sum(m for b, m in gemeinsame(db, f["id"]) if (b["datum"] or "").startswith(str(jahr)))
        st = _staende(db, f["id"])
        km = round(_km_am(st, f"{jahr}-12-31") - _km_am(st, f"{jahr}-01-01")) if st else 0
        li = db.wert("SELECT SUM(t.ml) FROM tankungen t JOIN buchungen b ON b.id=t.buchung_id WHERE t.fahrzeug_id=? AND b.datum LIKE ?", (f["id"], f"{jahr}-%")) or 0
        if k or km:
            r["fahrzeuge"].append(dict(name=f["name"], einheit=f["einheit"], kosten=k, km=km, liter=li / 1000))
    for f in db.all("SELECT id, name FROM fixkosten WHERE art='ausgabe'"):
        d = sum(x[2] for x in preisverlauf(db, f["id"]) if x[2] and x[0].startswith(str(jahr)))
        if d:
            r["preise"].append((f["name"], d))
    return r
