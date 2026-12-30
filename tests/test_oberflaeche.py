"""Fenster wirklich bedienen: ausfüllen, speichern, wieder öffnen."""
from app import dialoge as D


def test_seiten_leer_und_alle_jahre(fenster):
    for k in fenster.seiten:
        fenster.go(k)
    fenster.jahr_wahl.setCurrentIndex(0)
    for k in fenster.seiten:
        fenster.go(k)


def test_reparatur_mit_service_und_foto(fenster, auto_id, tmp_path):
    from PySide6.QtGui import QColor, QImage
    bild = QImage(3000, 1500, QImage.Format_RGB32)
    bild.fill(QColor("red"))
    bild.save(str(tmp_path / "rep.png"))
    db = fenster.db
    d = D.BuchungDialog(fenster, db, "ausgabe", vorgabe=dict(art="ausgabe", fahrzeug_id=auto_id), service=True)
    assert d.speichern()                                     # ohne Betrag nicht
    d.betrag.setText("60")
    d.text.setText("Ölservice")
    d.km.setText("54.000")
    d.iv_km.setText("15.000")
    d.dateien.dazu([str(tmp_path / "rep.png")])
    assert d.speichern() is None
    s = db.one("SELECT * FROM service")
    assert (s["arbeit"], s["km"], s["intervall_km"], s["buchung_id"]) == ("Ölservice", 54000, 15000, d.id_)
    p = db.datei_pfad(db.one("SELECT * FROM dateien"))
    assert p.suffix == ".jpg" and QImage(str(p)).width() == 2000 and (tmp_path / "rep.png").exists()
    e = D.BuchungDialog(fenster, db, id_=d.id_)
    assert e.svc.isChecked() and e.iv_km.ganz() == 15000
    e.svc.setChecked(False)
    assert e.speichern() is None and db.wert("SELECT COUNT(*) FROM service") == 0
    fenster.go(("fahrzeuge", auto_id))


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
    d = D.FixDialog(fenster, db)
    d.name.setText("Gehalt")
    d.art.setCurrentIndex(1)
    d.betrag.setText("2.000")
    assert d.speichern() is None
    f = D.FaelligDialog(fenster, db)
    assert len(f.zeilen) == 1 and f.speichern() is None
    assert db.one("SELECT art, betrag FROM buchungen")["betrag"] == 200000
    w = D.WertDialog(fenster, db, "aktie")
    w.name.setText("Test AG")
    w.menge.setText("12,5")
    w.hand.setText("20")
    w._von_hand()
    assert w.speichern() is None
    k = D.KontoDialog(fenster, db)
    k.name.setText("Giro")
    k.start.setText("100")
    assert k.speichern() is None
    fenster.go("vermoegen")
    fenster.geaendert()
    assert fenster.seiten["vermoegen"].k[0].w.text() == "350,00 €"
    assert D.WertDialog(fenster, db, id_=1).menge.text() == "12,5"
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
