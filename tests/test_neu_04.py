"""Version 0.4: Tankkarten, Rabatte, Tanken ohne km-Stand. Alle Zahlen sind erfunden."""
import sqlite3

import pytest

from app import dialoge as D
from app import rechnen as R


def tank(db, fz, datum, km, liter, voll=True, preis=1.5, **x):
    w = dict(fahrzeug_id=fz, datum=datum, km=km, ml=round(liter * 1000), preis=round(preis * 1000), betrag=round(liter * preis * 100), voll=voll, **x)
    return db.one("SELECT id FROM tankungen WHERE buchung_id=?", (db.tankung_speichern(w),))["id"]


def werte(db, fz):
    return [(r["km"], r["verbrauch"] and round(r["verbrauch"], 2)) for r in R.tankliste(db, fz)]


# ---------------------------------------------------------------- Datenbank
def test_datenbank_von_0_3_bleibt_vollstaendig(tmp_path):
    from app.core import MIGRATIONEN, Database
    (tmp_path / "x").mkdir()
    con = sqlite3.connect(tmp_path / "x" / "daten.db")
    con.executescript(MIGRATIONEN[0])
    con.isolation_level = None
    MIGRATIONEN[1](con)
    con.executescript(MIGRATIONEN[2] + MIGRATIONEN[3] + """
        INSERT INTO konten(id,name) VALUES(1,'Giro');
        INSERT INTO fahrzeuge(id,name) VALUES(1,'Auto');
        INSERT INTO buchungen(id,art,datum,betrag,fahrzeug_id,km,konto_id,text) VALUES(7,'ausgabe','2026-01-01',6000,1,1000,1,'Tanken Auto'),(9,'ausgabe','2026-02-01',7500,1,1500,NULL,'Tanken Auto');
        INSERT INTO tankungen(id,buchung_id,fahrzeug_id,km,ml,preis,voll,ort,land,betreiber) VALUES(3,7,1,1000,40000,1500,1,'Musterstadt','AT','OMV'),(5,9,1,1500,50000,1500,0,NULL,'CZ',NULL);
        INSERT INTO dateien(buchung_id,name,pfad) VALUES(7,'beleg.jpg','dateien/x.jpg');
        PRAGMA user_version=4;""")
    alt = [tuple(r) for r in con.execute("SELECT * FROM tankungen ORDER BY id")]
    con.close()
    d = Database(tmp_path / "x")
    assert [tuple(r)[:10] for r in d.all("SELECT * FROM tankungen ORDER BY id")] == alt and len(alt) == 2
    assert d.wert("SELECT COUNT(*) FROM buchungen") == 2 and d.wert("SELECT COUNT(*) FROM dateien") == 1
    assert d.wert("PRAGMA user_version") == len(MIGRATIONEN) and (tmp_path / "x" / "daten.db.vor-schritt-5").exists()
    assert d.all("PRAGMA foreign_key_check") == [] and d.wert("PRAGMA integrity_check") == "ok"
    d.buchung_loeschen([7])                                   # Verknüpfung zur Buchung gilt weiter
    assert d.wert("SELECT COUNT(*) FROM tankungen") == 1
    tank(d, 1, "2026-03-01", None, 10)
    d.close()


# ---------------------------------------------------------------- Ohne km-Stand
def test_liter_ohne_km_zaehlen_beim_verbrauch(db, auto):
    tank(db, auto, "2026-01-01", 1000, 40)
    tank(db, auto, "2026-01-10", None, 20)
    tank(db, auto, "2026-01-20", 2000, 40)
    assert werte(db, auto) == [(1000, None), (None, None), (2000, 6.0)]        # (20 + 40) l auf 1000 km, nicht 4,0
    w = R.fahrzeug_werte(db, auto)
    assert w["verbrauch"] == 6.0 and w["gefahren"] == 1000 and w["ohne_km"] == 1 and w["tankungen"] == 3
    assert ("tanken", auto) in [z for _f, _t, z in R.hinweise(db)]
    tank(db, auto, "2026-02-01", None, 30)                    # nach der letzten Volltankung: ändert nichts an früheren Werten
    assert R.fahrzeug_werte(db, auto)["verbrauch"] == 6.0


