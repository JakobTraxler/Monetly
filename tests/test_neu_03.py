"""Version 0.3: Monatsplan, Seitenleiste, Datenordner, Vorschau, Fahrzeugwert und Eingabetabelle. Alle Zahlen sind erfunden."""
import sqlite3

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from app import rechnen as R
from app import umzug


def kat(db, n, a="ausgabe"):
    return db.wert("SELECT id FROM kategorien WHERE name=? AND art=?", (n, a))


def fix(db, name, betrag, art="ausgabe", k=None, **x):
    w = dict(name=name, art=art, betrag=betrag, naechste="2026-01-05", tag=5, kategorie_id=kat(db, k, "einnahme" if art == "einnahme" else "ausgabe") if k else None)
    return db.save("fixkosten", dict(w, **x))


# ---------------------------------------------------------------- Monatsplan
def test_monatsplan(db, auto):
    fix(db, "Gehalt", 200000, "einnahme", "Gehalt")
    fix(db, "Miete", 80000, k="Wohnen", anteil=40000)                      # es zählt der eigene Anteil
    fix(db, "Kfz-Versicherung", 60000, k="Versicherung", rhythmus=12, fahrzeug_id=auto)
    fix(db, "Pausiert", 99900, k="Wohnen", pause=1)
    fix(db, "Handy", 1500, k="Handy & Internet")
    fix(db, "ETF", 30000, "sparen")
    db.save("kategorien", dict(budget=25000), kat(db, "Lebensmittel"))
    db.save("kategorien", dict(budget=2000), kat(db, "Handy & Internet"))  # davon stecken 15 € schon in den Fixkosten
    p = R.monatsplan(db, "2026-06-01")
    assert (p["einnahme"], p["fix"], p["budget"], p["sparen"]) == (200000, 40000 + 5000 + 1500, 25500, 30000)
    assert p["rest"] == 200000 - 46500 - 25500 - 30000 == sum(e["monat"] for e in p["einnahmen"]) - sum(x["monat"] for x in p["posten"])
    g = R.plan_gruppen(p)
    assert g[0][0] == "Wohnen" and g[-1][0] == "Sparen" and dict((n, c) for n, _f, c in g)["Fahrzeuge"] == 5000
    assert sum(c for *_x, c in g) + p["rest"] == p["einnahme"]


def test_monatsplan_nimmt_letztes_normales_gehalt(db):
    for d, b, s in (("2026-04-30", 210000, 0), ("2026-05-31", 220000, 0), ("2026-06-30", 480000, 1)):
        db.save("buchungen", dict(art="einnahme", datum=d, betrag=b, sonder=s, text="Gehalt", kategorie_id=kat(db, "Gehalt", "einnahme")))
    p = R.monatsplan(db)
    assert p["einnahme"] == 220000 and "31.05.2026" in p["einnahmen"][0]["name"]
    fix(db, "Gehalt", 200000, "einnahme", "Gehalt")
    p = R.monatsplan(db)
    assert p["einnahme"] == 200000                                         # das laufende Gehalt geht vor, der Unterschied wird gemeldet
    assert any("2.200,00" in t for _f, t, _z in R.plan_hinweise(db, p, "2026-07-02"))
    assert not any("2.200,00" in t for _f, t, _z in R.plan_hinweise(db, p, "2027-07-02"))


def test_plan_hinweise(db):
    fix(db, "Gehalt", 100000, "einnahme", "Gehalt")
    f = fix(db, "Musik", 1200, k="Abos & Mitgliedschaften")
    fix(db, "Film", 1000, k="Abos & Mitgliedschaften")
    fix(db, "Miete", 95000, k="Wohnen")
    fix(db, "Mitglied", 12000, k="Abos & Mitgliedschaften", rhythmus=12)
    with db.con:
        R.preis_merken(db, f, 1000, "2025-01-01")
        R.preis_merken(db, f, 1200, "2026-05-01")
    db.save("kategorien", dict(budget=10000), kat(db, "Freizeit"))
    for m in ("03", "04", "05"):
        db.save("buchungen", dict(art="ausgabe", datum=f"2026-{m}-10", betrag=15000, text="x", kategorie_id=kat(db, "Freizeit")))
    p = R.monatsplan(db)
    t = " | ".join(x[1] for x in R.plan_hinweise(db, p, "2026-06-15"))
    assert "es fehlen" in t and "Musik wurde am 01.05.2026 um 2,00" in t and "24,00" in t and "3 Abos" in t and "384,00" in t
    assert "Freizeit: im Schnitt 150,00" in t and "10,00" in t
    assert "Musik wurde" not in " ".join(x[1] for x in R.plan_hinweise(db, p, "2027-06-15"))      # nach einem Jahr keine Neuigkeit mehr


