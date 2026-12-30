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
    return db.save("fixkosten", dict(dict(name="Miete", betrag=80000, rhythmus=1, naechste="2026-01-31", tag=31), **k))


def test_fixkosten_faellig_und_monatsende(db):
    i = fix(db, anteil=40000)
    f = R.faellige(db, "2026-03-31")
    assert [d for _f, d in f] == ["2026-01-31", "2026-02-28", "2026-03-31"]
    for z, d in f:
        R.fix_buchen(db, z, d, 90000)
    assert db.wert("SELECT naechste FROM fixkosten WHERE id=?", (i,)) == "2026-04-30"
    assert db.wert("SELECT SUM(betrag) FROM buchungen") == 270000 and db.wert("SELECT SUM(anteil) FROM buchungen") == 135000


def test_fixkosten_ende_und_monatlich_umgerechnet(db):
    fix(db, rhythmus=12, betrag=12000, ende="2026-06-30", naechste="2026-01-15", tag=15)
    assert len(R.faellige(db, "2028-01-01")) == 1
    assert R.pro_monat(db.one("SELECT * FROM fixkosten")) == 1000


def test_service_stufen(db, auto, tanke):
    tanke("2026-06-01", 100000, 40)

    def s(**k):
        return db.save("service", dict(dict(fahrzeug_id=auto, arbeit="Öl", km=90000, datum="2026-01-01"), **k))
    a = s(intervall_km=9000)
    b = s(arbeit="Pickerl", intervall_monate=12)
    c = s(arbeit="Filter", intervall_km=10500)
    r = {x["id"]: x for x in R.service_stand(db, auto, "2026-06-01")}
    assert (r[a]["stufe"], r[a]["noch_km"], r[b]["stufe"], r[c]["stufe"]) == ("faellig", -1000, "ok", "bald")
    d = s(arbeit="öl ", km=99900, datum="2026-06-01", intervall_km=15000)
    r = {x["id"]: x for x in R.service_stand(db, auto, "2026-06-01")}
    assert r[a]["ueberholt"] and r[a]["stufe"] == "" and r[d]["stufe"] == "ok"


def test_vermoegen(db):
    db.save("konten", dict(name="Giro", start=100000))
    a = db.save("werte", dict(name="Aktie", art="aktie", menge=10, kurs_eur=30.5, einstand=20000))
    db.save("werte", dict(name="Kredit", art="schuld", wert=50000))
    db.save("werte", dict(name="Ohne Kurs", art="etf", menge=1))
    v = R.vermoegen(db)
    assert (v["gesamt"], v["papiere"], v["gewinn"], v["ohne_kurs"]) == (80500, 30500, 10500, 1)
    R.verlauf_merken(db)
    assert db.wert("SELECT COUNT(*) FROM verlauf") == 0          # unvollständig → kein Punkt
    assert R.nachkauf(db, a, 10, 40000) is None
    assert R.nachkauf(db, a, 5, 0, True) is None
    z = db.one("SELECT * FROM werte WHERE id=?", (a,))
    assert z["menge"] == 15 and z["einstand"] == 45000
    assert R.nachkauf(db, a, 99, 0, True)
