"""Prüft das fertig gebaute Programm (Aufruf: Monetly.exe --bautest datei.txt): Start, alle Seiten, Excel, Sicherung, Internet."""
import os
import tempfile
import traceback
from pathlib import Path


def beispielbild(pfad, zeilen, dreh=1.2, dunkel=False):
    """Erfundener Beleg oder Tacho als leicht schiefes Foto."""
    from PySide6.QtGui import QColor, QFont, QImage, QPainter
    b = QImage(900, 120 + 62 * len(zeilen), QImage.Format_RGB32)
    b.fill(QColor("#1b1b1f" if dunkel else "#d9d4c8"))
    p = QPainter(b)
    p.translate(b.width() / 2, b.height() / 2)
    p.rotate(dreh)
    p.translate(-b.width() / 2, -b.height() / 2)
    if not dunkel:
        p.fillRect(60, 20, 780, b.height() - 40, QColor("#fbfaf6"))
    f = QFont("Arial")
    f.setPixelSize(38)
    p.setFont(f)
    p.setPen(QColor("#f4f4f4" if dunkel else "#26262a"))
    for i, z in enumerate(zeilen):
        p.drawText(100, 100 + 62 * i, z)
    p.end()
    b.save(str(pfad))


BELEG = ["TURMÖL Tankstelle", "Musterweg 1", "4040 Linz", "ATU12345678", "12.12.2026  14:03", "Säule 3   Diesel", "45,20 l  x  1,639 EUR/l", "Summe EUR   74,08", "MWSt 20%   12,35"]


def belege_pruefen(tmp, mit_ki=False):
    """→ [Textzeilen] mit dem, was aus drei erfundenen Bildern gelesen wurde"""
    from PySide6.QtGui import QPainter, QPdfWriter
    from . import belege
    out = []
    beispielbild(Path(tmp) / "beleg.png", BELEG)
    beispielbild(Path(tmp) / "tacho.png", ["12:45      21,5 °C", "96 812 km", "trip 432.1"], -1, True)
    w = QPdfWriter(str(Path(tmp) / "beleg.pdf"))
    w.setResolution(96)
    p = QPainter(w)
    for i, z in enumerate(BELEG):
        p.drawText(60, 80 + 28 * i, z)
    p.end()
    for n in ("beleg.png", "tacho.png", "beleg.pdf"):
        try:
            f = belege.auswerten(Path(tmp) / n, [], [(1, 96500)], mit_ki)
            out.append(f"{n}: {f}")
        except Exception as e:  # noqa: BLE001 – fehlende Sprachpakete am Bauserver sind kein Fehler im Programm
            out.append(f"{n}: nicht gelesen ({e})")
    return out


