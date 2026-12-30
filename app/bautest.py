"""Prüft das fertig gebaute Programm (Aufruf: Monetly.exe --bautest datei.txt): Start, alle Seiten, Excel, Sicherung, Internet."""
import os
import tempfile
import traceback
from pathlib import Path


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
            zeilen.append(w.backup.run()[1])
            for name, fn in (("Kurssuche", lambda: kurse.suchen("voestalpine")[:3]), ("Suche mit ISIN", lambda: kurse.suchen("IE00B4L5Y983")[:3]), ("Alte Kurse", lambda: [f(kurse.historie(s, "2026-06-01")) for s in ("VOE.VI", "AAPL") for f in (len, lambda x: x[:1])]),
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
