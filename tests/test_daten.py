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


# ---------------------------------------------------------------- Kontoauszug (alle Daten erfunden)
def bank(tmp_path, text, name="k.csv", enc="utf-8"):
    from app import bankimport as B
    (tmp_path / name).write_bytes(text.encode(enc))
    return B.lesen(tmp_path / name)


def test_kontoauszug_formate(tmp_path):
    from app import bankimport as B
    d = bank(tmp_path, "Buchungsdatum;Partnername;Buchungs-Details;Betrag;Währung;Saldo\n12.05.2026;Beispielmarkt;Einkauf;-1.012,50;EUR;500,00\n13.05.2026;;POS 12,00 AT K1 12.05. 10:11 MUSTERLADEN;-12,00;EUR;488,00\n",
             enc="cp1252")
    u = d["umsaetze"]
    assert [x["betrag"] for x in u] == [-101250, -1200] and d["saldo"] == ("2026-05-13", 48800) and "MUSTERLADEN" in u[1]["text"]
    assert [x["betrag"] for x in bank(tmp_path, '12.05.2026;"Einkauf Laden";12.05.2026;-3,20;EUR;x\n13.05.2026;"Lohn Firma";13.05.2026;1.000,00;EUR;x\n')["umsaetze"]] == [-320, 100000]
    camt = ('<?xml version="1.0"?><Document xmlns="x"><Stmt><Ntry><Amt Ccy="EUR">5.50</Amt><CdtDbtInd>DBIT</CdtDbtInd><BookgDt><Dt>2026-05-02</Dt></BookgDt><NtryDtls><TxDtls><RltdPties><Cdtr>'
            '<Nm>Laden</Nm></Cdtr></RltdPties></TxDtls></NtryDtls></Ntry></Stmt></Document>')
    assert bank(tmp_path, camt, "k.xml")["umsaetze"][0]["text"] == "Laden"
    assert bank(tmp_path, "<OFX><BANKTRANLIST><STMTTRN><DTPOSTED>20260502<TRNAMT>-7.25<FITID>9<NAME>Laden</STMTTRN></BANKTRANLIST></OFX>", "k.ofx")["umsaetze"][0]["betrag"] == -725
    (tmp_path / "a.pdf").write_bytes(b"%PDF")
    for f in ("a.pdf",):
        with pytest.raises(B.BankFehler):
            B.lesen(tmp_path / f)
    with pytest.raises(B.BankFehler):
        bank(tmp_path, "hallo\nwelt\n")


def test_kontoauszug_abgleich(db, tmp_path):
    from app import bankimport as B
    from app import rechnen as R
    g, s = db.save("konten", dict(name="Giro", start=10000, seit="2026-05-01")), db.save("konten", dict(name="Spar"))
    f = db.save("fahrzeuge", dict(name="A"))
    db.save("buchungen", dict(art="ausgabe", datum="2026-05-10", betrag=2000, text="Einkauf"))
    db.tankung_speichern(dict(fahrzeug_id=f, datum="2026-05-10", km=1000, ml=40000, preis=1500, betrag=6000, fremd=150000, fremd_waehrung="CZK", fremd_kurs=25.0))
    db.save("buchungen", dict(art="umbuchung", datum="2026-05-11", betrag=5000, text="Auf Spar", konto_id=g, ziel_konto_id=s))
    db.save("fixkosten", dict(name="Miete", betrag=50000, naechste="2026-05-12", tag=12, konto_id=g))
    db.save("personen", dict(name="Anna"))
    db.save("buchungen", dict(art="ausgabe", datum="2026-01-01", betrag=100, text="Bäckerei Muster", kategorie_id=db.kategorie("Lebensmittel")))
    text = ("Datum;Partnername;Verwendungszweck;Betrag\n12.05.2026;Beispielmarkt;;-20,00\n12.05.2026;Benzina;;-61,00\n11.05.2026;Spar;;-50,00\n13.05.2026;Vermieter;;-500,00\n"
            "14.05.2026;Anna Test;Abo;3,00\n14.05.2026;Bäckerei Muster Filiale 3;;-4,00\n14.05.2026;Bäckerei Muster Filiale 3;;-4,00\n")
    u = B.vorschlagen(db, g, bank(tmp_path, text)["umsaetze"])
    assert [x["was"] for x in u] == ["verbinden", "verbinden", "verbinden", "fix", "zahlung", "ausgabe", "ausgabe"] and u[5]["kategorie"] == ("Lebensmittel", "ausgabe")
    assert B.uebernehmen(db, g, u, ("2026-05-14", 12345)) == dict(neu=3, verbunden=3, bestaetigt=1)
    assert R.kontostand(db, g) == 12345
    t = db.one("SELECT b.betrag, t.preis FROM tankungen t JOIN buchungen b ON b.id=t.buchung_id")
    assert tuple(t) == (6100, 1525) and db.wert("SELECT naechste FROM fixkosten") == "2026-06-12"
    assert {x["was"] for x in B.vorschlagen(db, g, bank(tmp_path, text)["umsaetze"])} == {"da"}               # zweiter Import: nichts doppelt
    v = B.vorschlagen(db, s, bank(tmp_path, "Datum;Text;Betrag\n12.05.2026;Von Giro;50,00\n")["umsaetze"])     # dieselbe Umbuchung vom anderen Konto aus
    assert v[0]["was"] == "verbinden"
    B.uebernehmen(db, s, v)
    assert R.kontostand(db, s) == 5000


