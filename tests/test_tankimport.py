"""Abrechnungen von Tankkarten. Alle Karten, Kennzeichen, Orte und Beträge sind erfunden."""
import pytest

from app import tankimport as T

NETTO = """Beispielkarte GmbH   Rechnung 01.03.2026 - 31.03.2026
Datum KM Stand Lieferschein Bezogen von Produkt Menge Preis pro Einheit Netto Rabatt pro Einheit Netto Total Netto MwSt Total Brutto
Kartennr. 1111222233334444555 Fahrzeugnr. 000001 KFZ Kennzeichen XX-123AB Fahrer Kostenstelle
04.03.2026 50100 TS MUSTERSTADT, TESTWEG 1 N Diesel 40,00 LTR 1,500 -0,0250 59,00 20 11,80 70,80
Gesamt 1111222233334444555 000001 XX-123AB 59,00 11,80 70,80
Kartennr. 1111222233334444555 Fahrzeugnr. 2 KFZ Kennzeichen XX-123AB Fahrer Kostenstelle
05.03.2026 120500 1234567890 TS BEISPIELDORF, HAUPTSTR. 22 N Diesel 50,00 LTR 1,600 -0,0250 78,75 20 15,75 94,50
20.03.2026 9876543210 TS MUSTERSTADT, TESTWEG 1 N Diesel 30,00 LTR 1,700 -0,0250 50,25 20 10,05 60,30
21.03.2026 TS MUSTERSTADT, TESTWEG 1 N AdBlue 10,00 LTR 0,800 8,00 20 1,60 9,60
Gesamt Firmensumme 188,00 37,60 225,60
Gesamt Kraftstoffe 225,60
"""


def test_netto_mit_rabatt_und_zwei_fahrzeugen():
    d = T.aus_text(NETTO)
    a, b, c = d["tankungen"]
    assert (a["datum"], a["km"], a["ml"], a["betrag"], a["rabatt"], a["preis"], a["ort"]) == ("2026-03-04", 50100, 40000, 7080, 120, 1770, "Musterstadt, Testweg 1")
    assert (b["km"], b["betrag"], b["rabatt"]) == (120500, 9450, 150) and b["gruppe"] == c["gruppe"] != a["gruppe"]
    assert c["km"] is None and c["betrag"] == 6030            # die Lieferscheinnummer ist kein km-Stand
    assert all(x["sicher"] for x in d["tankungen"]) and d["summe_passt"] and len(d["ausgelassen"]) == 1
    assert set(d["gruppen"].values()) == {"Karte …4555, Fahrzeug 000001, XX-123AB", "Karte …4555, Fahrzeug 2, XX-123AB"}


@pytest.mark.parametrize("zeile, soll", [
    ("12.04.2026 08:15 OMV Musterstadt Super 95 45,20 l 1,639 74,08", (None, 45200, 7408, "OMV", "Musterstadt")),
    ("12.04.26 Shell Beispieldorf 61.200 km Diesel 1,609 €/l 52,10 l 83,83 €", (61200, 52100, 8383, "Shell", "Beispieldorf")),
    ("2026-04-12 14:02 Avanti Testhausen Diesel 52.10 L 1.589 82.79", (None, 52100, 8279, "Avanti", "Testhausen")),
    ("12/04/2026 Eurosuper 40,00 1,500 60,00 Turmöl Testhausen", (None, 40000, 6000, "Turmöl", "Testhausen")),
    ("12.04.2026 Turmöl Testhausen Diesel 45,20 l 1,639 1,36- 72,72", (None, 45200, 7272, "Turmöl", "Testhausen"))])
def test_andere_anbieter(zeile, soll):
    d = T.aus_text("Abrechnung Tankkarte\n" + zeile + "\nSumme 1,00\n")
    t, = d["tankungen"]
    assert (t["km"], t["ml"], t["betrag"], t["betreiber"], t["ort"]) == soll and t["datum"] == "2026-04-12" and not d["summe_passt"]


def test_jede_zelle_eine_eigene_zeile():
    t, = T.aus_text("Datum\nkm\nProdukt\n12.04.2026\n45100\nOMV Musterstadt\nDiesel\n40,00 l\n1,500\n60,00\nSumme\n60,00\n")["tankungen"]
    assert (t["km"], t["ml"], t["betrag"]) == (45100, 40000, 6000)