def ki_lauf(ausgabe):
    """Lädt die kleine KI wirklich und liest damit einen Beleg (nur von Hand auf GitHub gestartet)."""
    from . import ki
    zeilen, ok = [], False
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            os.environ["MONETLY_KI_ORDNER"] = str(Path(tmp) / "ki")
            from PySide6.QtGui import QGuiApplication
            app = QGuiApplication([])
            letzter = [app.applicationName() and ""]

            def melden(t, _a):
                if t.split(":")[0] != letzter[0]:
                    letzter[0] = t.split(":")[0]
                    print(t, flush=True)
            ki.einrichten(ki.MODELLE[0][0], melden)
            zeilen.append(f"Eingerichtet: {ki.aktiv()} · {ki.hardware()}")
            from . import belege, texterkennung as T
            beispielbild(Path(tmp) / "beleg.png", BELEG)
            beispielbild(Path(tmp) / "tacho.png", ["12:45      21,5 °C", "96 812 km", "trip 432.1"], -1, True)
            gut = []
            for n in ("beleg.png", "tacho.png"):
                roh = ki.beleg_lesen(T.als_bild(Path(tmp) / n, tmp))
                f = belege.ki_pruefen(roh, [], [], [(1, 96500)])
                zeilen += [f"{n} roh: {roh}", f"{n} geprüft: {f}"]
                gut.append(bool(f and f["sicher"]))
            from . import bankimport
            from .core import START_KATEGORIEN
            kats = [k[0] for k in START_KATEGORIEN if k[1] == "ausgabe"]
            # Erfundene Geschäfte, die Monetly ohne KI nicht kennt. Mehrere stehen absichtlich nicht wörtlich in ki.HINWEISE
            fall = [("KONDITOREI MUSTER 4020 LINZ", {"Lebensmittel", "Essen gehen"}), ("WIRTSHAUS ZUM BEISPIEL K2", {"Essen gehen"}), ("KEBAP TESTECK", {"Essen gehen"}),
                    ("SCHUHE MUSTERMANN GMBH", {"Kleidung"}), ("OPTIKER BEISPIEL WELS", {"Gesundheit"}), ("ZAHNARZT MAG. MUSTER", {"Gesundheit"}), ("KINO TESTPLEX WELS", {"Freizeit"}),
                    ("KLETTERHALLE MUSTERWAND", {"Freizeit", "Abos & Mitgliedschaften"}), ("PENSION BEISPIELHOF 5020", {"Reisen"}), ("BLUMEN TESTER", {"Geschenke"}),
                    ("ENERGIE MUSTER STROM VERTRIEB", {"Wohnen"}), ("MOEBELHAUS BEISPIEL", {"Wohnen"}), ("KFZ WERKSTATT TESTER", {"Fahrzeug: Reparatur", "Fahrzeug: Wartung"}),
                    ("PARKGARAGE MUSTERPLATZ", {"Fahrzeug: Gebühren"}), ("OBST GEMUESE BEISPIEL KG", {"Lebensmittel"}), ("RATE 4711 XQ", None)]
            texte, hinweise, treffer = [t for t, _k in fall], ki.HINWEISE, {}
            for art in ("ohne Erklärung", "mit Erklärung"):
                ki.HINWEISE = {} if art.startswith("ohne") else hinweise
                g = {}
                for i in range(0, len(texte), 8):
                    g.update(bankimport.ki_pruefen(ki.umsaetze_sortieren(texte[i:i + 8], kats), texte[i:i + 8], kats))
                zeilen += [f"{art}: {t} -> {g.get(t)}" for t in texte]
                treffer[art] = sum(g.get(t, (0, 0))[1] in k for t, k in fall if k)
                zeilen.append(f"Kategorien richtig {art}: {treffer[art]} von {len(fall) - 1}, lesbare Namen: {sum(bool(x[0]) for x in g.values())} von {len(fall)}")
            gut.append(treffer["mit Erklärung"] >= 11)
            # Dieselbe KI noch einmal, diesmal als wäre sie von Quittly: mitbenutzen, aber nie anfassen
            ki.dienst.stop()
            q = Path(tmp) / "ki"
            os.environ.update(QUITTLY_KI_ORDNER=str(q), MONETLY_KI_ORDNER=str(Path(tmp) / "eigene"))
            vorher = sorted((str(p.relative_to(q)), p.stat().st_size) for p in q.rglob("*") if p.is_file())
            ki.quittly_nutzen()
            roh = ki.beleg_lesen(T.als_bild(Path(tmp) / "beleg.png", tmp))
            weg = ki.entfernen()
            gleich = vorher == sorted((str(p.relative_to(q)), p.stat().st_size) for p in q.rglob("*") if p.is_file())
            zeilen.append(f"KI von Quittly mitbenutzt: Betrag {roh.get('betrag')}, Verbindung gelöst: {weg}, Quittly unverändert: {gleich}")
            gut += [bool(belege.ki_pruefen(roh, [], [], [])), weg, gleich]
            os.environ["MONETLY_KI_ORDNER"] = str(q)
            zeilen.append(f"Entfernt: {ki.entfernen()}")
            ok = all(gut)
    except Exception:  # noqa: BLE001
        ok = False
        zeilen.append(traceback.format_exc())
    Path(ausgabe).write_text("\n".join(zeilen) + ("\nOK\n" if ok else "\nFEHLER\n"), encoding="utf-8")
    return 0 if ok else 1


