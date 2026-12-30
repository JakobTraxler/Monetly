"""Import, Sicherung, Dateien, Updates, Kurse. Alle Beispieldaten sind erfunden."""
import hashlib
import zipfile
from datetime import datetime

import pytest

from app import excelimport, kurse, updater
from app.backup import BackupManager


@pytest.fixture
def excel(tmp_path):
    from openpyxl import Workbook
    wb = Workbook()
    e = wb.active
    e.title = "Einstellungen"
    e.append(["Einstellungen"])
    e.append(["Fahrzeug", "Rot", "Blau", None, "Kategorien"])
    e.append(["Tankvolumen [l]", 60, 45, None, "Kauf"])
    for n, km in (("Rot", 1000), ("Blau", 5000)):
        w = wb.create_sheet(f"Tanken {n}")
        w.append([f"Tankbuch {n}"])
        w.append(["Datum", "km-Stand", "km gefahren", "Liter", "Preis/l", "Betrag", "l/100km", "€/100km", "Ort", "Land", "Betreiber", "Notiz"])
        w.append([datetime(2026, 1, 1), km, None, 30.5, 1.599, None, None, None, "Musterstadt", "AT", "Tanke", None])
        w.append([datetime(2026, 1, 15), km + 600, None, 33.25, 1.7, None, None, None, None, "CZ", None, None])
        w.append([datetime(2026, 2, 1), km + 900, None, None, 1.7])
    k = wb.create_sheet("Kosten")
    k.append(["Datum", "Fahrzeug", "Kategorie", "Bezeichnung", "Betrag", "km-Stand", "Anmerkung"])
    for z in ([None, "Rot", "Kauf", "Auto Rot", 1000], [None, "Rot", "Verkauf / Erlös", "Felgen", -50], [None, "Allgemein", "Vignette & Fixkosten", "Vignette", 100],
              [None, "Allgemein", "Vignette & Fixkosten", "Vignette", 100], [datetime(2026, 2, 2), "Blau", "Reparatur", "Bremse", 80.5, 5700]):
        k.append(z)
    s = wb.create_sheet("Service")
    s.append(["Fahrzeug", "Datum", "km-Stand", "Arbeit", "Intervall km", "Nächste fällig bei", "Noch km", "Notiz"])
    s.append(["Blau", None, 5700, "Bremse", 40000])
    wb.save(tmp_path / "auto.xlsx")
    return tmp_path / "auto.xlsx"


def test_excel_import(db, excel):
    d = excelimport.lesen(excel)
    assert d["fahrzeuge"] == {"Rot": 60, "Blau": 45} and len(d["fehler"]) == 2
    assert excelimport.uebernehmen(db, d) == dict(vorhanden=0, tanken=4, kosten=5, service=1)
    assert db.wert("SELECT betrag FROM buchungen WHERE km=1000") == round(30.5 * 159.9)
    assert db.wert("SELECT art FROM buchungen WHERE text='Felgen'") == "einnahme"
    assert db.wert("SELECT einmalig FROM buchungen WHERE text='Auto Rot'") == 1
    n = excelimport.uebernehmen(db, excelimport.lesen(excel))              # zweiter Import ändert nichts
    assert n == dict(vorhanden=10, tanken=0, kosten=0, service=0)


def test_import_ganz_oder_gar_nicht(db, excel):
    d = excelimport.lesen(excel)
    d["service"][0]["fahrzeug"] = "gibt es nicht"
    with pytest.raises(KeyError):
        excelimport.uebernehmen(db, d)
    assert db.wert("SELECT COUNT(*) FROM buchungen") == 0


def test_leer_wird_nie_gesichert(db, tmp_path):
    assert not BackupManager(db, tmp_path / "sich").run()[0]


def test_sicherung_und_wiederherstellen(db, tmp_path, tanke):
    b = BackupManager(db, tmp_path / "sich")
    tanke("2026-01-01", 1000, 40)
    q = tmp_path / "beleg.txt"
    q.write_text("Beleg")
    db.datei_hinzufuegen(q, buchung_id=1)
    assert b.run()[0] and not b.run()[0]
    zip_ = b.list_backups()[0][1]
    pfad = db.datei_pfad(db.one("SELECT * FROM dateien"))
    db.buchung_loeschen([1])
    assert not pfad.exists() and db.wert("SELECT COUNT(*) FROM tankungen") == 0
    assert b.restore(zip_) == 1
    assert pfad.read_text() == "Beleg" and db.wert("SELECT COUNT(*) FROM tankungen") == 1