def test_was_nicht_aufgeht_wird_gezeigt_statt_geraten():
    d = T.aus_text("12.04.2026 OMV Musterstadt Diesel 40,00 l 1,500 99,00\n13.04.2026 OMV Musterstadt Diesel -40,00 l 1,500 -60,00\n14.04.2026 Zahlung erhalten 100,00\n")
    assert d["tankungen"] == [] and len(d["ausgelassen"]) == 2
    t, = T.aus_text("Alle Preise netto\n12.04.2026 OMV Musterstadt Diesel 40,00 l 1,500 60,00\n")["tankungen"]
    assert t["netto"] and not t["sicher"]


def test_zusammengeklebte_zeilen_gehen_nicht_verloren():
    d = T.aus_text(NETTO.replace("Kostenstelle\n", "Kostenstelle ").replace("70,80\nGesamt", "70,80 Gesamt"))
    assert [t["betrag"] for t in d["tankungen"]] == [7080, 9450, 6030] and len(d["gruppen"]) == 2
    d = T.aus_text("OMV Musterstadt Diesel 40,00 l 1,500 60,00\n12.04.2026 OMV Musterstadt Diesel 40,00 l 1,500 60,00\n")
    assert len(d["tankungen"]) == 1 and "ohne Datum" in d["ausgelassen"][0]


def test_csv_und_kontoauszug(tmp_path):
    f = tmp_path / "karte.csv"
    f.write_text("Datum;Kartennummer;Kennzeichen;Tankstelle;Produkt;Menge;Betrag Brutto;Kilometerstand\n03.05.2026 10:12;999988887777;XX-1AB;Shell Testhausen;Diesel;40,00;64,00;51.000\n"
                 "04.05.2026;999988887777;XX-1AB;Shell Testhausen;Autowäsche;1;12,00;\n", encoding="utf-8")
    d = T.lesen(f)
    t, = d["tankungen"]
    assert (t["datum"], t["km"], t["ml"], t["betrag"], t["preis"], t["betreiber"]) == ("2026-05-03", 51000, 40000, 6400, 1600, "Shell") and len(d["ausgelassen"]) == 1
    f.write_text("Buchungsdatum;Partnername;Betrag\n12.05.2026;Tankstelle;-50,00\n", encoding="utf-8")
    assert T.lesen(f) is None                                 # bleibt ein Kontoauszug


def test_pdf(tmp_path, fenster):
    from PySide6.QtGui import QFont, QPageLayout, QPainter, QPdfWriter
    w = QPdfWriter(str(tmp_path / "a.pdf"))
    w.setPageOrientation(QPageLayout.Landscape)
    p = QPainter(w)
    p.setFont(QFont("Jost", 7))
    for i, z in enumerate(NETTO.splitlines()):
        p.drawText(100, 400 + i * 300, z)
    p.end()
    d = T.lesen(tmp_path / "a.pdf")
    assert [t["betrag"] for t in d["tankungen"]] == [7080, 9450, 6030] and d["summe_passt"]
    w = QPdfWriter(str(tmp_path / "leer.pdf"))
    QPainter(w).end()
    with pytest.raises(T.TankFehler):
        T.lesen(tmp_path / "leer.pdf")