def test_plan_ausprobieren_speichert_nichts(fenster):
    db = fenster.db
    fix(db, "Gehalt", 200000, "einnahme", "Gehalt")
    a, b = fix(db, "Miete", 60000, k="Wohnen"), fix(db, "Abo", 1000, k="Freizeit")
    fenster.go("plan")
    s = fenster.seiten["plan"]
    assert s.t.item(0, 0).text() == "Miete" and s.wenn.isHidden()
    s.t.item(1, 0).setCheckState(Qt.Unchecked)
    assert "10,00" in s.l_wenn.text() and "120,00" in s.l_wenn.text() and "mehr" in s.l_wenn.text() and "1.400,00" in s.k[4].w.text()
    s.t.item(0, 3).setText("650")
    assert s.probe == {f"x{b}": 0, f"x{a}": 65000} and "40,00" in s.l_wenn.text() and "weniger" in s.l_wenn.text()
    s.t.item(0, 3).setText("Unsinn")
    assert f"x{a}" not in s.probe and "600,00" in s.t.item(0, 3).text()
    s._zurueck()
    assert not s.probe and s.wenn.isHidden() and db.wert("SELECT betrag FROM fixkosten WHERE id=?", (b,)) == 1000


# ---------------------------------------------------------------- Seitenleiste
def test_seitenleiste_bearbeiten(fenster):
    from app import leiste
    def sichtbar():
        return [k for k, z in fenster.zeilen.items() if not fenster.nav.item(z).isHidden()]

    def warten():
        for _ in range(4):
            QApplication.processEvents()
    fenster.leiste_bearbeiten()
    b = fenster.bearb
    assert fenster.nav.isHidden() and b.l.count() == len(fenster.NAV) - 1
    b.fertige.setCurrentIndex(b.fertige.findData("gehalt"))
    b._fertige(0)
    fenster._leiste_fertig()
    warten()
    assert sichtbar() == ["plan", "einkommen", "fixkosten", "sparen", "einstellungen"] and fenster.jetzt == "plan" and fenster.nur_plan()
    fenster.go("fixkosten")
    assert fenster.seiten["fixkosten"].b_faellig.isHidden()
    fenster.leiste_bearbeiten()                                            # Fahrzeuge dazunehmen und nach oben ziehen
    b = fenster.bearb
    i = next(i for i in range(b.l.count()) if b.l.item(i).data(Qt.UserRole) == "fahrzeuge")
    it = b.l.takeItem(i)
    it.setCheckState(Qt.Checked)
    b.l.insertItem(0, it)
    fenster._leiste_fertig()
    warten()
    assert sichtbar()[0] == "fahrzeuge" and leiste.ordnung(fenster.config, fenster.NAV)[-1] == "einstellungen"
    fenster._ausblenden("fahrzeuge")
    warten()
    assert "fahrzeuge" not in sichtbar()
    fenster.leiste_bearbeiten()
    fenster._leiste_zu()
    assert not fenster.nav.isHidden() and "fahrzeuge" not in sichtbar()
    fenster.seiten["einstellungen"]._nav_standard()
    warten()
    assert len(sichtbar()) == len(fenster.NAV)


def test_neuer_bereich_landet_an_seinem_platz():
    from app import leiste
    nav = [("a", "", ""), ("neu", "", ""), ("b", "", ""), ("einstellungen", "", "")]
    assert leiste.ordnung({"nav_reihe": ["b", "a", "weg"]}, nav) == ["b", "a", "neu", "einstellungen"]