def test_trade_republic(db, tmp_path):
    from app import bankimport as B
    from app import rechnen as R
    k = db.save("konten", dict(name="TR"))
    kopf = '"datetime","date","account_type","category","type","asset_class","name","symbol","shares","price","amount","fee","tax","currency","description","transaction_id","mcc_code"\n'
    z = ['2026-05-02T10:00:00Z,2026-05-02,DEFAULT,TRADING,BUY,FUND,Beispiel ETF,IE00B4L5Y983,1.500000,100.0,-150.000000,-1.000000,,EUR,Buy trade,a1,',
         '2026-06-02T10:00:00Z,2026-06-02,DEFAULT,CASH,DIVIDEND,FUND,Beispiel ETF,IE00B4L5Y983,1.5,,10.000000,,-2.750000,EUR,Dividend,a2,',
         '2026-06-03T10:00:00Z,2026-06-03,DEFAULT,CASH,CARD_TRANSACTION,,Laden,,,,-3.200000,,,EUR,x,a3,5411',
         '2026-06-04T10:00:00Z,2026-06-04,DEFAULT,CORPORATE_ACTION,SPLIT,FUND,Beispiel ETF,IE00B4L5Y983,1,,,,,EUR,x,a4,',
         '2026-06-05T10:00:00Z,2026-06-05,DEFAULT,TRADING,SELL,FUND,Beispiel ETF,IE00B4L5Y983,-0.5,120,60.0,-1.0,,EUR,x,a5,']
    d = bank(tmp_path, kopf + "\n".join(z))
    assert d["bank"] == "Trade Republic" and d["ausgelassen"] == ["1 × split"]
    u = B.vorschlagen(db, k, d["umsaetze"])
    assert [x["was"] for x in u] == ["kauf", "dividende", "ausgabe", "verkauf"]
    for x in u:
        x["an"] = True
    B.uebernehmen(db, k, u)
    w = db.one("SELECT * FROM werte")
    assert R.bestand(db, w) == (1.0, 15100 - 5900) and w["art"] == "etf" and R.dividenden(db, w["id"]) == 725
    assert R.kontostand(db, k) == -15100 + 725 - 320 + 5900 and db.wert("SELECT brutto FROM buchungen WHERE art='einnahme'") == 1000
    assert {x["was"] for x in B.vorschlagen(db, k, bank(tmp_path, kopf + "\n".join(z))["umsaetze"])} == {"da"}


# ---------------------------------------------------------------- Belege (erfunden)
def test_tankbeleg_deuten():
    from datetime import date
    from app import belege as G
    h = date(2026, 12, 30)
    b = G.tankbeleg(["TURMÖL Tankstelle", "Musterweg 1", "4040 Linz", "ATU12345678", "12.12.2026  14:03", "Säule 3  Diesel", "45,20 l  x  1,639 EUR/l", "Summe EUR  74,08", "MWSt 20,00%  12,35"], heute=h)
    assert (b["liter"], b["preis"], b["betrag"], b["datum"], b["sicher"]) == (45.2, 1.639, 74.08, "2026-12-12", True)
    assert (b["betreiber"], b["ort"], b["land"], b["waehrung"]) == ("Turmöl", "Linz", "AT", "EUR")
    assert G.tankbeleg(["Diesel", "45,201 x 1,639 EUR/l", "Summe EUR 74,08"], heute=h)["liter"] == 45.2      # kleines l als 1 gelesen
    c = G.tankbeleg(["BENZINA", "382 73 Vyšší Brod", "DIČ CZ12345678", "Datum: 03.11.2026", "NATURAL 95  38,50 l", "Cena 36,90 Kč/l", "CELKEM  1420,65 Kč"], heute=h)
    assert (c["liter"], c["preis"], c["betrag"], c["waehrung"], c["land"]) == (38.5, 36.9, 1420.65, "CZK", "CZ")
    t = G.tankbeleg(["Diesel", "Menge 30,00 l", "Total EUR 48,00"], heute=h)
    assert t["preis"] == 1.6 and not t["sicher"]                  # nur zwei Werte gelesen: ausgerechnet, bitte prüfen
    assert G.tankbeleg(["Supermarkt", "Milch 1,59", "Brot 3,20", "Summe 4,79"], heute=h) is None