def test_unklare_reihenfolge_wird_nicht_falsch_aufgeteilt(db, auto):
    for d, km, li in (("2026-01-01", 1000, 40), ("2026-01-10", 2000, 50), ("2026-01-20", 3000, 50), ("2026-01-30", 4000, 70)):
        tank(db, auto, d, km, li)
    tank(db, auto, "2026-01-10", None, 20)                    # am selben Tag wie eine Volltankung: davor oder danach?
    assert werte(db, auto) == [(1000, None), (None, None), (2000, None), (3000, 6.0), (4000, 7.0)]
    assert round(R.fahrzeug_werte(db, auto)["verbrauch"], 4) == round(190 / 3000 * 100, 4)
    i = tank(db, auto, "2026-01-15", None, 5)
    db.run("UPDATE buchungen SET datum=NULL WHERE id=(SELECT buchung_id FROM tankungen WHERE id=?)", (i,))
    assert all(v is None for _k, v in werte(db, auto)) and R.fahrzeug_werte(db, auto)["verbrauch"] is None


def test_nur_tankungen_ohne_km(db, auto):
    tank(db, auto, "2026-01-10", None, 20)
    w = R.fahrzeug_werte(db, auto)
    assert w["gefahren"] is None and w["verbrauch"] is None and w["liter"] == 20 and w["sprit"] == 3000
    assert R.km_problem(db, auto, "2026-01-11", 500) is None and R.jahresrueckblick(db, 2026)["fahrzeuge"][0]["km"] == 0


def test_verbrauch_bis(db, auto):
    tank(db, auto, "2026-01-01", 1000, 40)
    tank(db, auto, "2026-01-10", None, 20)
    assert R.verbrauch_bis(db, auto, "2026-01-20", 2000, 40) == 6.0
    assert R.verbrauch_bis(db, auto, "2026-01-10", 2000, 40) is None           # selber Tag: nicht sicher
    assert R.verbrauch_bis(db, auto, "2026-01-05", 2000, 40) == 4.0


# ---------------------------------------------------------------- Firma zahlt
def test_firma_zahlt(db, auto):
    giro = db.save("konten", dict(name="Giro", start=100000))
    firma = db.save("tankkarten", dict(name="Firmenkarte", firma=1))
    tank(db, auto, "2026-01-01", 1000, 40, konto_id=giro)
    i = tank(db, auto, "2026-01-10", 1500, 30, karte_id=firma, konto_id=giro)
    assert R.summen(db, 2026)["ausgaben"] == 6000 and R.kontostand(db, giro) == 94000
    w = R.fahrzeug_werte(db, auto)
    assert (w["sprit"], w["sprit_firma"], w["verbrauch"], w["gesamt"]) == (6000, 4500, 6.0, 6000)
    assert sum(k["summe"] for k in w["kategorien"]) == w["sprit"]              # Kacheln und Kategorien passen zusammen
    basis = dict(fahrzeug_id=auto, datum="2026-01-10", km=1500, ml=30000, preis=1500, betrag=4500)
    db.tankung_speichern(dict(basis, konto_id=giro), i)       # doch selbst bezahlt
    assert R.summen(db, 2026)["ausgaben"] == 10500 and R.kontostand(db, giro) == 89500
    db.tankung_speichern(dict(basis, karte_id=firma), i)
    db.save("tankkarten", dict(firma=0), firma)               # Karte später geändert: alte Tankungen bleiben, wie sie waren
    db.tankung_speichern(dict(basis, karte_id=firma, notiz="x"), i)
    assert R.summen(db, 2026)["ausgaben"] == 6000