def test_nur_planen_bucht_nichts_und_laesst_sich_beenden(fenster, monkeypatch):
    db = fenster.db
    f = fix(db, "Abo", 1000, k="Freizeit", auto=1)
    fenster.config.set("nur_plan", True)
    fenster._automatisch()
    assert db.wert("SELECT COUNT(*) FROM buchungen") == 0 and len(R.faellige(db)) > 5
    fenster.go("uebersicht")
    assert not any("fällig" in t for _f, t, _z in R.hinweise(db, termine=False))
    fenster.go("fixkosten")
    monkeypatch.setattr("app.main_window.fragen", lambda *a: True)
    fenster.leiste_bearbeiten()
    fenster.bearb.nur.setChecked(False)
    fenster._leiste_fertig()
    assert not R.faellige(db) and db.wert("SELECT COUNT(*) FROM buchungen") == 0 and db.wert("SELECT betrag FROM fixkosten WHERE id=?", (f,)) == 1000


def test_startfrage_nur_beim_ersten_mal(fenster, monkeypatch):
    from app import leiste
    gefragt = []

    def ja(d):
        gefragt.append(1)
        d.wahl = "fahrzeuge"
        return 1
    monkeypatch.setattr(leiste.StartDialog, "exec", ja)
    fenster._willkommen()
    fenster._willkommen()
    assert len(gefragt) == 1 and fenster.config.get("nav_aus") and "fahrzeuge" not in fenster.config.get("nav_aus")
    fenster.config.set("auswahl_gefragt", None)
    fenster.db.save("konten", dict(name="Giro"))
    fenster._willkommen()                                                  # wer schon Daten hat, wird nie gefragt
    assert len(gefragt) == 1


# ---------------------------------------------------------------- Datenordner
def test_datenordner_wechseln(fenster, tmp_path, monkeypatch):
    monkeypatch.setattr(QMessageBox, "information", lambda *a: None)
    warnung = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: warnung.append(a[2]))
    monkeypatch.setattr("app.einstellungen.fragen", lambda *a: True)
    db, alt = fenster.db, fenster.db.data_dir
    f = db.save("fahrzeuge", dict(name="Testauto"))
    beleg = tmp_path / "beleg.txt"
    beleg.write_text("Beispiel")
    db.datei_hinzufuegen(beleg, fahrzeug_id=f)
    s = fenster.seiten["einstellungen"]
    neu = tmp_path / "platte"
    neu.mkdir()
    (neu / "fremd.txt").write_text("gehört jemand anderem")
    assert s.daten_nach(neu) and db.data_dir == neu / "Monetly-Daten" and (neu / "fremd.txt").exists()
    QApplication.processEvents()
    r = db.one("SELECT * FROM dateien")
    assert db.wert("SELECT name FROM fahrzeuge") == "Testauto" and db.datei_pfad(r).read_text() == "Beispiel" and str(neu) in str(db.datei_pfad(r))
    assert (alt / "daten.db").exists() and fenster.config.get("data_dir") == str(neu / "Monetly-Daten") and fenster.backup.has_data()
    db.save("fahrzeuge", dict(name="Zweites"))
    s = fenster.seiten["einstellungen"]
    assert s.daten_nach(alt) and db.wert("SELECT COUNT(*) FROM fahrzeuge") == 1        # vorhandene Daten öffnen, nichts überschreiben
    QApplication.processEvents()
    s = fenster.seiten["einstellungen"]
    for falsch in (alt, alt / "dateien", fenster.backup.dir):
        assert not s.daten_nach(falsch)
    kaputt = tmp_path / "kaputt"
    kaputt.mkdir()
    (kaputt / "daten.db").write_text("das ist keine Datenbank, sondern nur Text")
    assert not s.daten_nach(kaputt) and len(warnung) == 4 and db.data_dir == alt and db.wert("SELECT COUNT(*) FROM fahrzeuge") == 1


def test_halbe_kopie_wird_entfernt(db, tmp_path, monkeypatch):
    db.save("konten", dict(name="Giro"))
    (db.data_dir / "dateien" / "a.txt").write_text("x")
    ziel = tmp_path / "neu"

    def voll(*a, **k):
        raise OSError("Datenträger voll")
    monkeypatch.setattr(umzug.shutil, "copytree", voll)
    with pytest.raises(umzug.UmzugFehler):
        umzug.kopieren(db, ziel)
    assert not ziel.exists() and db.wert("SELECT COUNT(*) FROM konten") == 1 and umzug.in_wolke("C:/Users/x/OneDrive/Geld") and not umzug.in_wolke("D:/Geld")