def test_abgleich_und_kein_doppelter_import(db, auto, tanke):
    zwei = db.save("fahrzeuge", dict(name="Zweitauto"))
    tanke("2026-02-20", 49500, 40)
    db.tankung_speichern(dict(fahrzeug_id=zwei, datum="2026-03-05", km=120500, ml=50000, preis=1920, betrag=9600, voll=False, notiz="bleibt"))
    d = T.aus_text(NETTO)
    a, b = list(d["gruppen"])
    assert (T.fahrzeug_raten(db, d, a), T.fahrzeug_raten(db, d, b), T.fahrzeug_raten(db, d, b, auto)) == (auto, zwei, auto)
    assert {x["was"] for x in T.vorschlagen(db, d["tankungen"], {})} == {"ohne"}
    fz = {a: auto, b: zwei}
    v = T.vorschlagen(db, d["tankungen"], fz)
    assert [x["was"] for x in v] == ["neu", "anders", "neu"] and "96,00" in v[1]["hinweis"] and "km-Stand fehlt" in v[2]["hinweis"]
    alle = [dict(x, an=True, voll=True) for x in v]
    with pytest.raises(T.TankFehler):
        T.uebernehmen(db, [dict(alle[0], km=49500)] + alle[1:])       # km-Stand gibt es schon: gar nichts wird geschrieben
    assert db.wert("SELECT COUNT(*) FROM tankungen") == 2 and db.wert("SELECT betrag FROM buchungen WHERE km=120500") == 9600
    k = db.save("konten", dict(name="Tankkarte"))
    assert T.uebernehmen(db, alle, None, k) == dict(neu=2, angepasst=1)
    r = db.one("SELECT t.*, b.betrag, b.notiz, b.konto_id FROM tankungen t JOIN buchungen b ON b.id=t.buchung_id WHERE t.km=120500")
    assert (r["betrag"], r["preis"], r["voll"], r["notiz"], r["konto_id"]) == (9450, 1920, 0, "bleibt", k) and r["rabatt"] == 150
    r = db.one("SELECT * FROM tankungen WHERE km=50100")
    assert (r["rabatt"], r["preis"]) == (120, 1800) and db.wert("SELECT COUNT(*) FROM tankungen WHERE km IS NULL") == 1
    assert {x["was"] for x in T.vorschlagen(db, d["tankungen"], fz)} == {"da"}
    d["tankungen"][2]["km"] = 121000                          # auf einer späteren Abrechnung steht der km-Stand
    v = T.vorschlagen(db, d["tankungen"], fz)
    assert v[2]["was"] == "anders" and v[2]["hinweis"] == "Der km-Stand wird ergänzt"
    assert T.uebernehmen(db, [dict(x, an=True, voll=True) for x in v], None, k) == dict(neu=0, angepasst=1)
    assert db.wert("SELECT COUNT(*) FROM tankungen WHERE km=121000") == 1 and db.wert("SELECT betrag FROM buchungen WHERE km=121000") == 6030


def test_firma_zahlt_beim_import(db, auto):
    karte = db.save("tankkarten", dict(name="Firmenkarte", firma=1))
    d = T.aus_text(NETTO)
    v = T.vorschlagen(db, d["tankungen"], {g: auto for g in d["gruppen"]})
    T.uebernehmen(db, [dict(x, an=x["km"] == 50100, voll=True) for x in v], karte)
    b = db.one("SELECT * FROM buchungen")
    assert (b["betrag"], b["anteil"], b["konto_id"]) == (7080, 0, None)


def test_fenster(fenster, auto_id, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QMessageBox

    from app.dialoge_fahrzeug import TankkartenDialog
    monkeypatch.setattr(QMessageBox, "information", lambda *a: None)
    db = fenster.db
    zwei = db.save("fahrzeuge", dict(name="Zweitauto"))
    d = TankkartenDialog(fenster, T.aus_text(NETTO))
    assert d.speichern() == "Es ist nichts angehakt."
    for c, i in zip(d.fz.values(), (auto_id, zwei)):
        c.setCurrentIndex(c.findData(i))
        c.activated.emit(c.currentIndex())
    an = [d.t.item(i, d.AN).checkState() == Qt.Checked for i in range(3)]
    assert an == [True, True, True] and "wird markiert" in d.t.item(2, 8).text()
    d.t.item(2, d.KM).setText("121.000")
    d.t.item(0, d.VOLL).setCheckState(Qt.Unchecked)
    d.t.item(0, d.WO).setText("Turmöl Musterstadt")
    d.fz[list(d.fz)[1]].activated.emit(0)                     # Neu füllen behält die Eingaben
    assert d.t.item(2, d.KM).text() == "121.000" and d.t.item(0, d.WO).text() == "Turmöl Musterstadt"
    assert d.speichern() is None
    r = db.one("SELECT * FROM tankungen WHERE km=50100")
    assert (r["voll"], r["betreiber"], r["ort"]) == (0, "Turmöl", "Musterstadt") and db.wert("SELECT COUNT(*) FROM tankungen") == 3
    e = TankkartenDialog(fenster, T.aus_text(NETTO))          # Zuordnung gemerkt, aber keine Kartennummer
    assert [c.currentData() for c in e.fz.values()] == [auto_id, zwei] and {z["was"] for z in e.zeilen} == {"da"}
    assert "4555" not in fenster.config.path.read_text(encoding="utf-8")