def test_kontoauszug_verknuepft_keine_kartentankung(db, auto):
    from app import bankimport as B
    giro = db.save("konten", dict(name="Giro"))
    for firma in (0, 1):
        k = db.save("tankkarten", dict(name=f"Karte {firma}", firma=firma))
        tank(db, auto, "2026-01-10", 1000 + firma, 40, karte_id=k)
    u = dict(datum="2026-01-10", betrag=-6000, text="Tanken Auto", zweck="", id="a")
    assert B.vorschlagen(db, giro, [dict(u)])[0]["was"] != "verbinden"
    tank(db, auto, "2026-01-10", 1100, 40)
    assert B.vorschlagen(db, giro, [dict(u)])[0]["was"] == "verbinden"


# ---------------------------------------------------------------- Rabatte
def test_rabatt_der_karte(db):
    k = db.save("tankkarten", dict(name="Karte"))
    assert R.karten_rabatt(db, k) == 0
    for j, m, ab in ((20, None, None), (25, None, "2026-06-01"), (35, "Turmöl", None)):
        db.save("karten_rabatte", dict(karte_id=k, je_liter=j, marke=m, ab=ab))
    assert [R.karten_rabatt(db, k, m, d) for m, d in (("OMV", "2026-01-01"), ("OMV", "2026-07-01"), ("turmöl Linz", "2026-07-01"), (None, None))] == [20, 25, 35, 25]


def test_tankfenster_mit_rabatt_und_firma(fenster, auto_id):
    db = fenster.db
    karte, firma = db.save("tankkarten", dict(name="Karte")), db.save("tankkarten", dict(name="Firmenkarte", firma=1))
    db.save("karten_rabatte", dict(karte_id=karte, je_liter=30, marke="Turmöl"))

    def waehlen(d, w):
        d.zahlt.setCurrentIndex(d.zahlt.findData(w))
        d.zahlt.activated.emit(d.zahlt.currentIndex())

    def tippen(feld, t):
        feld.setText(t)
        feld.textEdited.emit(t)
    d = D.TankDialog(fenster, db, auto_id)
    tippen(d.liter, "45,20")
    tippen(d.preis, "1,639")
    assert d.betrag.cent() == 7408 and not d.form.isRowVisible(d.rabatt)
    waehlen(d, f"t{karte}")
    assert d.rabatt.cent() is None and d.betrag.cent() == 7408                 # Rabatt nur bei Turmöl
    d.betreiber.setText("Turmöl")
    assert d.rabatt.cent() == 136 and d.betrag.cent() == 7272 and "An der Säule 74,08 €" in d.info.text()
    tippen(d.liter, "50")
    assert d.rabatt.cent() == 150 and d.betrag.cent() == 8045
    tippen(d.rabatt, "2,00")                                  # selbst eingetragen bleibt
    d.betreiber.setText("Turmöl Linz")
    assert d.rabatt.cent() == 200 and d.betrag.cent() == 7995
    assert "km fehlt" in d.info.text() and d.speichern() is None               # km-Stand ist freiwillig
    t = db.one("SELECT t.*, b.betrag FROM tankungen t JOIN buchungen b ON b.id=t.buchung_id")
    assert (t["km"], t["preis"], t["rabatt"], t["betrag"], t["karte_id"]) == (None, 1639, 200, 7995, karte)
    e = D.TankDialog(fenster, db, id_=t["id"])
    assert e.rabatt.cent() == 200 and e.betrag.cent() == 7995 and e.zahlt.currentData() == f"t{karte}"
    waehlen(e, f"t{firma}")
    assert "Die Firma zahlt" in e.info.text() and e.speichern() is None
    assert R.summen(db)["ausgaben"] == 0
    f = D.TankDialog(fenster, db, auto_id)
    assert f.zahlt.currentData() == f"t{firma}"               # zuletzt benutzte ist vorgeschlagen


def test_beleg_mit_rabatt(fenster, auto_id):
    """Am Beleg steht der volle Preis, der Rabatt kommt erst mit der Abrechnung."""
    db = fenster.db
    karte = db.save("tankkarten", dict(name="Karte"))
    db.save("karten_rabatte", dict(karte_id=karte, je_liter=30))
    d = D.TankDialog(fenster, db, auto_id)
    d.zahlt.setCurrentIndex(d.zahlt.findData(f"t{karte}"))
    d._uebernehmen(dict(art="beleg", datum="2026-11-03", liter=45.2, preis=1.639, betrag=74.08, waehrung="EUR", betreiber="OMV", ort="Linz", land="AT", sicher=True))
    assert d.rabatt.cent() == 136 and d.betrag.cent() == 7272 and d.speichern() is None