def test_fehlender_datenordner_faengt_nicht_leer_an(fenster, tmp_path):
    c = fenster.config
    c.set("data_dir", str(tmp_path / "gibtsnicht"))
    assert not umzug.fehlt(c)                                              # allererster Start
    c.set("daten_ort", str(tmp_path / "gibtsnicht"))
    assert umzug.fehlt(c)


def test_schritt_4_behaelt_fahrzeuge(tmp_path):
    from app.core import MIGRATIONEN, Database
    d = Database(tmp_path / "x")
    d.save("fahrzeuge", dict(name="Altes Auto", kennzeichen="X-1"))
    d.close()
    con = sqlite3.connect(tmp_path / "x" / "daten.db")                     # auf den Stand von 0.2 zurückbauen
    for s in ("fin", "lack", "baujahr", "motor", "kauf_datum", "kauf_preis", "kauf_km", "verkauf_datum", "verkauf_preis", "im_vermoegen"):
        con.execute(f"ALTER TABLE fahrzeuge DROP COLUMN {s}")
    con.execute("DROP TABLE fahrzeug_werte")
    con.execute("DROP TABLE karten_rabatte")
    con.execute("DROP TABLE tankkarten")
    con.execute("PRAGMA user_version=3")
    con.commit()
    con.close()
    d = Database(tmp_path / "x")
    r = d.one("SELECT * FROM fahrzeuge")
    assert r["name"] == "Altes Auto" and r["kennzeichen"] == "X-1" and r["im_vermoegen"] == 0 and d.wert("PRAGMA user_version") == len(MIGRATIONEN)
    assert (tmp_path / "x" / "daten.db.vor-schritt-4").exists()
    d.close()


# ---------------------------------------------------------------- Fahrzeugwert
def test_wertverlust(db, auto, tanke):
    assert R.wertverlust(db, auto)["verlust"] is None
    db.save("buchungen", dict(art="ausgabe", datum="2024-01-01", betrag=1000000, text="Kauf", kategorie_id=kat(db, "Fahrzeug: Kauf"), fahrzeug_id=auto, einmalig=1))
    db.run("INSERT INTO fahrzeug_werte VALUES(?,?,?)", (auto, "2026-01-01", 700000))
    r = R.wertverlust(db, auto)
    assert (r["kauf"], r["quelle"], r["verlust"]) == (1000000, "buchung", 300000) and abs(r["jahr"] - 150000) < 200 and r["je_km"] is None
    tanke("2026-01-02", 60000, 40)
    db.save("fahrzeuge", dict(kauf_km=30000, kauf_preis=1100000, kauf_datum="2024-01-01"), auto)
    r = R.wertverlust(db, auto)
    assert r["kauf"] == 1100000 and r["je_km"] == pytest.approx(4000 / 30000)
    assert R.vermoegen(db)["gesamt"] == 0
    db.save("fahrzeuge", dict(im_vermoegen=1), auto)
    assert R.vermoegen(db)["gesamt"] == 700000 and R.verlauf(db, "2025-12-01", "2026-02-01")["gesamt"][-1] == 700000
    db.save("fahrzeuge", dict(verkauf_preis=650000, verkauf_datum="2026-03-01", archiv=1), auto)
    r = R.wertverlust(db, auto)
    assert r["verkauft"] and r["verlust"] == 450000 and R.vermoegen(db)["gesamt"] == 0
    assert R.aus_vergleich([790000, 850000, 820000]) == 820000 and R.aus_vergleich([800000, 900000], 10) == 765000


