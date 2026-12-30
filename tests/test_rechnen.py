import pytest

from app import rechnen as R
from app.core import cent_lesen, euro, monate_dazu, zahl_lesen


def buch(db, art, betrag, datum="2026-05-10", **k):
    return db.save("buchungen", dict(art=art, betrag=betrag, datum=datum, text="x", **k))


@pytest.mark.parametrize("t,c", [("1.234,50 €", 123450), ("1234.5", 123450), ("12,5", 1250), ("1.234", 123400), ("−5", -500), ("", None), ("abc", None)])
def test_geld_lesen(t, c):
    assert cent_lesen(t) == c


def test_formate():
    assert euro(-123456789) == "−1.234.567,89 €" and euro(5, True) == "+0,05 €"
    assert zahl_lesen("1,595") == 1.595
    assert monate_dazu("2026-01-31", 1) == "2026-02-28" and monate_dazu("2026-11-30", 3) == "2027-02-28"


def test_sparen_ist_keine_ausgabe_und_anteil_zaehlt(db):
    buch(db, "einnahme", 200000)
    buch(db, "ausgabe", 80000, anteil=40000)
    buch(db, "sparen", 50000)
    buch(db, "umbuchung", 99900)
    s = R.summen(db, 2026, 5)
    assert (s["einnahmen"], s["ausgaben"], s["gespart"], s["uebrig"], s["quote"]) == (200000, 40000, 50000, 110000, 25)
    assert R.summen(db, 2026, 6)["ausgaben"] == 0


def test_kontostand_rechnet_vollen_betrag(db):
    a, b = db.save("konten", dict(name="Giro", start=10000)), db.save("konten", dict(name="Spar", start=0))
    buch(db, "ausgabe", 5000, konto_id=a, anteil=2500)
    buch(db, "einnahme", 7000, konto_id=a)
    buch(db, "sparen", 3000, konto_id=a, ziel_konto_id=b)
    assert R.kontostand(db, a) == 9000 and R.kontostand(db, b) == 3000


def test_verbrauch_mit_teilbetankung(db, auto, tanke):
    tanke("2026-01-01", 1000, 40)
    tanke("2026-01-10", 1500, 10, voll=False)
    tanke("2026-01-20", 2000, 40)
    t = R.tankliste(db, auto)
    assert [r["verbrauch"] for r in t] == [None, None, 5.0]
    w = R.fahrzeug_werte(db, auto)
    assert w["verbrauch"] == 5.0 and w["reichweite"] == 1000 and w["gefahren"] == 1000


def test_kosten_pro_km_ohne_altes_und_kauf(db, auto, tanke):
    tanke("2026-05-01", 10000, 40)
    tanke("2026-06-01", 11000, 50, 2)
    buch(db, "ausgabe", 500000, einmalig=1, fahrzeug_id=auto)
    buch(db, "ausgabe", 30000, datum="2026-04-01", km=9000, fahrzeug_id=auto)
    buch(db, "ausgabe", 7000, datum=None, fahrzeug_id=auto)
    buch(db, "ausgabe", 10000, datum="2026-05-20", km=10500, fahrzeug_id=auto)
    buch(db, "einnahme", 2000, datum="2026-05-21", fahrzeug_id=auto)
    w = R.fahrzeug_werte(db, auto)
    assert (w["laufend"], w["davor"], w["unklar"]) == (8000, 30000, 7000)
    assert w["betrieb_km"] == pytest.approx((100 + 80) / 1000)
    assert w["gesamt"] == 6000 + 10000 + 500000 + 30000 + 7000 + 10000 - 2000


def test_km_problem(db, auto, tanke):
    tanke("2026-12-03", 53210, 45)
    tanke("2026-12-26", 54075, 50)
    assert "schon 53.210" in R.km_problem(db, auto, "2026-12-14", 52000)
    assert R.km_problem(db, auto, "2026-12-14", 53500) is None
    assert R.km_problem(db, auto, "2026-12-29", 54000) is None and R.km_problem(db, auto, "2026-12-29", 54001)
    assert "erst 54.075" in R.km_problem(db, auto, "2026-12-14", 60000)


def fix(db, **k):
    return db.save("fixkosten", dict(dict(name="Miete", betrag=80000, rhythmus=1, einheit="monat", naechste="2026-01-31", tag=31), **k))


