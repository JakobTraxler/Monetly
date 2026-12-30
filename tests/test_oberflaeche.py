"""Fenster wirklich bedienen: ausfüllen, speichern, wieder öffnen."""
import pytest

from app import dialoge as D
from app import dialoge_fahrzeug as DF
from app import dialoge_geld as DG
from app import rechnen as R


def test_seiten_leer_und_alle_jahre(fenster):
    for k in fenster.seiten:
        fenster.go(k)
    fenster.jahr_wahl.setCurrentIndex(0)
    for k in fenster.seiten:
        fenster.go(k)


def test_reparatur_mappe(fenster, auto_id, tmp_path):
    from PySide6.QtGui import QColor, QImage
    bild = QImage(3000, 1500, QImage.Format_RGB32)
    bild.fill(QColor("red"))
    bild.save(str(tmp_path / "rep.png"))
    db = fenster.db
    d = DF.ReparaturDialog(fenster, db, auto_id)
    assert d.speichern()                                     # nur der Name ist Pflicht
    d.name.setText("Ölservice")
    d.datum.ohne.setChecked(True)
    d.t.setzen([["Ölfilter", "1", "12,50", "15.000", "12", "OF 123", "Händler"], ["Öl", "5 l", "40", "", "", "", ""]])
    d._zeigen()
    assert "Speichern geht trotzdem" in d.hinweis.text() and "52,50" in d.summe.text()
    d.preis.setText("60")                                    # es zählt der eingetragene Preis, nicht die Summe der Teile
    d.dateien.dazu([str(tmp_path / "rep.png")])
    assert d.speichern() is None
    assert db.wert("SELECT SUM(betrag) FROM buchungen") == 6000 and db.wert("SELECT COUNT(*) FROM teile") == 2
    p = db.datei_pfad(db.one("SELECT * FROM dateien"))
    assert p.suffix == ".jpg" and QImage(str(p)).width() == 2000 and (tmp_path / "rep.png").exists()
    e = DF.ReparaturDialog(fenster, db, id_=d.id_)
    assert e.preis.cent() == 6000 and e.t.werte()[0][3] == "15.000" and e.datum.iso() is None
    e._teilen()
    e.tz.setzen([["01.03.2026", "40", "Anzahlung"], ["", "35", ""]])
    e._zahlung_neu()
    assert e.speichern() is None
    assert [(r["datum"], r["betrag"]) for r in db.all("SELECT * FROM buchungen ORDER BY id")] == [("2026-03-01", 4000), (None, 3500)]
    f = DF.ReparaturDialog(fenster, db, id_=d.id_)
    f.tz.setzen([["01.03.2026", "75", "Alles"]])
    f._zahlung_neu()
    assert f.speichern() is None and db.wert("SELECT COUNT(*) FROM buchungen") == 1 and db.wert("SELECT SUM(betrag) FROM buchungen") == 7500
    g = DF.ReparaturDialog(fenster, db)
    g.vorlage(d.id_)
    assert g.name.text() == "Ölservice" and len(g.t.werte()) == 2 and g.preis.cent() is None
    fenster.go(("fahrzeuge", auto_id))
    s = fenster.seiten["fahrzeuge"]
    s.reiter.setCurrentIndex(2)
    for k in s.chips:
        s._filtern(k)
    db.save("buchungen", dict(art="ausgabe", betrag=500, text="Matte", fahrzeug_id=auto_id))
    s._filtern("sonstiges")
    assert s.l_rep.rowCount() == 1
    s._umwandeln(db.wert("SELECT MAX(id) FROM buchungen"))
    assert db.wert("SELECT COUNT(*) FROM reparaturen") == 2


