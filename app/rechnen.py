"""Alle Berechnungen: Monatszahlen, Fixkosten, Verbrauch, Service, Hinweise. Ohne Oberfläche, vollständig getestet.

Grundregeln:
* Jeder Euro ist genau einmal eine Buchung. Tanken, Fixkosten und Sparen zeigen Buchungen nur aus ihrem Blickwinkel.
* In Auswertungen zählt der eigene Anteil (anteil), am Konto der volle Betrag (betrag).
* Sparen und Umbuchungen sind keine Ausgaben.
"""
from datetime import date

from .core import datum, euro, monate_dazu, zahl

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
        COALESCE(SUM(CASE WHEN art='sparen' THEN {MEIN} END),0) gespart FROM buchungen WHERE {wo}""", args)
    d = dict(r)
    d["uebrig"] = d["einnahmen"] - d["ausgaben"] - d["gespart"]
    d["quote"] = 100 * d["gespart"] / d["einnahmen"] if d["einnahmen"] > 0 else None
    return d


def monatsreihe(db, jahr):
    return [summen(db, jahr, m) for m in range(1, 13)]


def nach_kategorie(db, jahr=None, monat=None, art="ausgabe"):
    wo, args = _zeitraum(jahr, monat)
    return db.all(f"""SELECT k.id, COALESCE(k.name,'Ohne Kategorie') name, k.symbol, k.farbe, k.budget, SUM({MEIN}) summe, COUNT(*) n
        FROM buchungen b LEFT JOIN kategorien k ON k.id=b.kategorie_id WHERE b.art=? AND {wo}
        GROUP BY k.id ORDER BY summe DESC""", [art] + args)


def kontostand(db, konto_id):
    """Startwert + alles, was auf dem Konto passiert ist (voller Betrag, auch Einträge ohne Datum)."""
    return db.wert("""SELECT start + COALESCE((SELECT SUM(CASE art WHEN 'einnahme' THEN betrag ELSE -betrag END)
        FROM buchungen WHERE konto_id=k.id),0) + COALESCE((SELECT SUM(betrag) FROM buchungen WHERE ziel_konto_id=k.id),0)
        FROM konten k WHERE id=?""", (konto_id,))


def sparstand(db, ziel_id):
    return db.wert("SELECT start + COALESCE((SELECT SUM(betrag) FROM buchungen WHERE sparziel_id=z.id AND art='sparen'),0) "
                   "FROM sparziele z WHERE id=?", (ziel_id,))


# ---------------------------------------------------------------- Vermögen
def wert_von(z):
    """Aktueller Wert in Cent: Stückzahl × Kurs, sonst der eingetragene Wert. None, solange kein Kurs da ist."""
    if z["menge"] is not None:
        return round(z["menge"] * z["kurs_eur"] * 100) if z["kurs_eur"] is not None else None
    return z["wert"]


def vermoegen(db):
    """Konten + Wertpapiere + andere Werte − Schulden. Sparziele zählen nicht extra: Das Geld liegt ja auf einem Konto."""
    v = dict(konten=sum(kontostand(db, k["id"]) for k in db.all("SELECT id FROM konten WHERE archiv=0")), papiere=0, sonst=0, schulden=0,
             gewinn=0, ohne_kurs=0)
    for z in db.all("SELECT * FROM werte WHERE archiv=0"):
        w = wert_von(z)
        if w is None:
            v["ohne_kurs"] += 1
            continue
        v["schulden" if z["art"] == "schuld" else "papiere" if z["menge"] is not None else "sonst"] += w
        if z["menge"] is not None and z["einstand"]:
            v["gewinn"] += w - z["einstand"]
    v["gesamt"] = v["konten"] + v["papiere"] + v["sonst"] - v["schulden"]
    return v


def verlauf_merken(db, heute=None):
    """Tagesstand für das Verlaufsdiagramm festhalten (pro Tag ein Eintrag, der letzte gilt)."""
    if not db.wert("SELECT (SELECT COUNT(*) FROM konten) + (SELECT COUNT(*) FROM werte)"):
        return
    v = vermoegen(db)
    if not v["ohne_kurs"]:                      # unvollständige Stände würden einen falschen Knick zeigen
        db.run("INSERT OR REPLACE INTO verlauf VALUES(?,?,?,?,?)",
               (heute or date.today().isoformat(), v["konten"], v["papiere"], v["sonst"], v["schulden"]))


def nachkauf(db, wid, menge, betrag, verkauf=False):
    """Kauf erhöht Stückzahl und Einstand; Verkauf mindert den Einstand im Verhältnis der Stücke. Fehlertext oder None."""
    z = db.one("SELECT * FROM werte WHERE id=?", (wid,))
    if verkauf:
        if menge > z["menge"] + 1e-9:
            return "So viele Stück hast du nicht."
        rest = max(0.0, z["menge"] - menge)
        ein = round(z["einstand"] * rest / z["menge"]) if z["einstand"] and z["menge"] else z["einstand"]
    else:
        rest, ein = z["menge"] + menge, (z["einstand"] or 0) + betrag
    db.save("werte", dict(menge=round(rest, 8), einstand=ein), wid)
    return None


# ---------------------------------------------------------------- Fixkosten
def pro_monat(zeile):
    b = zeile["anteil"] if zeile["anteil"] is not None else zeile["betrag"]
    return round(b / zeile["rhythmus"])


def fix_aktiv(zeile, heute=None):
    return not zeile["ende"] or zeile["ende"] >= (heute or date.today().isoformat())


def faellige(db, bis=None):
    """[(fixkosten-Zeile, datum)] – jede offene Fälligkeit bis zum Stichtag, auch mehrere pro Eintrag."""
    bis = bis or date.today().isoformat()
    out = []
    for f in db.all("SELECT * FROM fixkosten"):
        d, n = f["naechste"], 0
        while d <= bis and (not f["ende"] or d <= f["ende"]) and n < 60:
            out.append((f, d))
            d, n = naechster_termin(f, d), n + 1
    return sorted(out, key=lambda x: x[1])


def naechster_termin(f, ab):
    """Nächste Fälligkeit; hält den ursprünglichen Tag (31.) auch nach kurzen Monaten."""
    d = monate_dazu(ab, f["rhythmus"])
    tag = f["tag"] or int(ab[8:])
    erster = date.fromisoformat(d[:8] + "01")
    import calendar
    return erster.replace(day=min(tag, calendar.monthrange(erster.year, erster.month)[1])).isoformat()


def fix_buchen(db, f, d, betrag=None):
    """Eine Fälligkeit als Buchung übernehmen und den nächsten Termin setzen. betrag weicht ab → Anteil im selben Verhältnis."""
    b = f["betrag"] if betrag is None else betrag
    anteil = f["anteil"]
    if anteil is not None and b != f["betrag"]:
        anteil = round(b * anteil / f["betrag"]) if f["betrag"] else b
    with db.con:
        i = db._save("buchungen", dict(art=f["art"], datum=d, betrag=b, anteil=anteil, text=f["name"],
                                       kategorie_id=f["kategorie_id"], konto_id=f["konto_id"], fahrzeug_id=f["fahrzeug_id"],
                                       sparziel_id=f["sparziel_id"], fixkosten_id=f["id"]))
        _weiter(db, f["id"], d)
    return i


def fix_ueberspringen(db, f, d):
    with db.con:
        _weiter(db, f["id"], d)


def _weiter(db, fid, d):
    f = db.one("SELECT * FROM fixkosten WHERE id=?", (fid,))
    n = naechster_termin(f, d)
    if n > f["naechste"]:
        db._save("fixkosten", dict(naechste=n), fid)


# ---------------------------------------------------------------- Fahrzeuge
def tankliste(db, fz):
    """Tankungen nach km sortiert, mit gefahrenen km und Verbrauch.
    Verbrauch nur von Volltankung zu Volltankung; Teilbetankungen dazwischen zählen mit. Die erste ist der Startpunkt."""
    rows = [dict(r) for r in db.all("""SELECT t.*, b.datum, b.betrag, b.notiz, b.konto_id FROM tankungen t
        JOIN buchungen b ON b.id=t.buchung_id WHERE t.fahrzeug_id=? ORDER BY t.km, b.datum, t.id""", (fz,))]
    voll_km, ml, cent, davor = None, 0, 0, None
    for r in rows:
        r["gefahren"] = r["km"] - davor if davor is not None else None
        r["verbrauch"] = r["kosten100"] = None
        davor = r["km"]
        ml, cent = ml + r["ml"], cent + r["betrag"]
        if r["voll"]:
            if voll_km is not None and r["km"] > voll_km:
                strecke = r["km"] - voll_km
                r["verbrauch"] = ml / 1000 / strecke * 100
                r["kosten100"] = cent / strecke * 100
            voll_km, ml, cent = r["km"], 0, 0
    return rows


def aktueller_km(db, fz):
    return db.wert("SELECT MAX(k) FROM (SELECT MAX(km) k FROM buchungen WHERE fahrzeug_id=? UNION ALL "
                   "SELECT MAX(km) FROM service WHERE fahrzeug_id=?)", (fz, fz))


def fahrzeug_werte(db, fz):
    t = tankliste(db, fz)
    w = dict(km=aktueller_km(db, fz), tankungen=len(t), liter=sum(r["ml"] for r in t) / 1000, sprit=sum(r["betrag"] for r in t),
             gefahren=None, verbrauch=None, letzter=None, bester=None, sprit100=None, reichweite=None, start_km=None,
             start_datum=None, betrieb_km=None)
    w["preis"] = w["sprit"] / 100 / w["liter"] if w["liter"] else None
    if t:
        w["start_km"], w["start_datum"] = t[0]["km"], min((r["datum"] for r in t if r["datum"]), default=None)
        w["gefahren"] = t[-1]["km"] - t[0]["km"]
    voll = [i for i, r in enumerate(t) if r["voll"]]
    if len(voll) > 1 and t[voll[-1]]["km"] > t[voll[0]]["km"]:
        a, z = voll[0], voll[-1]
        strecke = t[z]["km"] - t[a]["km"]
        w["verbrauch"] = sum(r["ml"] for r in t[a + 1:z + 1]) / 1000 / strecke * 100
        w["sprit100"] = sum(r["betrag"] for r in t[a + 1:z + 1]) / strecke * 100
        werte = [r["verbrauch"] for r in t if r["verbrauch"]]
        w["letzter"], w["bester"] = werte[-1], min(werte)
        tank = db.wert("SELECT tank FROM fahrzeuge WHERE id=?", (fz,))
        if tank:
            w["reichweite"] = tank / w["verbrauch"] * 100
    # Kosten nach Kategorie; Einnahmen (Verkauf von Teilen) mindern die Kosten
    w["kategorien"] = db.all(f"""SELECT COALESCE(k.name,'Ohne Kategorie') name, k.symbol, k.farbe,
        SUM(CASE b.art WHEN 'einnahme' THEN -{MEIN} ELSE {MEIN} END) summe FROM buchungen b LEFT JOIN kategorien k
        ON k.id=b.kategorie_id WHERE b.fahrzeug_id=? AND b.art IN ('ausgabe','einnahme') GROUP BY k.id ORDER BY summe DESC""", (fz,))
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
    w.update(laufend=laufend, davor=davor, unklar=unklar)
    if w["gefahren"]:
        w["betrieb_km"] = (sum(r["betrag"] for r in t[1:]) + laufend) / 100 / w["gefahren"]
    return w


def km_problem(db, fz, d, km, ausser_buchung=None):
    """Passt der km-Stand zum Datum? Vergleicht mit den Tankungen davor und danach. Text oder None.
    Auf volle Tausend gerundete Stände (54.000) dürfen bis zu 1.000 abweichen."""
    if not d or km is None:
        return None
    luft = 999 if km % 1000 == 0 else 0
    sql = """SELECT t.km, b.datum FROM tankungen t JOIN buchungen b ON b.id=t.buchung_id
             WHERE t.fahrzeug_id=? AND b.id IS NOT ? AND b.datum{}? ORDER BY t.km {} LIMIT 1"""
    vor = db.one(sql.format("<", "DESC"), (fz, ausser_buchung, d))
    nach = db.one(sql.format(">", "ASC"), (fz, ausser_buchung, d))
    if vor and km + luft < vor["km"]:
        return f"Am {datum(vor['datum'])} waren es schon {zahl(vor['km'])}."
    if nach and km - luft > nach["km"]:
        return f"Am {datum(nach['datum'])} waren es erst {zahl(nach['km'])}."
    return None


def service_stand(db, fz=None, heute=None):
    """Service-Arbeiten mit Fälligkeit. stufe: 'faellig' | 'bald' | 'ok' | '' (ohne Intervall oder schon neu gemacht)."""
    heute = heute or date.today().isoformat()
    rows = [dict(r) for r in db.all("SELECT s.*, f.name fahrzeug, f.einheit FROM service s JOIN fahrzeuge f ON f.id=s.fahrzeug_id "
                                    "WHERE ? IS NULL OR s.fahrzeug_id=? ORDER BY s.fahrzeug_id, s.arbeit, s.km, s.datum, s.id", (fz, fz))]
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


# ---------------------------------------------------------------- „Was ist noch zu tun?“
def hinweise(db, heute=None):
    """[(farbe, text, ziel)] – ziel ist ein Bereich oder (Bereich, Zusatz)."""
    out = []
    n = len(faellige(db, heute))
    if n:
        out.append(("#dc2626", f"{n} Fixkosten fällig – bestätigen", ("fixkosten", "faellig")))
    for s in service_stand(db, heute=heute):
        if s["stufe"] in ("faellig", "bald"):
            teil = []
            if s["noch_km"] is not None:
                teil.append(f"{zahl(abs(s['noch_km']))} {s['einheit']} {'überfällig' if s['noch_km'] <= 0 else 'bis dahin'}")
            if s["noch_tage"] is not None:
                teil.append(f"{abs(s['noch_tage'])} Tage {'überfällig' if s['noch_tage'] <= 0 else 'bis dahin'}")
            out.append(("#dc2626" if s["stufe"] == "faellig" else "#d97706",
                        f"{s['fahrzeug']}: {s['arbeit']} – {', '.join(teil)}", ("fahrzeuge", s["fahrzeug_id"])))
    for b in db.all("SELECT b.*, f.name fz FROM buchungen b JOIN fahrzeuge f ON f.id=b.fahrzeug_id WHERE b.km IS NOT NULL "
                    "AND b.datum IS NOT NULL"):
        p = km_problem(db, b["fahrzeug_id"], b["datum"], b["km"], b["id"])
        if p:
            out.append(("#d97706", f"{b['fz']}: km-Stand bei „{b['text']}“ prüfen. {p}", ("buchung", b["id"])))
    n = db.wert("SELECT COUNT(*) FROM buchungen WHERE datum IS NULL")
    if n:
        out.append(("#6b7280", f"{n} Buchung{'en' if n > 1 else ''} ohne Datum – fehlen in den Monatszahlen", ("buchungen", "ohne_datum")))
    n = db.wert("SELECT COUNT(*) FROM buchungen WHERE kategorie_id IS NULL AND art IN ('ausgabe','einnahme')")
    if n:
        out.append(("#6b7280", f"{n} Buchung{'en' if n > 1 else ''} ohne Kategorie", ("buchungen", "ohne_kategorie")))
    heute = heute or date.today().isoformat()
    for k in nach_kategorie(db, int(heute[:4]), int(heute[5:7])):
        if k["budget"] and k["summe"] > k["budget"]:
            out.append(("#d97706", f"Budget {k['name']}: {euro(k['summe'])} von {euro(k['budget'])} diesen Monat", ("sparen", "budget")))
    return out