def test_kaputte_sicherung_aendert_nichts(db, tmp_path, tanke):
    tanke("2026-01-01", 1000, 40)
    z = tmp_path / "x.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("daten.db", b"kaputt")
    with pytest.raises(ValueError):
        BackupManager(db, tmp_path / "sich").restore(z)
    assert db.wert("SELECT COUNT(*) FROM tankungen") == 1


def test_neuere_daten_werden_nicht_geoeffnet(tmp_path):
    from app.core import Database
    d = Database(tmp_path / "d")
    d.con.execute("PRAGMA user_version=999")
    d.close()
    with pytest.raises(RuntimeError):
        Database(tmp_path / "d")


def test_update(tmp_path, monkeypatch):
    assert updater.is_newer("0.10.0", "0.9.9") and not updater.is_newer("1.0", "1.0.0")
    inhalt = b"x" * 1000
    d = dict(tag_name="v9.0.0", assets=[dict(name=updater.SETUP, size=1000, digest="sha256:" + hashlib.sha256(inhalt).hexdigest(),
                                             browser_download_url=f"https://github.com/{updater.REPO}/releases/download/v9.0.0/{updater.SETUP}")])
    info = updater.auswerten(d, updater.SETUP)
    assert updater.auswerten(d, updater.DMG[True])["setup"] is None          # nie die Datei für ein anderes System
    p = tmp_path / "s.exe"
    p.write_bytes(inhalt)
    assert updater.geprueft(p, info["setup"])
    p.write_bytes(b"y" * 1000)
    assert not updater.geprueft(p, info["setup"])
    monkeypatch.setattr(updater, "ziel", lambda _i: tmp_path / "fehlt.exe")
    info["setup"]["url"] = "https://example.com/boese.exe"
    with pytest.raises(ValueError):
        updater.laden(info)


def test_kurse(monkeypatch):
    k = kurse.auswerten({"chart": {"result": [{"meta": {"regularMarketPrice": 250.0, "currency": "GBp", "regularMarketTime": 1767000000}}]}})
    assert k["kurs"] == 2.5 and k["waehrung"] == "GBP"
    with pytest.raises(ValueError):
        kurse.auswerten({"chart": {"result": None}})
    assert kurse.treffer({"quotes": [{"symbol": "X.VI", "shortname": "X AG", "exchDisp": "Vienna", "quoteType": "EQUITY"}, {"name": "ohne"}]}) == [
        dict(kuerzel="X.VI", name="X AG", boerse="Vienna", typ="Aktie")]
    monkeypatch.setattr(kurse, "kurs", lambda s: 1 / 0 if s == "B" else dict(kurs_eur=1.0))
    monkeypatch.setattr(kurse, "historie", lambda s, ab: [(ab, 1.0)])
    assert kurse.alle_laden([(1, "A", None), (2, "B", None), (3, "C", "2026-01-01")]) == (
        {1: (dict(kurs_eur=1.0), []), 3: (dict(kurs_eur=1.0), [("2026-01-01", 1.0)])}, ["B"])
    w, h = kurse.historie_auswerten({"chart": {"result": [{"meta": {"currency": "GBp"}, "timestamp": [1767052800, 1767139200],
                                                          "indicators": {"quote": [{"close": [200.0, None]}]}}]}})
    assert w == "GBP" and [x for _d, x in h] == [2.0]
    assert kurse.umrechnen([("2026-01-03", 10), ("2026-01-05", 10)], [("2026-01-02", 0.9), ("2026-01-05", 0.8)]) == [("2026-01-03", 9.0), ("2026-01-05", 8.0)]
    assert kurse.ist_isin("IE00B4L5Y983") and kurse.ist_isin("at0000937503") and not kurse.ist_isin("IE00B4L5Y984")