def test_fixdialog_mitzahler_und_rhythmus(fenster):
    db = fenster.db
    d = DG.FixDialog(fenster, db)
    d.name.setText("Musikabo")
    d.betrag.setText("20,99")
    d.mit.dazu("Anna", 300)
    d.mit.dazu("Ben", 4800)
    d.mit.zeilen[1][3].setCurrentIndex(2)                    # 48 € pro Jahr = 4 € pro Zahlung
    d.mit.geaendert.emit()
    assert d.anteil.cent() == 1399 and d.speichern() is None
    f = db.one("SELECT * FROM fixkosten")
    assert f["anteil"] == 1399 and {r["betrag"] for r in db.all("SELECT betrag FROM fix_mitzahler")} == {300, 400}
    e = DG.FixDialog(fenster, db, f["id"])
    e.betrag.setText("22,99")
    assert "Passen die Anteile" in e.info.text()
    e.rh.setzen(2, "woche")
    assert e.speichern() is None
    f = db.one("SELECT * FROM fixkosten")
    assert (f["rhythmus"], f["einheit"], f["anteil"]) == (2, "woche", 1599) and len(R.preisverlauf(db, f["id"])) >= 1
    g = DG.FaelligDialog(fenster, db)
    assert g.speichern() is None and db.wert("SELECT COUNT(*) FROM mitzahler") == 2
    z = DG.ZahlungDialog(fenster, db, 1)
    assert z.betrag.cent() == 300 and z.speichern() is None and R.personen_stand(db)[0]["offen"] == 0
    for i in range(3):
        fenster.go(("fixkosten", i))


def test_sparkonto_und_sparrate(fenster):
    db = fenster.db
    giro = db.save("konten", dict(name="Giro", start=100000, seit="2026-01-01"))
    k = DG.KontoDialog(fenster, db)
    k.name.setText("Urlaub")
    k.spar.setChecked(True)
    assert k.speichern()                                     # Betrag fehlt
    k.betrag.setText("300")
    k.von.setCurrentIndex(k.von.findData(giro))
    assert k.speichern() is None
    f = db.one("SELECT * FROM fixkosten")
    assert (f["art"], f["konto_id"], f["ziel_konto_id"]) == ("sparen", giro, 2)
    db.save("werte", dict(name="ETF", art="etf", menge=0, kurs_eur=50.0, seit="2026-01-01"))
    d = DG.FixDialog(fenster, db, art="sparen")
    d.name.setText("ETF")
    d.betrag.setText("100")
    assert d.speichern()                                     # Ziel fehlt
    d.wohin.setCurrentIndex(d.wohin.findData("w1"))
    assert d.speichern() is None
    g = DG.FaelligDialog(fenster, db)
    assert g.speichern() is None and R.bestand(db, db.one("SELECT * FROM werte")) == (2, 10000)
    w = DG.WertDialog(fenster, db, id_=1)
    assert w.menge.text() == "2" and w.speichern() is None and R.bestand(db, db.one("SELECT * FROM werte")) == (2, 10000)
    w = DG.WertDialog(fenster, db, id_=1)
    w.menge.setText("3")
    w.isin.setText("IE00B4L5Y984")
    assert "ISIN" in w.speichern()
    w.isin.setText("IE00 B4L5 Y983")
    assert w.speichern() is None and R.bestand(db, db.one("SELECT * FROM werte"))[0] == 3
    assert DG.AbgleichDialog(fenster, db, giro).speichern() is None
    fenster.go("vermoegen")
    s = fenster.seiten["vermoegen"]
    for key, dazu in (("w1", False), ("k1", True), ("ein", False), (None, False)):
        s._linie(key, dazu)
        s.d.grab()
    s.modus.setCurrentIndex(2)
    s.d.grab()
    for i in range(3):
        fenster.go(("sparen", i))


def test_buchung_mehr_felder(fenster, auto_id):
    db = fenster.db
    b = db.save("fahrzeuge", dict(name="Zweites"))
    g = DF.GruppeDialog(fenster, db)
    g.name.setText("Kennzeichen")
    assert g.speichern()                                     # braucht zwei Fahrzeuge
    from PySide6.QtCore import Qt
    for i in range(2):
        g.t.item(i, 0).setCheckState(Qt.Checked)
    assert g.speichern() is None
    d = D.BuchungDialog(fenster, db, "ausgabe")
    d.betrag.setText("100")
    d.fz.setCurrentIndex(d.fz.findData(f"g{g.id_}"))
    d.stich.setText("Rom, urlaub , rom")
    d.mit.dazu("Anna", 2500)
    assert d.speichern() is None
    r = db.one("SELECT * FROM buchungen")
    assert (r["gruppe_id"], r["fahrzeug_id"], r["anteil"], r["stichworte"]) == (g.id_, None, 7500, "Rom, urlaub") and b
    e = D.BuchungDialog(fenster, db, id_=r["id"])
    assert e.fz.currentData() == f"g{g.id_}" and e.anteil.cent() == 7500 and e.speichern() is None
    n = D.BuchungDialog(fenster, db, "einnahme")
    n.betrag.setText("2.000")
    n.kat.setCurrentIndex(n.kat.findText("Gehalt"))
    n.brutto.setText("2.500")
    n.details.setPlainText("Grundgehalt: 2.300\nÜberstunden: 200")
    assert "20,0 %" in n.abzug.text() and n.speichern() is None
    assert DG.GrundgehaltDialog(fenster, db).speichern()
    db.run("INSERT INTO grundgehalt VALUES('2026-01-01',200000,160000,NULL)")
    db.run("INSERT INTO grundgehalt VALUES('2026-06-01',210000,NULL,NULL)")
    for i in range(3):
        fenster.go(("einkommen", i))
    fenster.go("buchungen")
    s = fenster.seiten["buchungen"]
    s.stich.setCurrentIndex(s.stich.findData("urlaub"))
    assert s.l.rowCount() == 1


