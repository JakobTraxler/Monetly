"""Fenster wirklich bedienen: ausfüllen, speichern, wieder öffnen."""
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