def test_fahrzeugdaten_und_wert_eingeben(fenster, auto_id):
    from app import dialoge as D
    from app import dialoge_fahrzeug as DF
    db = fenster.db
    d = D.FahrzeugDialog(fenster, db, auto_id)
    d.fin.setText("TESTFIN0000000001")
    d.kauf_p.setText("8.000")
    d.kauf_km.setText("90000")
    d.kauf_b.setChecked(True)
    assert d.speichern() is None
    r = db.one("SELECT * FROM fahrzeuge")
    assert r["fin"] == "TESTFIN0000000001" and r["kauf_preis"] is None and R.kaufpreis(db, auto_id) == (800000, "buchung")      # nur einmal gespeichert
    d = D.FahrzeugDialog(fenster, db, auto_id)
    assert d.kauf_b.isHidden() and "8.000" in d.kauf_p.placeholderText()
    d.archiv.setChecked(True)
    assert d.speichern() is None and R.kaufpreis(db, auto_id)[0] == 800000 and db.wert("SELECT COUNT(*) FROM buchungen") == 1
    db.save("fahrzeuge", dict(archiv=0), auto_id)
    d = DF.WertDialog(fenster, db, auto_id)
    d.preise.setText("7.900; 8.500; 8.200")
    d.ab.setValue(5)
    d._nehmen()
    d.verm.setChecked(True)
    assert d.speichern() is None and R.fahrzeug_wert(db, auto_id)[0] == 780000
    fenster.go(("fahrzeuge", auto_id))
    s = fenster.seiten["fahrzeuge"]
    assert "7.800,00" in s.l_wert.text() and "200,00" in s.l_wert.text() and "TESTFIN" in s.felder.text()
    fenster.go("vermoegen")
    v = fenster.seiten["vermoegen"]
    assert v.l.rowCount() == 1 and "7.800,00" in v.k[0].w.text()
    v._linie(f"f{auto_id}", False)
    assert v.l.auswahl() == [v.AUTO + auto_id]


def test_service_mappe_zeigt_fin_nur_auf_wunsch(fenster, auto_id, tmp_path):
    from PySide6.QtPdf import QPdfDocument
    from app.servicemappe import erzeugen
    fenster.db.save("fahrzeuge", dict(fin="TESTFIN42", baujahr="2015", kauf_preis=123400), auto_id)

    def text(**k):
        erzeugen(fenster.db, auto_id, tmp_path / "m.pdf", "#157D83", **k)
        d = QPdfDocument()
        d.load(str(tmp_path / "m.pdf"))
        return "".join(d.getAllText(i).text() for i in range(d.pageCount()))
    a, b = text(), text(fin=True, kaufpreis=True)
    assert "2015" in a and "TESTFIN42" not in a and "1.234" not in a and "TESTFIN42" in b and "1.234" in b


# ---------------------------------------------------------------- Eingabetabelle
@pytest.fixture
def tabelle(fenster):
    from app.tabelle import Tabelle
    t = Tabelle([("Name", 100), ("Preis", 100), ("Rest", 100)], [], fest=(2,))
    t.resize(400, 300)
    t.show()
    t.activateWindow()
    t.setFocus()
    QApplication.processEvents()
    yield t
    t.close()


def tippen(t, *tasten):
    for x in tasten:
        for y in x if isinstance(x, str) else [x]:                         # Taste für Taste an das Feld, das gerade dran ist
            w = QApplication.focusWidget() or t
            QTest.keyClicks(w, y) if isinstance(y, str) else QTest.keyClick(w, *(y if isinstance(y, tuple) else (y,)))
            QApplication.processEvents()


def test_tabelle_wie_excel(tabelle):
    t = tabelle
    tippen(t, "Filter", Qt.Key_Tab, "12,50", Qt.Key_Return)                 # Enter nach Tab: nächste Zeile, erste Spalte
    assert t.werte() == [["Filter", "12,50", ""]] and (t.currentRow(), t.currentColumn()) == (1, 0) and t.rowCount() == 2
    tippen(t, "Kerze", Qt.Key_Right, "9", Qt.Key_Up)                        # Pfeile übernehmen beim Lostippen und springen
    assert t.werte()[1] == ["Kerze", "9", ""] and (t.currentRow(), t.currentColumn()) == (0, 1)
    tippen(t, "7")                                                         # lostippen überschreibt
    tippen(t, Qt.Key_Escape)                                               # Esc verwirft
    assert t.item(0, 1).text() == "12,50" and t.isVisible()
    tippen(t, Qt.Key_F2, Qt.Key_Left, "0", Qt.Key_Return)                   # F2: der Pfeil bewegt den Cursor im Text
    assert t.item(0, 1).text() == "12,500" and t.currentRow() == 1
    tippen(t, (Qt.Key_Return, Qt.ShiftModifier))
    assert t.currentRow() == 0
    tippen(t, Qt.Key_Delete)
    assert t.item(0, 1).text() == ""
    tippen(t, Qt.Key_Tab)                                                  # gesperrte Spalte wird übersprungen
    assert (t.currentRow(), t.currentColumn()) == (1, 0)
    tippen(t, (Qt.Key_Tab, Qt.ShiftModifier))
    assert (t.currentRow(), t.currentColumn()) == (0, 1)