def test_handy_ordner(fenster, auto_id, tmp_path):
    import os
    import time
    from PySide6.QtGui import QColor, QImage
    from app import handy
    o = tmp_path / "cloud"
    o.mkdir()
    b = QImage(200, 100, QImage.Format_RGB32)
    b.fill(QColor("blue"))
    for n in ("a.jpg", "b.jpg"):
        b.save(str(o / n))
        os.utime(o / n, (time.time() - 60, time.time() - 60))
    (o / "x.exe").write_text("x")
    assert handy.pruefen(fenster, fenster.db.data_dir / "dateien")
    fenster.config.set("handy_ordner", str(o))
    d = handy.HandyDialog(fenster)
    assert d.l.count() == 2
    d.l.item(0).setSelected(True)
    d._zu_fahrzeug(auto_id)
    assert (o / "Erledigt" / "a.jpg").exists() and d.l.count() == 1 and fenster.db.wert("SELECT COUNT(*) FROM dateien") == 1
    d.l.item(0).setSelected(True)
    d._ignorieren()
    assert d.l.count() == 0 and (o / "b.jpg").exists()
    fenster.go("uebersicht")


def test_spritseite_und_rueckblick(fenster, auto_id, tmp_path):
    from app import rueckblick
    db = fenster.db
    for d, km in (("2026-05-01", 1000), ("2026-06-01", 2000)):
        db.tankung_speichern(dict(fahrzeug_id=auto_id, datum=d, km=km, ml=40000, preis=1600, betrag=6400, land="AT"))
    for t in range(1, 29):
        db.run("INSERT INTO spritpreise VALUES(?,?,?,?,?,?)", (f"2026-05-{t:02d}", "diesel", "Oberösterreich", 1650 + t, 1600, 1700))
    s = fenster.seiten["sprit"]
    s.zeit.setCurrentIndex(4)
    fenster.go("sprit")
    s.d.grab()
    assert "gespart" in s.k[3].w.text() and s.l.rowCount() == 2
    rueckblick.pdf(db, 2026, tmp_path / "r.pdf", "#157D83")
    assert (tmp_path / "r.pdf").stat().st_size > 1000
    rueckblick.RueckblickDialog(fenster, 2026)


def test_finanzimport_dialog(fenster):
    d = dict(gehalt=[], grund=[], konten=["K"], posten=[
        dict(name="Verein", betrag=5000, art="fix", rhythmus=12, monat=None, an=True, ziel=None, hinweis=""),
        dict(name="Abo", betrag=1000, art="fix", rhythmus=1, monat=None, an=True, ziel=None, hinweis="", konto="K"),
        dict(name="Abo", betrag=300, art="mitzahler", rhythmus=1, monat=None, an=False, ziel="Abo", hinweis="")])
    x = DG.FinanzImportDialog(fenster, d)
    assert "Monat" in x.speichern()


