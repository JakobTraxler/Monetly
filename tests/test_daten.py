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
    info = updater.auswerten(d)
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
    assert kurse.alle_laden([(1, "A"), (2, "B")]) == ({1: dict(kurs_eur=1.0)}, ["B"])