def test_spritpreise(db):
    from app import sprit
    kopf = "datum,kraftstoff,gebiet,median_eur,min_eur,max_eur,tankstellen\n"
    z = sprit.lesen(kopf + "2026-03-09,diesel,Oberösterreich,1.858,1.736,1.883,28\nkaputt,diesel,Wien,1,1,1,1\n2026-03-09,gas,Wien,1.1,1.0,1.2,3\n")
    assert z == [("2026-03-09", "diesel", "Oberösterreich", 1858, 1736, 1883)]
    sprit.speichern(db, z)
    sprit.speichern(db, z)
    assert db.wert("SELECT COUNT(*) FROM spritpreise") == 1
    with pytest.raises(ValueError):
        sprit.lesen("<html>Fehler</html>")


def test_finanz_excel(db, tmp_path):
    """Aufbau wie eine typische private Finanz-Excel, alle Werte erfunden."""
    from datetime import date
    from openpyxl import Workbook
    from app import finanzimport as F
    from app import rechnen as R
    wb = Workbook()
    g = wb.active
    g.append([])
    g.append(["Datum", "Brutto", "Netto", "Abgaben", "Prozent", "Notiz"])
    g.append([date(2026, 1, 31), 1000, 800, 200, 20, None])
    g.append([date(2026, 6, 30), 1000, 900, 100, 10, "Urlaubsgeld"])
    f = wb.create_sheet("Fix")
    for z, (a, b) in {5: ("Fix Kosten Monat", None), 6: ("Jährliche Kosten", 10), 7: ("Wohnung Musterhaus", 100), 8: ("Musikabo", 10), 9: ("Essen", 50)}.items():
        f.cell(z, 1, a), f.cell(z, 2, b)
    for z, (a, b) in {5: ("Fix Kosten Jahr", None), 7: ("Verein (April)", 60), 8: ("Reifen", 120)}.items():
        f.cell(z, 5, a), f.cell(z, 6, b)
    for z, (a, b) in {5: ("Einnahmen", None), 7: ("Gehalt", 800), 8: ("Miete", 40), 9: ("Musikabo", 3)}.items():
        f.cell(z, 9, a), f.cell(z, 10, b)
    for z, (a, b) in {5: ("Bleibt Über", None), 7: ("Fixkosten", 1), 8: ("Urlaub", 30)}.items():
        f.cell(z, 12, a), f.cell(z, 13, b)
    for z, (a, b) in {15: ("Test Konto", None), 17: ("Name", "Wert"), 18: ("Musikabo", 10), 19: ("Reserve", 5)}.items():
        f.cell(z, 9, a), f.cell(z, 10, b)
    wb.save(tmp_path / "g.xlsx")
    d = F.lesen(tmp_path / "g.xlsx")
    p = {(x["art"], x["name"]): x for x in d["posten"]}
    assert ("fix", "Jährliche Kosten") not in p and p["fix", "Verein"]["monat"] == 4 and p["budget", "Essen"]["ziel"] == "Lebensmittel"
    assert p["mitzahler", "Miete"]["ziel"] == "Wohnung Musterhaus" and p["fix", "Musikabo"]["konto"] == "Test Konto"
    assert not p["sparen", "Reserve"]["an"] and p["sparen", "Urlaub"]["an"]
    F.uebernehmen(db, d, date(2026, 12, 30))
    assert [r["sonder"] for r in db.all("SELECT sonder FROM buchungen ORDER BY datum")] == [0, 1] and R.summen(db, 2026)["einnahmen"] == 170000
    fx = {r["name"]: r for r in db.all("SELECT * FROM fixkosten")}
    assert fx["Wohnung Musterhaus"]["anteil"] == 6000 and fx["Verein"]["naechste"] == "2027-04-01" and fx["Verein"]["einheit"] == "jahr"
    n = db.wert("SELECT COUNT(*) FROM fixkosten") + db.wert("SELECT COUNT(*) FROM buchungen")
    F.uebernehmen(db, F.lesen(tmp_path / "g.xlsx"), date(2026, 12, 30))
    assert n == db.wert("SELECT COUNT(*) FROM fixkosten") + db.wert("SELECT COUNT(*) FROM buchungen")