def test_fixkosten_faellig_und_monatsende(db):
    i = fix(db, anteil=40000)
    f = R.faellige(db, "2026-03-31")
    assert [d for _f, d in f] == ["2026-01-31", "2026-02-28", "2026-03-31"]
    for z, d in f:
        R.fix_buchen(db, z, d, 90000)
    assert db.wert("SELECT naechste FROM fixkosten WHERE id=?", (i,)) == "2026-04-30"
    assert db.wert("SELECT SUM(betrag) FROM buchungen") == 270000 and db.wert("SELECT SUM(anteil) FROM buchungen") == 135000


def test_freier_rhythmus(db):
    i = fix(db, betrag=1000, rhythmus=2, einheit="woche", naechste="2026-01-02", tag=2)
    z = db.one("SELECT * FROM fixkosten WHERE id=?", (i,))
    assert R.pro_monat(z) == 2174                              # nicht 2000: 26 × im Jahr
    assert [d for _f, d in R.faellige(db, "2026-01-31")] == ["2026-01-02", "2026-01-16", "2026-01-30"]
    fix(db, betrag=12000, rhythmus=1, einheit="jahr", naechste="2026-01-15", tag=15, ende="2026-06-30")
    assert R.pro_monat(db.one("SELECT * FROM fixkosten WHERE einheit='jahr'")) == 1000
    assert len([1 for f, _d in R.faellige(db, "2028-01-01") if f["einheit"] == "jahr"]) == 1
    assert (R.rhythmus_text(12, "monat"), R.rhythmus_text(2, "woche")) == ("jährlich", "alle 2 Wochen")
    db.save("fixkosten", dict(pause=1), i)
    assert not [1 for f, _d in R.faellige(db, "2028-01-01") if f["id"] == i]


def test_mitzahler(db):
    i = fix(db, name="Abo", betrag=2000, naechste="2026-01-05", tag=5, anteil=1300)
    with db.con:
        for n, b in (("Anna", 300), ("Ben", 400)):
            db.con.execute("INSERT INTO fix_mitzahler VALUES(?,?,?)", (i, R.person(db, n), b))
    for z, d in R.faellige(db, "2026-03-31"):
        R.fix_buchen(db, z, d)
    assert R.summen(db, 2026)["ausgaben"] == 3900 and R.summen(db, 2026)["einnahmen"] == 0
    db.save("zahlungen", dict(person_id=1, datum="2026-02-01", betrag=450))
    anna, ben = R.personen_stand(db)
    assert (anna["offen"], anna["seit"], anna["monat"]) == (450, "2026-02-05", 300) and (ben["offen"], ben["seit"]) == (1200, "2026-01-05")
    z = db.one("SELECT * FROM fixkosten")
    R.fix_buchen(db, z, "2026-04-05", 2200)                    # teurer: Mitzahler zahlen gleich viel, ich mehr
    assert db.wert("SELECT anteil FROM buchungen ORDER BY id DESC") == 1500


def test_sparrate_auf_konto_und_abschoepfen(db):
    g, u = db.save("konten", dict(name="Giro", start=100000)), db.save("konten", dict(name="Urlaub", start=0))
    fix(db, name="Urlaub", art="sparen", betrag=30000, naechste="2026-01-01", tag=1, konto_id=g, ziel_konto_id=u, auto=1)
    assert R.automatisch_buchen(db, "2026-02-15") == [("Urlaub", "2026-01-01"), ("Urlaub", "2026-02-01")]
    assert (R.kontostand(db, g), R.kontostand(db, u), R.kontostand(db, u, "2026-01-15")) == (40000, 60000, 30000)
    buch(db, "ausgabe", 45000, "2026-03-01", konto_id=u, erspart=1)
    s = R.summen(db, 2026, 3)
    assert s["ausgaben"] == 45000 and s["uebrig"] == 0          # belastet den Monat nicht
    assert R.abgleichen(db, u, 15100, "2026-03-31") == 100 and R.kontostand(db, u) == 15100


def test_sparrate_in_etf(db):
    g = db.save("konten", dict(name="Giro", start=300000, seit="2026-01-01"))
    w = db.save("werte", dict(name="ETF", art="etf", menge=50, einstand=600000, kurs_eur=140.0, seit="2026-01-01"))
    with db.con:
        R.kurs_merken(db, w, 100.0, "2026-01-01")
        R.kurs_merken(db, w, 140.0, "2026-01-05")
    vor = R.vermoegen(db)["gesamt"]
    fix(db, name="ETF-Rate", art="sparen", betrag=70000, naechste="2026-01-05", tag=5, konto_id=g, wert_id=w)
    i = R.fix_buchen(db, *R.faellige(db, "2026-01-05")[0])
    z = db.one("SELECT * FROM werte")
    assert R.bestand(db, z) == (55, 670000) and R.wert_von(db, z) == 770000
    assert R.vermoegen(db)["gesamt"] == vor == 1000000           # Geld wechselt nur den Platz
    v = R.verlauf(db, "2026-01-01", "2026-01-06")
    assert v["gesamt"][0] == 800000 and v["gesamt"][-1] == 1000000 and (v["kursgewinn"], v["geld"]) == (200000, 0)
    assert R.nachkauf(db, w, 11, 0, True) is None and R.bestand(db, db.one("SELECT * FROM werte")) == (44, 536000)
    assert R.nachkauf(db, w, 45, 0, True)
    db.buchung_loeschen([i])                                    # Löschen nimmt auch die Stücke zurück
    assert R.bestand(db, db.one("SELECT * FROM werte"))[0] == 39