def test_tabelle_kopieren_einfuegen_loeschen(tabelle):
    t, gemeldet = tabelle, []
    t.itemChanged.connect(lambda _: gemeldet.append(1))
    QApplication.clipboard().setText("Öl\t41,00\tegal\r\nFilter\t12,50\tegal\r\n")
    t.einfuegen()
    assert t.werte() == [["Öl", "41,00", ""], ["Filter", "12,50", ""]] and t.rowCount() == 3 and len(gemeldet) == 1
    t.setCurrentCell(0, 0)
    t.kopieren()
    assert QApplication.clipboard().text() == "Öl"
    t.zeile_neu()
    assert t.zeile(0) == ["", "", ""] and t.rowCount() == 4
    t.zeilen_weg()
    t._auf(0, 1)
    tippen(t, (Qt.Key_Minus, Qt.ControlModifier))
    assert t.werte() == [["Filter", "12,50", ""]]


def test_strg_minus_loescht_immer_nur_eine_zeile(tabelle):
    t = tabelle
    t.setzen([["a"], ["b"], ["c"], ["d"]])
    for rest in (["b", "c", "d"], ["c", "d"]):
        tippen(t, (Qt.Key_Minus, Qt.ControlModifier))                      # Strg bleibt gedrückt
        assert [z[0] for z in t.werte()] == rest and len(t.selectedIndexes()) == 1
    tippen(t, (Qt.Key_Return, Qt.ShiftModifier), Qt.Key_Down, (Qt.Key_Tab, Qt.ShiftModifier))
    assert len(t.selectedIndexes()) == 1


def test_enter_in_teileliste_speichert_nicht_das_fenster(fenster, auto_id):
    from app import dialoge_fahrzeug as DF
    d = DF.ReparaturDialog(fenster, fenster.db, auto_id)
    d.show()
    d.activateWindow()
    d.t.setFocus()
    d.t.setCurrentCell(0, 0)
    tippen(d.t, "Bremsbelag", Qt.Key_Tab, "2", Qt.Key_Tab, "49,90", Qt.Key_Return, Qt.Key_Return, "Scheibe", Qt.Key_Escape)
    assert d.isVisible() and d.t.werte() == [["Bremsbelag", "2", "49,90", "", "", "", ""]] and "49,90" in d.summe.text()
    d.close()


# ---------------------------------------------------------------- Gehaltsliste
def test_gehaltsliste(fenster, monkeypatch):
    from app import dialoge_geld as DG
    db = fenster.db
    k = kat(db, "Gehalt", "einnahme")
    a = db.save("buchungen", dict(art="einnahme", datum="2026-01-31", betrag=200000, brutto=280000, text="Lohn", kategorie_id=k, stichworte="bleibt"))
    b = db.save("buchungen", dict(art="einnahme", datum="2026-02-28", betrag=201000, text="Gehalt", kategorie_id=k))
    d = DG.GehaltDialog(fenster, db)
    assert d.t.item(0, 3).text().startswith("800,00") and d.t.item(0, 4).text() == "28,6 %"
    d.t.setCurrentCell(2, 0)
    QApplication.clipboard().setText("31.03.2026\t3.000,00 €\t2.100,00 €\t900,00 €\t30%\tErhöhung\n30.06.2026\t€ 5.800,00\t€ 4.500,00\t\t\tUrlaubsgeld\tx")
    d.t.einfuegen()
    d.t.item(1, 1).setText("2.810")
    d.t.setCurrentCell(0, 0)
    d.t.zeile_neu()                                                        # verschiebt die Zeilen, die Zuordnung muss halten
    assert d.speichern() is None
    r = db.all("SELECT * FROM buchungen ORDER BY datum")
    assert [(x["datum"], x["brutto"], x["betrag"], x["sonder"]) for x in r] == [("2026-01-31", 280000, 200000, 0), ("2026-02-28", 281000, 201000, 0), ("2026-03-31", 300000, 210000, 0),
                                                                                ("2026-06-30", 580000, 450000, 1)]
    assert r[0]["id"] == a and r[0]["text"] == "Lohn" and r[0]["stichworte"] == "bleibt" and r[1]["id"] == b and r[2]["notiz"] == "Erhöhung"
    d = DG.GehaltDialog(fenster, db)
    d.t.item(0, 0).setText("Quatsch")
    assert "kein Datum" in d.speichern() and db.wert("SELECT COUNT(*) FROM buchungen") == 4
    antwort = [False, True]
    monkeypatch.setattr(DG, "fragen", lambda *x: antwort.pop(0))
    d = DG.GehaltDialog(fenster, db)
    d.t.setCurrentCell(1, 0)
    d.t.zeilen_weg()
    assert d.speichern() and db.wert("SELECT COUNT(*) FROM buchungen") == 4     # erst nach Rückfrage
    assert d.speichern() is None and not db.one("SELECT 1 FROM buchungen WHERE id=?", (b,))


