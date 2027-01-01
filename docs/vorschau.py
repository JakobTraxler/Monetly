"""Erzeugt Bildschirmfotos mit ERFUNDENEN Daten: python docs/vorschau.py [Zielordner]"""
import math
import os
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["MONETLY_HOME"] = tempfile.mkdtemp()


def demo(db):
    """Zwei erfundene Fahrzeuge und ein Jahr erfundener Buchungen."""
    k = lambda n, a="ausgabe": db.wert("SELECT id FROM kategorien WHERE name=? AND art=?", (n, a))  # noqa: E731
    giro = db.save("konten", dict(name="Girokonto", start=180000, symbol="bank", farbe="#2563eb"))
    spar = db.save("konten", dict(name="Sparkonto", start=420000, symbol="sparschwein", farbe="#7c3aed"))
    ziel = db.save("sparziele", dict(name="Notgroschen", ziel=1000000, start=420000, symbol="schild", farbe="#7c3aed"))
    db.save("sparziele", dict(name="Urlaub Norwegen", ziel=180000, start=65000, bis="2027-07-01", symbol="flugzeug", farbe="#0284c7"))
    a = db.save("fahrzeuge", dict(name="Kombi", art="Auto", symbol="auto", farbe="#2563eb", tank=55, kennzeichen="L-123 AB", felder='[["Ölsorte","5W-30"]]'))
    m = db.save("fahrzeuge", dict(name="Motorrad", art="Motorrad", symbol="motorrad", farbe="#dc2626", tank=17, kennzeichen="L-45 XY"))
    for f, km, s, l_ in ((a, 88000, 780, 42), (m, 21400, 260, 13.2)):
        for i in range(12 if f == a else 6):
            d = date(2026, 1, 8) + timedelta(days=(29 if f == a else 21) * i + (0 if f == a else 90))
            li, p = round(l_ + (i * 7 % 5) - 2, 2), 1.52 + (i * 5 % 7) / 40
            db.tankung_speichern(dict(fahrzeug_id=f, datum=d.isoformat(), km=km + i * s + (i * 13 % 7) * 9, ml=round(li * 1000), preis=round(p * 1000),
                                      betrag=round(li * p * 100), betreiber=["Turmöl", "OMV", "Eni"][i % 3], ort=["Linz", "Haslach", "Wels"][i % 3], land="AT", konto_id=giro))
    eigen, firma = db.save("tankkarten", dict(name="Tankkarte", symbol="zapfsaeule", farbe="#b45309")), db.save("tankkarten", dict(name="Firmenkarte", firma=1, symbol="zapfsaeule", farbe="#0891b2"))
    db.save("karten_rabatte", dict(karte_id=eigen, je_liter=30, marke="Turmöl"))
    for d, km, li, p, rab, karte in (("2026-12-04", None, 20, 1.6, 0, firma), ("2026-12-13", 97500, 41.2, 1.599, 124, eigen)):
        db.tankung_speichern(dict(fahrzeug_id=a, datum=d, km=km, ml=round(li * 1000), preis=round(p * 1000), betrag=round(li * p * 100) - rab, rabatt=rab or None, karte_id=karte,
                                  betreiber="Turmöl", ort="Linz", land="AT"))
    for mo in range(1, 13):
        def b(t, c, kat, art="ausgabe", tag=1, **x):
            db.save("buchungen", dict(art=art, datum=f"2026-{mo:02d}-{tag:02d}", betrag=c, text=t, kategorie_id=k(kat, art) if kat else None, konto_id=giro, **x))
        b("Gehalt", 236000 if mo < 7 else 247500, "Gehalt", "einnahme", 15)
        if mo in (6, 11):
            b("Sonderzahlung", 220000, "Sonderzahlung", "einnahme", 28)
        b("Miete", 82000, "Wohnen", anteil=41000)
        b("Handy", 1290, "Handy & Internet", tag=5)
        b("Wocheneinkäufe", 21000 + mo * 731 % 6000, "Lebensmittel", tag=20)
        b("Essen gehen", 5200 + mo * 917 % 4000, "Essen gehen", tag=22)
        b("Sparrate", 40000, None, "sparen", 16, ziel_konto_id=spar, sparziel_id=ziel)
    from app import rechnen as R
    from app import sprit
    def rep(fz, name, art, d, km, preis, teile, **x):
        r = db.save("reparaturen", dict(fahrzeug_id=fz, name=name, art=art, datum=d, km=km, **x))
        for t in teile:
            db.save("teile", dict(reparatur_id=r, **t))
        if preis:
            db.save("buchungen", dict(art="ausgabe", datum=d, betrag=preis, text=name, kategorie_id=k("Fahrzeug: Wartung" if art == "service" else "Fahrzeug: Reparatur"), fahrzeug_id=fz, km=km,
                                      konto_id=giro, reparatur_id=r))
        return r
    rep(a, "Bremsen vorne", "reparatur", "2026-09-12", 94300, 18900, [dict(name="Bremsscheiben", menge="2", preis=9800, nummer="BS 1234", haendler="Teile Muster", intervall_km=60000),
                                                                      dict(name="Bremsbeläge", menge="1 Satz", preis=4200, haendler="Teile Muster", intervall_km=30000)])
    rep(a, "Ölservice", "service", "2025-12-20", 81500, 8900, [dict(name="Motoröl 5W-30", menge="4,5 l", preis=4100, intervall_km=15000, intervall_monate=12), dict(name="Ölfilter", menge="1", preis=1250, intervall_km=15000)])
    rep(a, "Pickerl", "service", "2026-03-04", 89600, 7500, [dict(name="Pickerl", intervall_monate=12)])
    rep(a, "Stoßdämpfer hinten", "reparatur", None, None, None, [dict(name="Stoßdämpfer", menge="2")], status="geplant")
    rep(m, "Pickerl", "service", "2026-02-10", 21400, 6000, [dict(name="Pickerl", intervall_monate=12)])
    db.save("buchungen", dict(art="ausgabe", datum="2026-04-11", betrag=6490, text="Dachträger", kategorie_id=k("Fahrzeug: Zubehör"), fahrzeug_id=a, konto_id=giro, stichworte="Urlaub Norwegen"))
    g = db.save("gruppen", dict(name="Wechselkennzeichen", wechsel=1, symbol="tauschen", farbe="#0891b2"))
    for f in (a, m):
        db.run("INSERT INTO gruppe_fahrzeuge(gruppe_id,fahrzeug_id) VALUES(?,?)", (g, f))
    db.save("buchungen", dict(art="ausgabe", datum="2026-07-01", betrag=46800, text="Kfz-Versicherung", kategorie_id=k("Versicherung"), gruppe_id=g, konto_id=giro))
    for n, c, r, e, d, kat, x in (("Miete", 82000, 1, "monat", "2027-01-01", "Wohnen", dict(anteil=41000)), ("Handy", 1290, 1, "monat", "2027-01-05", "Handy & Internet", {}),
                                  ("Kfz-Versicherung", 46800, 1, "jahr", "2027-07-01", "Versicherung", dict(gruppe_id=g)), ("Automobilclub", 9900, 1, "jahr", "2026-12-28", "Abos & Mitgliedschaften", {}),
                                  ("Zeitungsabo", 990, 2, "woche", "2027-01-08", "Abos & Mitgliedschaften", {}), ("Musik-Abo", 2099, 1, "monat", "2027-01-12", "Abos & Mitgliedschaften", dict(anteil=1399))):
        f = db.save("fixkosten", dict(name=n, betrag=c, rhythmus=r, einheit=e, naechste=d, tag=int(d[8:]), kategorie_id=k(kat), konto_id=giro, **x))
        with db.con:
            if n == "Musik-Abo":
                R.preis_merken(db, f, 1899, "2026-01-12")
                R.preis_merken(db, f, 2099, "2026-09-12")
                for p, b_ in (("Anna", 300), ("Ben", 400)):
                    db.con.execute("INSERT INTO fix_mitzahler VALUES(?,?,?)", (f, R.person(db, p), b_))
    for mo in (10, 11, 12):
        i = db.save("buchungen", dict(art="ausgabe", datum=f"2026-{mo}-12", betrag=2099, anteil=1399, text="Musik-Abo", kategorie_id=k("Abos & Mitgliedschaften"), konto_id=giro, fixkosten_id=f))
        for p, b_ in ((1, 300), (2, 400)):
            db.run("INSERT INTO mitzahler VALUES(?,?,?)", (i, p, b_))
    db.save("zahlungen", dict(person_id=1, datum="2026-11-20", betrag=600, konto_id=giro))
    db.save("fixkosten", dict(name="Gehalt", art="einnahme", betrag=247500, naechste="2027-01-15", tag=15, kategorie_id=k("Gehalt", "einnahme"), konto_id=giro))
    for d, br, ne in (("2024-09-01", 285000, 210000), ("2025-05-01", 298000, 218500), ("2026-07-01", 331000, 247500)):
        db.run("INSERT INTO grundgehalt VALUES(?,?,?,NULL)", (d, br, ne))
    with db.con:
        for z in db.all("SELECT * FROM buchungen WHERE art='einnahme'"):
            db._save("buchungen", dict(brutto=round(z["betrag"] * 1.34), sonder=int(z["text"] == "Sonderzahlung")), z["id"])
    farben = {"aktie": "#2563eb", "etf": "#7c3aed"}
    werte = {}
    for n, art, isin, m_, ein, kurs, seit, farbe in (("Muster Stahl AG", "aktie", "AT0000937503", 40, 98000, 31.2, "2026-01-15", farben["aktie"]),
                                                     ("Beispiel Welt ETF", "etf", "IE00B4L5Y983", 12.5, 121000, 109.4, "2026-01-15", farben["etf"]),
                                                     ("Beispiel Europa ETF", "etf", None, 8, 52000, 71.8, "2026-03-01", "#0891b2")):
        w = werte[n] = db.save("werte", dict(name=n, art=art, isin=isin, kuerzel=n[:3].upper() + ".XX", menge=m_, einstand=ein, kurs=kurs, waehrung="EUR", kurs_eur=kurs, seit=seit,
                                             kurs_zeit="2026-12-30T14:30", symbol="verlauf" if art == "aktie" else "diagramm", farbe=farbe))
        von, n_ = date.fromisoformat(seit), (date(2026, 12, 30) - date.fromisoformat(seit)).days
        with db.con:
            for t in range(n_ + 1):             # erfundener Kurs mit Wellen
                x = t / n_
                R.kurs_merken(db, w, round(kurs * (0.8 + 0.2 * x + 0.05 * math.sin(t / 17 + w) * (1 - x) + 0.02 * math.sin(t / 5 + w) * (1 - x)), 2), (von + timedelta(days=t)).isoformat())
    db.save("werte", dict(name="Kredit Beispiel", art="schuld", wert=150000, symbol="ausgaben", farbe="#dc2626", seit="2026-01-01"))
    for mo in range(2, 13):
        z = db.one("SELECT * FROM werte WHERE id=?", (werte["Beispiel Welt ETF"],))
        d = f"2026-{mo:02d}-05"
        db.save("buchungen", dict(art="sparen", datum=d, betrag=15000, text="Welt-ETF", konto_id=giro, wert_id=z["id"], stueck=round(150 / R.kurs_am(db, z["id"], d), 6)))
    for n, c, d, x in (("Notgroschen", 40000, "2027-01-16", dict(sparziel_id=ziel, ziel_konto_id=spar)), ("Welt-ETF", 15000, "2027-01-05", dict(wert_id=werte["Beispiel Welt ETF"])),
                       ("Urlaub", 10000, "2027-01-01", dict(ziel_konto_id=spar, auto=1))):
        db.save("fixkosten", dict(name=n, art="sparen", betrag=c, naechste=d, tag=int(d[8:]), konto_id=giro, **x))
    db.run("UPDATE konten SET seit='2026-01-01'")
    von = date(2026, 3, 9)
    sprit.speichern(db, [((von + timedelta(days=t)).isoformat(), so, "Oberösterreich", x, x - 90, x + 70) for so, basis in (("diesel", 1600), ("super95", 1540)) for t in range(296)
                         for x in [round(basis + 60 * math.sin(t / 31) + 18 * math.sin(t / 6))]])
    db.save("fahrzeuge", dict(sorte="super95"), m)
    db.save("kategorien", dict(budget=25000), k("Lebensmittel"))
    db.save("kategorien", dict(budget=9000), k("Essen gehen"))
    db.save("kategorien", dict(budget=13000), k("Sprit"))
    db.save("fahrzeuge", dict(fin="BEISPIEL000000001", lack="Blau", baujahr="2017", motor="1.6 Diesel, 85 kW", kauf_datum="2023-03-15", kauf_preis=1290000, kauf_km=52000, im_vermoegen=1), a)
    for d, w_ in (("2026-01-15", 920000), ("2026-12-15", 840000)):
        db.run("INSERT INTO fahrzeug_werte VALUES(?,?,?)", (a, d, w_))