def test_kategorie_aufteilen(fenster):
    from app.einstellungen import AufteilenDialog
    db = fenster.db
    i = db.save("kategorien", dict(name="Fahrzeug: Fixkosten", art="ausgabe"))
    for t in ("Versicherung 2026", "ÖAMTC", "Vignette"):
        db.save("buchungen", dict(art="ausgabe", betrag=100, text=t, kategorie_id=i))
    assert AufteilenDialog(fenster, db).speichern() is None and not AufteilenDialog.offen(db)
    assert [r["name"] for r in db.all("SELECT k.name FROM buchungen b JOIN kategorien k ON k.id=b.kategorie_id ORDER BY b.id")] == [
        "Versicherung", "Abos & Mitgliedschaften", "Vignette & Maut"]


def test_tanken_rechnet_dritten_wert(fenster, auto_id):
    d = D.TankDialog(fenster, fenster.db, auto_id)
    d.km.setText("1000")
    d.liter.setText("50")
    d._rechnen("liter")
    d.betrag.setText("80")
    d._rechnen("betrag")
    assert d.preis.wert() == 1.6
    d.liter.setText("40")
    d._rechnen("liter")
    assert d.preis.wert() == 2.0 and d.speichern() is None
    e = D.TankDialog(fenster, fenster.db, auto_id)
    e.km.setText("1500")
    e.liter.setText("25")
    e._rechnen("liter")
    e.preis.setText("1,5")
    e._rechnen("preis")
    assert e.betrag.cent() == 3750 and "5,00 l/100 km" in e.info.text()
    assert e.speichern() is None and fenster.db.wert("SELECT COUNT(*) FROM tankungen") == 2


def test_fixkosten_und_vermoegen(fenster):
    db = fenster.db
    d = DG.FixDialog(fenster, db, art="einnahme")
    d.name.setText("Gehalt")
    d.betrag.setText("2.000")
    assert d.speichern() is None
    f = DG.FaelligDialog(fenster, db)
    assert len(f.zeilen) == 1 and f.speichern() is None
    assert db.one("SELECT art, betrag FROM buchungen")["betrag"] == 200000
    w = DG.WertDialog(fenster, db, "aktie")
    w.name.setText("Test AG")
    w.menge.setText("12,5")
    w.hand.setText("20")
    w._von_hand()
    assert w.speichern() is None
    k = DG.KontoDialog(fenster, db)
    k.name.setText("Giro")
    k.start.setText("100")
    assert k.speichern() is None
    fenster.go("vermoegen")
    fenster.geaendert()
    assert fenster.seiten["vermoegen"].k[0].w.text() == "350,00 €"
    assert DG.WertDialog(fenster, db, id_=1).menge.text() == "12,5"
    for k in fenster.seiten:
        fenster.go(k)
    D.SucheDialog(fenster)._suchen("Test")


def test_aussehen_umschalten(fenster):
    from PySide6.QtWidgets import QApplication
    fenster.go("einstellungen")
    fenster.config.set("darstellung", "dunkel")
    fenster.config.set("nav_aus", ["sparen"])
    fenster.config.set("nav", {"buchungen": ["stern", "#ff0000"]})
    fenster.aussehen()
    QApplication.processEvents()
    assert fenster.nav.item(fenster.zeilen["sparen"]).isHidden() and fenster.jetzt == "einstellungen"


def test_export(fenster, auto_id, tmp_path):
    from openpyxl import load_workbook
    from app.export import excel
    fenster.db.save("buchungen", dict(art="ausgabe", betrag=100, text="=1+1", datum="2026-01-01"))
    excel(fenster.db, tmp_path / "x.xlsx")
    c = load_workbook(tmp_path / "x.xlsx")["Buchungen"]["C2"]
    assert c.value == "=1+1" and c.data_type == "s"


def test_tanken_in_kronen(fenster, auto_id):
    db = fenster.db
    d = D.TankDialog(fenster, db, auto_id)
    d.km.setText("1000")
    d._uebernehmen(dict(art="beleg", datum="2026-11-03", liter=38.5, preis=36.9, betrag=1420.65, waehrung="CZK", betreiber="Benzina", ort="Vyšší Brod", land="CZ", sicher=True))
    assert d.betrag.text() == "1.420,65 Kč" and d.speichern()        # Kurs fehlt noch
    d.kurs.k.setText("25")
    assert d.eur.cent() == 5683 and d.speichern() is None
    b, t = db.one("SELECT * FROM buchungen"), db.one("SELECT * FROM tankungen")
    assert (b["betrag"], b["fremd"], b["fremd_waehrung"], b["datum"], t["preis"], t["land"]) == (5683, 142065, "CZK", "2026-11-03", 1476, "CZ")
    e = D.TankDialog(fenster, db, id_=t["id"])
    assert e.betrag.cent() == 142065 and e.eur.cent() == 5683 and e.speichern() is None
    a = D.BuchungDialog(fenster, db, "ausgabe")
    a.fremd_w.setCurrentIndex(a.fremd_w.findData("CZK"))
    a.kurs.k.setText("25")
    a.fremd_b.setText("250")
    a._umrechnen()
    assert a.betrag.cent() == 1000 and a.speichern() is None
    e = D.BuchungDialog(fenster, db, id_=a.id_)
    assert e.fremd_b.cent() == 25000 and e.fremd_w.currentData() == "CZK"