def tankkarte_pruefen(pfad):
    """Erfundene Abrechnung als PDF schreiben und wieder einlesen: Kann das fertige Programm Text aus PDFs lesen?"""
    from PySide6.QtGui import QFont, QPageLayout, QPainter, QPdfWriter
    from . import tankimport
    w = QPdfWriter(str(pfad))
    w.setPageOrientation(QPageLayout.Landscape)
    p = QPainter(w)
    p.setFont(QFont("Jost", 7))
    for i, z in enumerate(("Datum KM Stand Bezogen von Produkt Menge Preis Rabatt Netto MwSt Brutto", "04.03.2026 50100 TS MUSTERSTADT, TESTWEG 1 N Diesel 40,00 LTR 1,500 -0,0250 59,00 20 11,80 70,80",
                           "20.03.2026 50900 TS BEISPIELDORF, HAUPTSTR. 22 N Diesel 50,00 LTR 1,600 -0,0250 78,75 20 15,75 94,50", "Gesamt 165,30")):
        p.drawText(100, 400 + i * 300, z)
    p.end()
    d = tankimport.lesen(pfad)
    assert [(t["km"], t["betrag"], t["rabatt"]) for t in d["tankungen"]] == [(50100, 7080, 120), (50900, 9450, 150)] and d["summe_passt"], d
    return len(d["tankungen"])


def lauf(ausgabe):
    zeilen, ok = [], True
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            os.environ["MONETLY_HOME"] = tmp
            __import__("pi_heif")               # muss im Paket enthalten sein (iPhone-Fotos)
            from . import kurse, rueckblick, sprit, updater
            from .backup import BackupManager
            from .core import VERSION, Config, Database
            from .export import excel
            from .main_window import MainWindow, app_vorbereiten, stil_setzen
            app = app_vorbereiten(["Monetly"])
            c = Config()
            stil_setzen(app, c)
            db = Database(c.get("data_dir"))
            f = db.save("fahrzeuge", dict(name="Testauto", symbol="auto", farbe="#2563eb", tank=50))
            for km in (1000, 1800):
                db.tankung_speichern(dict(fahrzeug_id=f, datum="2026-01-01", km=km, ml=40000, preis=1600, betrag=6400))
            w = MainWindow(c, db, BackupManager(db, c.get("backup_dir")))
            w.show()
            for k in w.seiten:
                w.go(k)
                app.processEvents()
            zeilen.append(f"Monetly {VERSION}: {len(w.seiten)} Seiten in Ordnung")
            excel(db, Path(tmp) / "x.xlsx")
            rueckblick.pdf(db, 2026, Path(tmp) / "r.pdf", "#157D83")
            assert (Path(tmp) / "r.pdf").stat().st_size > 1000
            from .ansicht import Ansicht
            a = Ansicht()
            a.zeigen(Path(tmp) / "r.pdf")
            zeilen.append(f"PDF-Vorschau: {a.doc.pageCount()} Seite(n)")
            assert a.s.currentWidget() is a.pdf and a.doc.pageCount()
            a.leeren()
            zeilen.append(f"Tankkarten-Abrechnung als PDF: {tankkarte_pruefen(Path(tmp) / 't.pdf')} Tankungen")
            from . import umzug
            n = umzug.kopieren(db, Path(tmp) / "Zweiter Ordner")
            umzug.umstellen(db, c, Path(tmp) / "Zweiter Ordner")
            zeilen.append(f"Datenordner gewechselt: {n} Dateien, {db.wert('SELECT COUNT(*) FROM fahrzeuge')} Fahrzeug")
            zeilen.append(w.backup.run()[1])
            zeilen += belege_pruefen(tmp)
            for name, fn in (("Tageskurs CZK", lambda: kurse.tageskurs("CZK", "2026-12-06")), ("Kurssuche", lambda: kurse.suchen("voestalpine")[:3]), ("Suche mit ISIN", lambda: kurse.suchen("IE00B4L5Y983")[:3]), ("Alte Kurse", lambda: [f(kurse.historie(s, "2026-06-01")) for s in ("VOE.VI", "AAPL") for f in (len, lambda x: x[:1])]),
                             ("Spritpreise", lambda: (len(sprit.laden()), sprit.laden()[-1])), ("Kurs VOE.VI", lambda: kurse.kurs("VOE.VI")),
                             ("Umrechnung USD", lambda: kurse.in_euro("USD")), ("Update-Prüfung", lambda: updater.neueste()["version"])):
                try:
                    zeilen.append(f"{name}: {fn()}")
                except Exception as e:  # noqa: BLE001 – Internet darf ausfallen, der Bau nicht
                    zeilen.append(f"{name}: nicht erreichbar ({e})")
            w.close()
    except Exception:  # noqa: BLE001
        ok = False
        zeilen.append(traceback.format_exc())
    Path(ausgabe).write_text("\n".join(zeilen) + ("\nOK\n" if ok else "\nFEHLER\n"), encoding="utf-8")
    return 0 if ok else 1