def test_etf_ohne_kurs_bleibt_faellig(db):
    w = db.save("werte", dict(name="ETF", art="etf", menge=0))
    fix(db, name="Rate", art="sparen", naechste="2026-01-05", tag=5, wert_id=w, auto=1)
    assert R.automatisch_buchen(db, "2026-02-10") == [] and len(R.faellige(db, "2026-02-10")) == 2
    assert R.wert_von(db, db.one("SELECT * FROM werte")) == 0


def test_vermoegen(db):
    db.save("konten", dict(name="Giro", start=100000))
    db.save("werte", dict(name="Aktie", art="aktie", menge=10, kurs_eur=30.5, einstand=20000))
    db.save("werte", dict(name="Kredit", art="schuld", wert=50000))
    db.save("werte", dict(name="Ohne Kurs", art="etf", menge=1))
    v = R.vermoegen(db)
    assert (v["gesamt"], v["papiere"], v["gewinn"], v["ohne_kurs"]) == (80500, 30500, 10500, 1)


def test_verlauf_neuer_wert_ist_kein_gewinn(db):
    w = db.save("werte", dict(name="A", art="aktie", menge=10, einstand=10000, kurs_eur=20.0, seit="2026-02-01"))
    with db.con:
        R.kurs_merken(db, w, 10.0, "2026-01-01")
        R.kurs_merken(db, w, 20.0, "2026-01-20")
    v = R.verlauf(db, "2026-01-01", "2026-02-10")
    assert (v["gesamt"][0], v["gesamt"][-1], v["kursgewinn"], v["geld"]) == (0, 20000, 0, 20000)


def test_preisverlauf(db):
    i = fix(db)
    with db.con:
        R.preis_merken(db, i, 1000, "2026-01-01")
        R.preis_merken(db, i, 1000, "2026-02-01")
        R.preis_merken(db, i, 1200, "2026-03-01")
    assert R.preisverlauf(db, i) == [("2026-01-01", 1000, None), ("2026-03-01", 1200, 200)]


def test_kontenplan(db):
    k = db.save("konten", dict(name="Giro"))
    fix(db, konto_id=k, betrag=2000, anteil=1000)
    fix(db, konto_id=k, betrag=12000, einheit="jahr", name="Versicherung")
    fix(db, konto_id=k, betrag=5000, art="sparen", name="Rate")
    (konto, summe, posten), = R.kontenplan(db)
    assert konto["name"] == "Giro" and summe == 8000 and posten[0][0] == "Rate"      # volle Beträge, nicht nur mein Anteil


# ---------------------------------------------------------------- Fahrzeuge
def rep(db, fz, name="Service", teile=(), **k):
    i = db.save("reparaturen", dict(dict(fahrzeug_id=fz, name=name, datum="2026-01-01", km=90000), **k))
    for t in teile:
        db.save("teile", dict(reparatur_id=i, **t))
    return i


def test_service_stufen(db, auto, tanke):
    tanke("2026-06-01", 100000, 40)
    rep(db, auto, teile=[dict(name="Öl", intervall_km=9000), dict(name="Pickerl", intervall_monate=12), dict(name="Filter", intervall_km=10500)])
    rep(db, auto, "Geplant", [dict(name="Öl", intervall_km=1)], status="geplant", km=99999)
    r = {x["arbeit"]: x for x in R.service_stand(db, auto, "2026-06-01")}
    assert (r["Öl"]["stufe"], r["Öl"]["noch_km"], r["Pickerl"]["stufe"], r["Filter"]["stufe"]) == ("faellig", -1000, "ok", "bald")
    assert R.noch_text(r["Öl"]) == "1.000 km überfällig" and R.noch_text(r["Pickerl"]) == "noch 7 Monate"
    rep(db, auto, "Neu", [dict(name="öl ", intervall_km=15000)], km=99900, datum="2026-06-01")
    r = R.service_stand(db, auto, "2026-06-01")
    assert [x["stufe"] for x in r if x["arbeit"].strip().lower() == "öl"] == ["", "ok"]