def test_foto_wird_nur_vorgeschlagen(fenster, auto_id, tmp_path, monkeypatch):
    import time
    from PySide6.QtWidgets import QApplication, QPushButton
    from app import belege, texterkennung
    monkeypatch.setattr(texterkennung, "moeglich", lambda: True)
    monkeypatch.setattr(belege, "auswerten", lambda *_a: dict(art="tacho", km=54321, fahrzeug_id=auto_id, sicher=True))
    f = tmp_path / "t.jpg"
    f.write_bytes(b"x")
    d = D.TankDialog(fenster, fenster.db, auto_id)
    d.dateien.dazu([str(f)])
    for _ in range(100):
        QApplication.processEvents()
        k = [b for b in d.findChildren(QPushButton) if b.text() == "Übernehmen"]
        if k:
            break
        time.sleep(0.02)
    assert d.km.text() == ""
    k[0].click()
    assert d.km.ganz() == 54321


def test_bankdialog_und_dividende(fenster, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "information", lambda *a: None)
    db = fenster.db
    k = db.save("konten", dict(name="Giro"))
    db.save("konten", dict(name="Spar"))
    u = [dict(datum="2026-05-02", betrag=-500, text="Laden", id="a"), dict(datum="2026-05-03", betrag=-700, text="Übertrag", id="b"), dict(datum="2026-05-04", betrag=900, text="X", id="c")]
    d = DG.BankDialog(fenster, dict(bank="Kontoauszug", umsaetze=u, saldo=("2026-05-04", 1000), ausgelassen=[]))
    assert d.speichern()                                          # Konto fehlt
    d.konto.setCurrentIndex(d.konto.findData(k))
    d._fuellen()
    was, ziel = d.zeilen[1][1:]
    was.setCurrentIndex(was.findData("umbuchung"))
    was.activated.emit(was.currentIndex())
    assert "Konto" in d.speichern()
    ziel.setCurrentIndex(1)
    assert d.speichern() is None and R.kontostand(db, k) == 1000 and db.wert("SELECT COUNT(*) FROM buchungen") == 3
    w = db.save("werte", dict(name="ETF", art="etf", menge=10, einstand=1000, kurs_eur=2.0, seit="2026-01-01"))
    v = DG.DividendeDialog(fenster, db, w)
    v.netto.setText("7,25")
    v.brutto.setText("10")
    assert "27,5 %" in v.info.text() and v.speichern() is None
    assert R.bestand(db, db.one("SELECT * FROM werte")) == (10, 1000) and R.dividenden(db, w) == 725
    fenster.go("vermoegen")
    fenster.seiten["vermoegen"]._linie(f"w{w}", False)


def test_service_mappe(fenster, auto_id, tmp_path):
    from PySide6.QtGui import QColor, QImage
    from app import servicemappe
    db = fenster.db
    b = QImage(400, 300, QImage.Format_RGB32)
    b.fill(QColor("red"))
    b.save(str(tmp_path / "f.png"))
    r = db.save("reparaturen", dict(fahrzeug_id=auto_id, name="Bremsen <vorne>", datum="2026-01-01", km=1000))
    db.save("teile", dict(reparatur_id=r, name="Scheiben", menge="2", preis=5000))
    db.datei_hinzufuegen(tmp_path / "f.png", reparatur_id=r)
    db.save("reparaturen", dict(fahrzeug_id=auto_id, name="Geplantes", status="geplant"))
    assert servicemappe.erzeugen(db, auto_id, tmp_path / "m.pdf", "#157D83", kosten=True) == (1, 1)
    assert (tmp_path / "m.pdf").stat().st_size > 3000