def test_ohne_km_braucht_ein_datum(fenster, auto_id):
    d = D.TankDialog(fenster, fenster.db, auto_id)
    d.liter.setText("10")
    d.preis.setText("1,5")
    d.betrag.setText("15")
    d.km.setText("0")
    assert d.speichern() == "Bitte den km-Stand prüfen."


def test_karte_anlegen(fenster):
    from app.dialoge_fahrzeug import KarteDialog, KartenDialog
    db = fenster.db
    d = KarteDialog(fenster, db)
    assert d.speichern() == "Bitte einen Namen eingeben."
    d.name.setText("Karte & Co")
    d.t.setzen([["3,5", "Turmöl", "01.02.2026"], ["2", "", ""]])
    assert d.speichern() is None
    assert [tuple(r)[2:] for r in db.all("SELECT * FROM karten_rabatte ORDER BY id")] == [(35, "Turmöl", "2026-02-01"), (20, None, None)]
    e = KarteDialog(fenster, db, d.id_)
    assert sorted(z[0] for z in e.t.werte()) == ["2,0", "3,5"] and e.speichern() is None
    assert db.wert("SELECT COUNT(*) FROM karten_rabatte") == 2
    e.t.setzen([["viel", "", ""]])
    assert "Cent pro Liter" in e.speichern()
    assert KartenDialog(fenster, db).l.count() == 1


def test_liste_filter_und_hinweis(fenster, auto_id, tmp_path):
    from openpyxl import load_workbook

    from app.export import excel
    db = fenster.db
    firma = db.save("tankkarten", dict(name="Firmenkarte", firma=1))
    tank(db, auto_id, "2026-01-01", 1000, 40)
    s = fenster.seiten["fahrzeuge"]
    fenster.go(("fahrzeuge", auto_id))
    assert s.f_tchips.isHidden()
    tank(db, auto_id, "2026-01-10", None, 20, karte_id=firma)
    fenster.go(("tanken", auto_id))                           # der Hinweis in der Übersicht führt hierher
    assert s.reiter.currentIndex() == 1 and s.l_tank.rowCount() == 1 and s.tfilter == "ohne_km"
    texte = [s.l_tank.item(0, i).text() for i in range(s.l_tank.columnCount())]
    assert "km fehlt" in texte and "Firmenkarte (Firma)" in texte
    s.tanken_filtern("alle")
    assert s.l_tank.rowCount() == 2 and "von der Firma bezahlt 30,00 €" in s.s_tank.text()
    excel(db, tmp_path / "x.xlsx")
    z = [r for r in load_workbook(tmp_path / "x.xlsx")["Tanken"].iter_rows(values_only=True)]
    assert z[0][-3:] == ("Bezahlt mit", "Rabatt", "Mein Anteil") and z[2][2] is None and z[2][-3:] == ("Firmenkarte", None, 0)


@pytest.mark.parametrize("n", range(6))
def test_liter_gehen_nie_verloren(db, auto, n):
    """Egal, welche km-Stände fehlen: über die ganze Strecke kommt derselbe Verbrauch heraus."""
    import random
    z = random.Random(n)
    km, tage = 1000, sorted(z.sample(range(1, 28), 9))
    for i, t in enumerate(tage):
        km += z.randint(200, 900)
        fehlt = 0 < i < 8 and z.random() < 0.4
        tank(db, auto, f"2026-01-{t:02d}", None if fehlt else km, 30 + i, voll=i in (0, 8) or z.random() < 0.6)
    w = R.fahrzeug_werte(db, auto)
    assert round(w["verbrauch"], 6) == round(sum(30 + i for i in range(1, 9)) / w["gefahren"] * 100, 6)