# ---------------------------------------------------------------- Vorschau
def test_vorschau(fenster, auto_id, tmp_path):
    from PySide6.QtGui import QImage, QPainter, QPdfWriter
    from app.ansicht import Ansicht, AnsichtDialog
    bild = QImage(400, 200, QImage.Format_RGB32)
    bild.fill(Qt.red)
    bild.save(str(tmp_path / "foto.png"))
    w = QPdfWriter(str(tmp_path / "rechnung.pdf"))
    p = QPainter(w)
    p.drawText(100, 100, "Erste Seite")
    w.newPage()
    p.drawText(100, 100, "Zweite Seite")
    p.end()
    (tmp_path / "notiz.txt").write_bytes("Ölwechsel".encode("cp1252"))
    (tmp_path / "liste.xlsx").write_bytes(b"x" * 3000)
    (tmp_path / "kaputt.pdf").write_text("kein PDF")
    a = Ansicht()
    a.resize(600, 500)
    a.show()
    a.zeigen(tmp_path / "foto.png")
    assert a.s.currentWidget() is a.bild
    a.zoom(2)
    a.drehen()
    assert a.bild.scene().sceneRect().width() == 200 and (tmp_path / "foto.png").exists() and QImage(str(tmp_path / "foto.png")).width() == 400
    a.zeigen(tmp_path / "rechnung.pdf")
    assert a.s.currentWidget() is a.pdf and a.doc.pageCount() == 2
    a.zoom(1.25)
    a.zeigen(tmp_path / "notiz.txt")
    assert a.text.toPlainText() == "Ölwechsel" and a.puffer is None
    for n in ("liste.xlsx", "kaputt.pdf"):
        a.zeigen(tmp_path / n)
        assert a.s.currentWidget() is a.leer and "keine Vorschau" in a.leer.text()
    a.zeigen(tmp_path / "weg.png")
    assert a.s.currentWidget() is a.leer
    a.close()
    db = fenster.db
    r = db.save("reparaturen", dict(fahrzeug_id=auto_id, name="Service"))
    db.datei_hinzufuegen(tmp_path / "rechnung.pdf", reparatur_id=r)
    db.datei_hinzufuegen(tmp_path / "foto.png", fahrzeug_id=auto_id)
    fenster.go("dokumente")
    s = fenster.seiten["dokumente"]
    s.l.selectRow(0)
    assert s.a.pfad is not None
    fenster.go(("fahrzeuge", auto_id))
    f = fenster.seiten["fahrzeuge"]
    assert f.l_dat.count() == 2 and f.dchips["tanken"].isHidden()
    f._dfiltern("rep")
    assert f.l_dat.count() == 1 and "Service" in f.l_dat.item(0).text()
    d = AnsichtDialog(fenster, [("a", tmp_path / "foto.png"), ("b", tmp_path / "rechnung.pdf")])
    d.show()
    d.activateWindow()
    QApplication.processEvents()
    QTest.keyClick(d, Qt.Key_Right)
    assert d.i == 1 and "2 von 2" in d.wo.text() and d.a.s.currentWidget() is d.a.pdf
    d.blaettern(1)
    assert d.i == 1
    d.close()