def test_ohne_datum_und_km_geht(db, auto):
    rep(db, auto, teile=[dict(name="Öl", intervall_km=9000, intervall_monate=3)], datum=None, km=None)
    assert R.service_stand(db)[0]["stufe"] == "" and R.hinweise(db) == []


def test_zusammenfassen_laesst_summen_gleich(db, auto):
    a = rep(db, auto, "Querlenker")
    b1 = buch(db, "ausgabe", 14599, fahrzeug_id=auto, reparatur_id=a, km=90000)
    b2 = buch(db, "ausgabe", 7300, datum=None, fahrzeug_id=auto)
    c = rep(db, auto, "Öl", [dict(name="Öl", intervall_km=15000)], km=91000, datum="2026-02-01")
    vor = R.fahrzeug_werte(db, auto)["gesamt"]
    i = R.zusammenfassen(db, "Fahrwerk", [b2], [a, c])
    assert R.fahrzeug_werte(db, auto)["gesamt"] == vor == 21899
    r = db.one("SELECT * FROM reparaturen")
    assert (r["id"], r["km"], r["datum"]) == (i, 91000, "2026-05-10") and db.wert("SELECT COUNT(*) FROM reparaturen") == 1
    assert {x["reparatur_id"] for x in db.all("SELECT reparatur_id FROM buchungen")} == {i} and b1 != b2
    assert sorted(x["name"] for x in db.all("SELECT name FROM teile")) == ["x", "x", "Öl"]
    anderes = db.save("fahrzeuge", dict(name="B"))
    with pytest.raises(ValueError):
        R.zusammenfassen(db, "x", [buch(db, "ausgabe", 1, fahrzeug_id=anderes)], [i])


def test_wechselkennzeichen_nach_km(db, auto, tanke):
    b = db.save("fahrzeuge", dict(name="B"))
    tanke("2026-01-01", 1000, 10)                               # A fährt schon vorher allein 3000 km …
    tanke("2026-05-01", 4000, 10)
    tanke("2026-12-31", 7000, 10)                               # … und 3000 km im gemeinsamen Zeitraum
    for d, km in (("2026-05-01", 500), ("2026-12-31", 1500)):
        db.tankung_speichern(dict(fahrzeug_id=b, datum=d, km=km, ml=1000, preis=1500, betrag=150))
    g = db.save("gruppen", dict(name="W", wechsel=1))
    for f in (auto, b):
        db.run("INSERT INTO gruppe_fahrzeuge(gruppe_id,fahrzeug_id) VALUES(?,?)", (g, f))
    assert R.anteile(db, g, "2026-06-01") == {auto: 0.75, b: 0.25}
    buch(db, "ausgabe", 60000, gruppe_id=g, kategorie_id=db.kategorie("Versicherung"))
    assert R.summen(db, 2026, 5)["ausgaben"] == 60000 + 1500 + 150  # nur einmal in den Ausgaben
    assert [R.fahrzeug_werte(db, f)["gemeinsam"] for f in (auto, b)] == [45000, 15000]
    db.run("UPDATE gruppen SET modus='prozent'")
    db.run("UPDATE gruppe_fahrzeuge SET prozent=60 WHERE fahrzeug_id=?", (auto,))
    assert R.anteile(db, g) == {auto: 0.6, b: 0}                # Rest bleibt beim Kennzeichen
    db.run("UPDATE gruppen SET modus='km'")
    assert R.anteile(db, g, "2025-06-01") == {}                 # keine km in diesem Jahr: nichts erfinden


def test_spritvergleich(db, auto, tanke):
    tanke("2026-05-01", 1000, 50, 1.6)
    db.run("INSERT INTO spritpreise VALUES('2026-05-01','diesel','Oberösterreich',1650,1500,1800)")
    t, = R.getankt_verglichen(db, "Oberösterreich")
    assert (t["unterschied"], t["gespart"]) == (-50, 250)


def test_jahresrueckblick(db, auto, tanke):
    tanke("2026-01-01", 1000, 40)
    tanke("2026-12-31", 9000, 40)
    buch(db, "einnahme", 200000, brutto=290000)
    r = R.jahresrueckblick(db, 2026)
    assert (r["brutto"], r["netto"], r["fahrzeuge"][0]["km"]) == (290000, 200000, 8000)