def _warte(fn, sek=5):
    import time
    from PySide6.QtWidgets import QApplication
    ende = time.time() + sek
    while time.time() < ende and not fn():
        QApplication.processEvents()
        time.sleep(0.01)
    return fn()


@pytest.fixture
def ki_ordner(tmp_path, monkeypatch):
    monkeypatch.setenv("MONETLY_KI_ORDNER", str(tmp_path / "ki"))
    monkeypatch.setenv("QUITTLY_KI_ORDNER", str(tmp_path / "quittly"))
    return tmp_path


def test_ki_laedt_nur_auf_klick_und_im_hintergrund(fenster, ki_ordner, monkeypatch):
    import threading
    from app import ki
    from app.einstellungen import KiDialog
    gerufen, weiter = [], threading.Event()

    def einrichten(modell, melden, abbruch):
        gerufen.append(modell)
        melden("Modell wird geladen: 1,0 von 2,0 GB", 0.5)
        while not abbruch():
            if weiter.wait(0.02):
                raise ki.KiFehler("Keine Verbindung")
        raise ki.Abbruch()
    monkeypatch.setattr(ki, "einrichten", einrichten)
    d = KiDialog(fenster)
    d.geht = True
    fenster.go("einstellungen")
    assert not gerufen and not ki.aktiv() and not ki.ordner().exists() and fenster.ki_lauf.leiste.isHidden() and "GB" in d.gross.text()
    d._start()
    assert _warte(lambda: d.balken.value() == 500) and not fenster.ki_lauf.leiste.isHidden() and d.zu.text() == "Im Hintergrund weiter"
    d.reject()                                                     # Fenster zu, der Download läuft weiter
    assert fenster.ki_lauf.laeuft and "Hintergrund" in fenster.seiten["einstellungen"].l_ki.text()
    d = KiDialog(fenster)
    assert "1,0 von 2,0" in d.text.text() and not d.ab.isHidden()
    fenster.ki_lauf.abbrechen()
    assert _warte(lambda: not fenster.ki_lauf.laeuft) and "Abgebrochen" in d.text.text() and "Nicht eingerichtet" in fenster.seiten["einstellungen"].l_ki.text()
    weiter.set()
    d._start()
    assert _warte(lambda: not fenster.ki_lauf.laeuft) and "Keine Verbindung" in fenster.ki_lauf.l_text.text() and d.los.isEnabled()


def test_ki_von_quittly_mitbenutzen(fenster, ki_ordner):
    import json
    import shutil
    from app import ki
    from app.einstellungen import KiDialog, quittly_verwenden
    q = ki_ordner / "quittly"
    assert ki.quittly_modell() is None
    (q / "programm").mkdir(parents=True)
    (q / "modelle").mkdir()
    (q / "programm" / "ollama").write_text("x")
    (q / "stand.json").write_text(json.dumps(dict(modell="qwen3-vl:4b-instruct")))
    assert ki.quittly_modell() is None                             # dort noch nicht fertig geladen
    (q / "stand.json").write_text(json.dumps(dict(modell="qwen3-vl:4b-instruct", fertig=True)))
    fenster.go("einstellungen")
    s = fenster.seiten["einstellungen"]
    s._ki_stand()
    assert not ki.aktiv() and not s.b_quittly.isHidden() and not KiDialog(fenster).quittly.isHidden()
    vorher = {p: p.read_bytes() for p in q.rglob("*") if p.is_file()}
    assert quittly_verwenden(fenster) and ki.aktiv() and ki.modell() == "qwen3-vl:4b-instruct" and ki.programm() == q / "programm" / "ollama"
    s._ki_stand()
    assert "Quittly" in s.l_ki.text() and "Mittel" in s.l_ki.text() and "Nicht mehr" in s.b_ki_weg.text()
    s._ki_weg()
    assert not ki.aktiv() and {p: p.read_bytes() for p in q.rglob("*") if p.is_file()} == vorher
    ki.quittly_nutzen()
    shutil.rmtree(q)                                               # in Quittly gelöscht
    s._ki_stand()
    assert not ki.aktiv() and "nicht mehr da" in s.l_ki.text()