def test_tacho_und_ki_nachrechnen():
    from app import belege as G
    fz = [(1, 96500), (2, 250000)]
    assert G.tacho(["12:45  21,5 °C", "trip 432.1", "96 812 km"], fz) == dict(km=96812, fahrzeug_id=1, sicher=True)
    assert G.tacho(["250.420"], fz)["fahrzeug_id"] == 2 and G.tacho(["90", "120"], fz) is None
    gut = dict(art="tankbeleg", liter=40.0, preis_pro_liter=1.5, betrag=60.0, waehrung="EUR", datum="", tankstelle="OMV", ort="Wels", km_stand=None)
    assert G.ki_pruefen(gut, [], [], fz)["sicher"] and not G.ki_pruefen(dict(gut, betrag=66.0), [], [], fz)["sicher"]
    s = G.ki_pruefen(dict(gut, liter="45,20 l", preis_pro_liter="1.639", betrag="74,08"), [], [], fz)
    assert (s["liter"], s["preis"], s["betrag"], s["sicher"], s["betreiber"]) == (45.2, 1.639, 74.08, True, "OMV")
    assert G.ki_pruefen(dict(gut, liter="45,20", preis_pro_liter="1639", betrag="74,08"), [], [], fz)["sicher"]
    assert G.ki_pruefen(dict(gut, tankstelle="leer", ort="leer"), [], [], fz)["ort"] is None
    assert G.ki_pruefen(dict(gut, art="anderes"), [], [], fz) is None and G.ki_pruefen(dict(art="tacho", km_stand=96900), [], [], fz)["fahrzeug_id"] == 1


def test_neues_wertpapier_mit_dividende_in_einer_datei(db):
    from app import bankimport as B
    from app import rechnen as R
    k = db.save("konten", dict(name="TR"))
    def z(i, d, b, art, **x):
        return dict(id=i, datum=d, betrag=b, text="Beispiel ETF", papier="Beispiel ETF", isin="IE00B4L5Y983", klasse="FUND", wert_art=art, stueck=x.get("stueck"))
    u = [z("0", "2026-01-02", 100, "dividende"), z("1", "2026-05-02", 7000, "verkauf", stueck=0.5), z("2", "2026-05-02", -15000, "kauf", stueck=1.5), z("3", "2026-06-02", 725, "dividende")]
    B.vorschlagen(db, k, u)
    assert [x["an"] for x in u] == [False, True, True, True]      # Dividende vor dem ersten Kauf: gehört zu etwas Älterem
    B.uebernehmen(db, k, u)
    w = db.one("SELECT * FROM werte")
    assert R.bestand(db, w)[0] == 1.0 and R.dividenden(db, w["id"]) == 725 and db.wert("SELECT COUNT(*) FROM werte") == 1


def test_ki_antwort_wird_geprueft():
    from app import bankimport as B
    t = ["POS 12 K1 MUSTERLADEN LINZ", "Gasthof Muster"]
    k = ["Lebensmittel", "Essen gehen"]
    roh = [dict(nr=1, name="MUSTERLADEN", kategorie="Lebensmittel"), dict(nr=2, name="Hotel Erfunden", kategorie="Erfunden"), dict(nr=9, name="x", kategorie=k[0]), "kaputt", dict(nr="1")]
    assert B.ki_pruefen(roh, t, k) == {t[0]: ("Musterladen", "Lebensmittel")}
    assert B.ki_pruefen([dict(nr=1, name="POS", kategorie="Lebensmittel")], t, k) == {t[0]: (None, "Lebensmittel")}
    u = dict(was="ausgabe", kategorie=None, text="Muster", zweck="Rechnung AT12 3456 7890 1234 5678 Nr 99887766")
    assert "3456" not in B.ki_text(u) and "99887766" not in B.ki_text(u)
    assert B.fuer_ki([u, dict(u), dict(u, kategorie=("Sprit", "ausgabe")), dict(u, was="kauf")]) == {"ausgabe": [B.ki_text(u)]}


def test_datenordner_nie_daten_anderer_programme(db, tmp_path):
    """Quittlys Datenbank heißt auch daten.db. Sie darf weder geöffnet noch verändert werden."""
    import sqlite3

    from app import umzug
    fremd = tmp_path / "Quittly"
    (fremd / "Belege").mkdir(parents=True)
    con = sqlite3.connect(fremd / "daten.db")
    con.execute("CREATE TABLE bookings(id)")
    con.commit()
    con.close()
    vorher = (fremd / "daten.db").read_bytes()
    for p in (fremd, fremd / "Belege"):
        with pytest.raises(umzug.UmzugFehler):
            umzug.ziel_pruefen(p, db.data_dir, tmp_path / "sich")
    assert not umzug.ist_monetly(fremd) and umzug.ist_monetly(db.data_dir)
    assert (fremd / "daten.db").read_bytes() == vorher and sorted(x.name for x in fremd.iterdir()) == ["Belege", "daten.db"]
