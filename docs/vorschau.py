"""Erzeugt Bildschirmfotos mit ERFUNDENEN Daten: python docs/vorschau.py [Zielordner]"""
import os
import sys
import tempfile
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
    i = db.save("buchungen", dict(art="ausgabe", datum="2026-09-12", betrag=18900, text="Bremsen vorne", kategorie_id=k("Fahrzeug: Reparatur"), fahrzeug_id=a, km=94300, konto_id=giro))
    db.save("service", dict(fahrzeug_id=a, buchung_id=i, arbeit="Bremsen vorne", datum="2026-09-12", km=94300, intervall_km=60000))
    db.save("service", dict(fahrzeug_id=a, arbeit="Ölservice", datum="2025-12-20", km=81500, intervall_km=15000, intervall_monate=12))
    db.save("service", dict(fahrzeug_id=m, arbeit="Pickerl", datum="2026-02-10", km=21400, intervall_monate=12))
    for n, c, r, d, kat in (("Miete", 82000, 1, "2027-01-01", "Wohnen"), ("Handy", 1290, 1, "2027-01-05", "Handy & Internet"), ("Kfz-Versicherung", 23400, 6, "2027-01-10", "Versicherung"),
                            ("Automobilclub", 9900, 12, "2026-12-28", "Abos & Mitgliedschaften"), ("Musik-Abo", 1099, 1, "2027-01-12", "Abos & Mitgliedschaften")):
        db.save("fixkosten", dict(name=n, betrag=c, rhythmus=r, naechste=d, tag=int(d[8:]), kategorie_id=k(kat), konto_id=giro, anteil=41000 if n == "Miete" else None))
    db.save("fixkosten", dict(name="Gehalt", art="einnahme", betrag=247500, rhythmus=1, naechste="2027-01-15", tag=15, kategorie_id=k("Gehalt", "einnahme"), konto_id=giro))
    db.save("fixkosten", dict(name="Sparrate", art="sparen", betrag=40000, rhythmus=1, naechste="2027-01-16", tag=16, sparziel_id=ziel, konto_id=giro))
    db.save("werte", dict(name="Muster Stahl AG", art="aktie", kuerzel="MUS.VI", menge=40, einstand=98000, kurs=31.2, waehrung="EUR", kurs_eur=31.2, kurs_zeit="2026-12-30T14:30", symbol="verlauf", farbe="#2563eb"))
    db.save("werte", dict(name="Beispiel Welt ETF", art="etf", kuerzel="BSP.DE", menge=12.5, einstand=121000, kurs=109.4, waehrung="EUR", kurs_eur=109.4, kurs_zeit="2026-12-30T14:30", symbol="diagramm", farbe="#7c3aed"))
    db.save("werte", dict(name="Kredit Beispiel", art="schuld", wert=150000, symbol="ausgaben", farbe="#dc2626"))
    for i in range(40):
        db.run("INSERT INTO verlauf VALUES(?,?,?,?,?)", ((date(2026, 11, 20) + timedelta(days=i)).isoformat(), 1500000 + i * 4000, 230000 + (i * 37 % 11) * 2500, 0, 150000))
    db.save("kategorien", dict(budget=25000), k("Lebensmittel"))
    db.save("kategorien", dict(budget=9000), k("Essen gehen"))


def main(ziel):
    from app.backup import BackupManager
    from app.core import Config, Database
    from app.main_window import MainWindow, app_vorbereiten, stil_setzen
    from app import dialoge as D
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
    w.go(("fahrzeuge", 1))
    for i, n in enumerate(("uebersicht", "tanken", "kosten", "service")):
        w.seiten["fahrzeuge"].reiter.setCurrentIndex(i)
        foto(f"fahrzeug-{n}")
    for n, d in (("tanken", D.TankDialog(w, db, 1)), ("reparatur", D.BuchungDialog(w, db, "ausgabe", vorgabe=dict(art="ausgabe", fahrzeug_id=1), service=True)),
                 ("aktie", D.WertDialog(w, db, id_=1)), ("symbol", D.SymbolFeld and __import__("app.widgets", fromlist=["x"]).SymbolDialog(w, db, "motorrad", "#dc2626"))):
        d.show()
        foto(f"fenster-{n}", d)
        d.close()
    c.set("darstellung", "dunkel")
    w.aussehen()
    app.processEvents()
    w.go("uebersicht")
    foto("dunkel")
    w.close()


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent / "screenshots"))