def test_hohes_fenster_wird_scrollbar(fenster, auto_id):
    from PySide6.QtWidgets import QApplication
    d = D.TankDialog(fenster, fenster.db, auto_id)
    d.show()
    d.w.setCurrentIndex(1)
    d.dateien.setMinimumHeight(1200)                              # größer als jeder Bildschirm
    d.adjustSize()
    QApplication.processEvents()
    assert d.rolle is not None and d.height() <= d.screen().availableGeometry().height()
    d.w.setCurrentIndex(0)
    d.km.setText("5000")
    d.liter.setText("10")
    d._rechnen("liter")
    d.preis.setText("1,5")
    d._rechnen("preis")
    assert d.speichern() is None
    d.close()


def test_ki_sortiert_nur_offenes(fenster, monkeypatch):
    import time
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QMessageBox
    from app import ki
    monkeypatch.setattr(QMessageBox, "information", lambda *a: None)
    monkeypatch.setattr(ki, "aktiv", lambda: True)
    gefragt = []

    def antwort(texte, kats, art):
        gefragt.extend(texte)
        time.sleep(0.05)
        return [dict(nr=i, name="MUSTERLADEN" if "MUSTERLADEN" in t else "Pizzeria", kategorie="Freizeit") for i, t in enumerate(texte, 1)]
    monkeypatch.setattr(ki, "umsaetze_sortieren", antwort)
    db = fenster.db
    k = db.save("konten", dict(name="Giro"))
    u = [dict(datum="2026-05-02", betrag=-500, text="K1 4711 MUSTERLADEN 4020", id="a"), dict(datum="2026-05-03", betrag=-700, text="Pizzeria Test", id="b"), dict(datum="2026-05-04", betrag=-900, text="Unbekannt Eins", id="c")]
    d = DG.BankDialog(fenster, dict(bank="Kontoauszug", umsaetze=u, saldo=None, ausgelassen=[]))
    d.konto.setCurrentIndex(d.konto.findData(k))
    d._fuellen()
    hand = d.zeilen[2][2]
    hand.setCurrentIndex(hand.findText("Reisen"))                  # von Hand gewählt, während die KI noch arbeitet
    ende = time.time() + 5
    while time.time() < ende and not d.zeilen[0][0].get("ki"):
        QApplication.processEvents()
        time.sleep(0.01)
    assert len(gefragt) == 2                                       # die Pizzeria kennt Monetly selbst
    assert d.t.item(0, 1).text() == "Musterladen" and d.zeilen[0][2].currentText() == "Freizeit" and "KI" in d.t.item(0, 5).text()
    assert d.zeilen[1][2].currentText() == "Essen gehen" and hand.currentText() == "Reisen"
    d.t.item(1, 0).setCheckState(Qt.Unchecked)
    d.done(1)
    assert d.speichern() is None
    b = db.one("SELECT * FROM buchungen WHERE bank_id LIKE '%:a'")
    assert b["text"] == "Musterladen" and "4711" in b["notiz"] and db.wert("SELECT COUNT(*) FROM buchungen") == 2


def test_auszug_im_handy_ordner(fenster, tmp_path, monkeypatch):
    import os
    import time
    from app import handy
    o = tmp_path / "cloud"
    o.mkdir()
    for n, t in (("auszug.csv", "Datum;Text;Betrag\n02.05.2026;Laden;-5,00\n"), ("liste.csv", "a;b\n")):
        (o / n).write_text(t)
        os.utime(o / n, (time.time() - 60,) * 2)
    fenster.config.set("handy_ordner", str(o))
    assert len(handy.auszuege(fenster.config)) == 2 and handy.neue(fenster.config) == []
    fenster.go("uebersicht")
    monkeypatch.setattr("app.main_window.fragen", lambda *a: True)
    fenster.go(("auszug", str(o / "liste.csv")))                  # kein Kontoauszug: ausblenden, Datei bleibt
    assert (o / "liste.csv").exists() and [f.name for f in handy.auszuege(fenster.config)] == ["auszug.csv"]
    monkeypatch.setattr(fenster, "dialog", lambda d: True)
    fenster.go(("auszug", str(o / "auszug.csv")))
    assert (o / "Erledigt" / "auszug.csv").exists() and handy.auszuege(fenster.config) == []