def tankabrechnung():
    from app.tankimport import aus_text
    return aus_text("""Alle Preise netto   Kartennr. 1111222233334444 Fahrzeugnr. 1 Kennzeichen XX-123AB
Datum KM Stand Bezogen von Produkt Menge Preis Rabatt Netto MwSt Brutto
04.12.2026 TS MUSTERSTADT, TESTWEG 1 N Diesel 40,00 LTR 1,500 -0,0250 59,00 20 11,80 70,80
18.12.2026 250500 TS BEISPIELDORF, HAUPTSTR. 22 N Diesel 50,00 LTR 1,600 -0,0250 78,75 20 15,75 94,50
Gesamt 165,30""")


def main(ziel):
    from app.backup import BackupManager
    from app.core import Config, Database
    from app.main_window import MainWindow, app_vorbereiten, stil_setzen
    from app import dialoge as D
    from app import dialoge_fahrzeug as DF
    from app import dialoge_geld as DG
    from app.handy import HandyDialog
    from app.rueckblick import RueckblickDialog
    from app.widgets import SymbolDialog
    from app.leiste import StartDialog
    from app.plan import BudgetDialog
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QLabel
    ziel.mkdir(parents=True, exist_ok=True)
    app = app_vorbereiten(["Monetly"])
    c = Config()
    stil_setzen(app, c)
    db = Database(c.get("data_dir"))
    demo(db)
    w = MainWindow(c, db, BackupManager(db, c.get("backup_dir")))
    w.resize(1400, 880)
    w.statusBar().clearMessage()
    w.show()

    def foto(name, x=w):
        for _ in range(4):
            app.processEvents()
        x.grab().save(str(ziel / f"{name}.png"))
    for k in w.seiten:
        w.go(k)
        foto(k)
    w.go("vermoegen")
    v = w.seiten["vermoegen"]
    v._linie("w2", False)
    foto("vermoegen-etf")
    v._linie("w1", True)
    foto("vermoegen-vergleich")
    v._linie(None, False)
    for k, n in (("fixkosten", ("mitzahler", "kontenplan")), ("einkommen", ("regelmaessig", "grundgehalt")), ("sparen", ("ziele", "budgets"))):
        for i, t in enumerate(n, 1):
            w.go((k, i))
            foto(f"{k}-{t}")
        w.go((k, 0))
    w.go(("fahrzeuge", 1))
    for i, n in enumerate(("uebersicht", "tanken", "reparaturen", "unterlagen")):
        w.seiten["fahrzeuge"].reiter.setCurrentIndex(i)
        foto(f"fahrzeug-{n}")
    for n, d in (("tanken", D.TankDialog(w, db, 1)), ("reparatur", DF.ReparaturDialog(w, db, id_=1)), ("gemeinsam", DF.GruppeDialog(w, db, 1)), ("ausgabe", D.BuchungDialog(w, db)),
                 ("gehalt", D.BuchungDialog(w, db, id_=db.wert("SELECT MIN(id) FROM buchungen WHERE art='einnahme'"))), ("fixkosten", DG.FixDialog(w, db, 6)), ("sparrate", DG.FixDialog(w, db, art="sparen")),
                 ("faellig", DG.FaelligDialog(w, db)), ("konto", DG.KontoDialog(w, db)), ("etf", DG.WertDialog(w, db, id_=2)), ("handy", HandyDialog(w)), ("rueckblick", RueckblickDialog(w, 2026)),
                 ("symbol", SymbolDialog(w, db, "motorrad", "#dc2626")), ("tankkarte", DF.KarteDialog(w, db, 1)), ("tankkarten", DF.KartenDialog(w, db)), ("tankimport", DF.TankkartenDialog(w, tankabrechnung()))):
        d.show()
        foto(f"fenster-{n}", d)
        d.close()
    p = w.seiten["plan"]
    w.go("plan")
    p.t.item(2, 3).setText("180")
    p.t.item(6, 0).setCheckState(Qt.Unchecked)
    foto("plan-ausprobiert")
    p._zurueck()
    w.leiste_bearbeiten()
    foto("seitenleiste")
    w._leiste_zu()
    for n, d in (("gehaltsliste", DG.GehaltDialog(w, db)), ("wert", DF.WertDialog(w, db, 1)), ("fahrzeug", D.FahrzeugDialog(w, db, 1)), ("start", StartDialog(w)), ("budget", BudgetDialog(w, db))):
        d.show()
        if n == "wert":
            d.preise.setText("8.200; 8.900; 8.600")
            d.ab.setValue(5)
        foto(f"fenster-{n}", d)
        d.close()
    from app.servicemappe import erzeugen
    from app.einstellungen import KiDialog
    from app.bautest import BELEG, beispielbild
    beispielbild(Path(tempfile.gettempdir()) / "monetly-beleg.png", BELEG)
    d = D.TankDialog(w, db, 1)
    d.dateien.dazu([str(Path(tempfile.gettempdir()) / "monetly-beleg.png")])
    d.show()
    ende = time.time() + 15
    while time.time() < ende and "wird gelesen" in "".join(x.text() for x in d.findChildren(QLabel)):
        app.processEvents()
        time.sleep(0.05)
    d._uebernehmen(dict(art="beleg", datum="2026-12-12", liter=45.2, preis=36.9, betrag=1667.88, waehrung="CZK", betreiber="Benzina", ort="Vyšší Brod", land="CZ", sicher=True))
    d.kurs.k.setText("24,3120")
    foto("fenster-beleg", d)
    d.close()
    um = [dict(datum=t, betrag=b, text=x, id=str(i), **e) for i, (t, b, x, e) in enumerate((("2026-12-20", -21000 - 12 * 731 % 6000, "Beispielmarkt 4040", {}), ("2026-12-21", -1890, "Bäckerei Muster", {}),
          ("2026-12-22", -6400, "Turmöl Haslach", {}), ("2026-12-28", -9900, "Automobilclub", {}), ("2026-12-29", 1200, "Ben Beispiel", {}), ("2026-12-29", 20000, "Eigenübertrag", dict(eigen=True)),
          ("2026-12-29", 725, "Beispiel Welt ETF", dict(wert_art="dividende", isin="IE00B4L5Y983")), ("2026-12-30", -4550, "Pizzeria Muster", {}),
          ("2026-12-30", -8990, "K1 4711 MODE MUSTERMANN 4020", {})))]
    from app import ki
    echt = ki.aktiv, ki.umsaetze_sortieren      # nachgestellte Antwort, damit die Vorschau keine KI braucht
    ki.aktiv = lambda: True
    ki.umsaetze_sortieren = lambda texte, kats, art: [dict(nr=i, name="MODE MUSTERMANN", kategorie="Kleidung") for i, t in enumerate(texte, 1) if "MODE" in t]
    d = DG.BankDialog(w, dict(bank="Kontoauszug", umsaetze=um, saldo=("2026-12-30", 1312841), ausgelassen=[]))
    d.konto.setCurrentIndex(1)
    d._fuellen()
    d.show()
    ende = time.time() + 5
    while time.time() < ende and d.l_ki.text():
        app.processEvents()
        time.sleep(0.02)
    foto("fenster-kontoauszug", d)
    d.close()
    ki.aktiv, ki.umsaetze_sortieren = echt
    d = KiDialog(w)
    d.show()
    foto("fenster-ki", d)
    d.close()
    w.ki_lauf.laeuft = True                     # nachgestellt, es wird nichts geladen
    w.ki_lauf.leiste.show()
    w.ki_lauf._fortschritt("Modell wird geladen: 1,2 von 3,3 GB", 0.36)
    w.go("uebersicht")
    foto("ki-download")
    d = KiDialog(w)
    d.show()
    foto("fenster-ki-laedt", d)
    c.set("darstellung", "dunkel")
    w.aussehen()
    foto("fenster-ki-laedt-dunkel", d)
    foto("ki-download-dunkel")
    c.set("darstellung", "hell")
    w.aussehen()
    d.close()
    w.ki_lauf.laeuft = False
    w.ki_lauf.leiste.hide()
    w.go("einstellungen")
    w.seiten["einstellungen"].t.setCurrentIndex(2)
    foto("einstellungen-belege")
    beispielbild(Path(tempfile.gettempdir()) / "monetly-foto.png", ["Beispielfoto"])
    db.datei_hinzufuegen(Path(tempfile.gettempdir()) / "monetly-foto.png", reparatur_id=1)
    erzeugen(db, 1, ziel / "service-mappe.pdf", "#157D83")
    db.datei_hinzufuegen(ziel / "service-mappe.pdf", fahrzeug_id=1)
    w.go("dokumente")
    w.seiten["dokumente"].l.selectRow(0)
    foto("dokumente")
    w.go(("fahrzeuge", 1))
    w.seiten["fahrzeuge"].reiter.setCurrentIndex(3)
    foto("fahrzeug-unterlagen")
    from app.ansicht import AnsichtDialog
    d = AnsichtDialog(w, [("Service-Mappe", ziel / "service-mappe.pdf"), ("Foto", Path(tempfile.gettempdir()) / "monetly-foto.png")])
    d.show()
    ende = time.time() + 1.5                    # PDF-Seiten werden im Hintergrund gezeichnet
    while time.time() < ende:
        app.processEvents()
        time.sleep(0.02)
    foto("fenster-vorschau", d)
    d.close()
    c.set("darstellung", "dunkel")
    w.aussehen()
    app.processEvents()
    w.go("uebersicht")
    foto("dunkel")
    w.go("plan")
    w.seiten["plan"].t.item(6, 0).setCheckState(Qt.Unchecked)
    foto("dunkel-plan")
    w.seiten["plan"]._zurueck()
    w.leiste_bearbeiten()
    foto("dunkel-seitenleiste")
    w._leiste_zu()
    w.go("dokumente")
    foto("dunkel-dokumente")
    w.go(("fahrzeuge", 1))
    foto("dunkel-fahrzeug")
    d = DG.GehaltDialog(w, db)
    d.show()
    foto("dunkel-gehaltsliste", d)
    d.close()
    w.go("vermoegen")
    foto("dunkel-vermoegen")
    w.go("sprit")
    foto("dunkel-sprit")
    w.close()


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent / "screenshots"))