def test_uebernahme_aus_0_1(tmp_path):
    """Datenbank aus Version 0.1: nichts geht verloren, Service wird zu Reparaturen, vorher gibt es eine Kopie."""
    import sqlite3
    from app import rechnen as R
    from app.core import MIGRATIONEN, START_KATEGORIEN, Database
    (tmp_path / "d").mkdir()
    c = sqlite3.connect(tmp_path / "d" / "daten.db")
    c.executescript(MIGRATIONEN[0] + ";PRAGMA user_version=1;")
    c.executemany("INSERT INTO kategorien(name,art,symbol,farbe) VALUES(?,?,?,?)", START_KATEGORIEN + [("Fahrzeug: Fixkosten", "ausgabe", "schild", "#1d4ed8")])
    c.executescript("""
        INSERT INTO fahrzeuge(id,name) VALUES(1,'A');
        INSERT INTO konten(id,name,start) VALUES(1,'Giro',1000);
        INSERT INTO buchungen(id,art,datum,betrag,text,fahrzeug_id,km,kategorie_id) VALUES
          (1,'ausgabe','2026-05-01',5000,'Bremsen',1,900,(SELECT id FROM kategorien WHERE name='Fahrzeug: Reparatur')),
          (2,'ausgabe',NULL,3000,'Ölservice',1,NULL,(SELECT id FROM kategorien WHERE name='Fahrzeug: Wartung')),
          (3,'ausgabe',NULL,700,'Matte',1,NULL,(SELECT id FROM kategorien WHERE name='Fahrzeug: Zubehör')),
          (4,'ausgabe','2026-06-01',6000,'Tanken A',1,1000,(SELECT id FROM kategorien WHERE name='Sprit'));
        INSERT INTO tankungen(buchung_id,fahrzeug_id,km,ml,preis) VALUES(4,1,1000,40000,1500);
        INSERT INTO service(id,fahrzeug_id,buchung_id,arbeit,km,intervall_km) VALUES(1,1,2,'Ölservice',800,15000);
        INSERT INTO service(id,fahrzeug_id,arbeit,datum) VALUES(2,1,'Zahnriemen','2026-04-01');
        INSERT INTO dateien(name,pfad,service_id) VALUES('a','a',2);
        INSERT INTO dateien(name,pfad,buchung_id) VALUES('b','b',1);
        INSERT INTO fixkosten(name,betrag,rhythmus,naechste,tag) VALUES('Abo',999,12,'2027-01-05',5);
        INSERT INTO werte(name,art,menge,kurs_eur) VALUES('ETF','etf',2,50);""")
    c.close()
    d = Database(tmp_path / "d")
    assert (tmp_path / "d" / "daten.db.vor-schritt-2").exists()
    assert d.wert("SELECT SUM(betrag) FROM buchungen") == 14700 and R.fahrzeug_werte(d, 1)["gesamt"] == 14700
    r = {x["name"]: x for x in d.all("SELECT * FROM reparaturen")}
    assert set(r) == {"Bremsen", "Ölservice", "Zahnriemen"} and r["Ölservice"]["art"] == "service"
    t = {x["name"]: x for x in d.all("SELECT * FROM teile")}
    assert t["Ölservice"]["intervall_km"] == 15000 and t["Ölservice"]["reparatur_id"] == r["Ölservice"]["id"]
    assert d.wert("SELECT reparatur_id FROM dateien WHERE name='a'") == r["Zahnriemen"]["id"]
    assert R.rhythmus_text(*d.one("SELECT rhythmus, einheit FROM fixkosten")) == "jährlich"
    assert R.vermoegen(d)["gesamt"] == 11000 and d.wert("SELECT COUNT(*) FROM kurse") == 1
    assert d.con.execute("PRAGMA foreign_keys").fetchone()[0] == 1 and d.con.execute("PRAGMA foreign_key_check").fetchall() == []
    d.reparatur_loeschen([r["Bremsen"]["id"]])
    assert d.wert("SELECT COUNT(*) FROM buchungen") == 3 and d.wert("SELECT COUNT(*) FROM dateien") == 1
    d.close()
