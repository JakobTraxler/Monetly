import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).parent.parent))


@pytest.fixture
def db(tmp_path):
    from app.core import Database
    d = Database(tmp_path / "daten")
    yield d
    d.close()


@pytest.fixture
def auto(db):
    return db.save("fahrzeuge", dict(name="Testauto", symbol="auto", farbe="#2563eb", tank=50))


@pytest.fixture
def tanke(db, auto):
    def f(datum, km, liter, preis=1.5, voll=True):
        db.tankung_speichern(dict(fahrzeug_id=auto, datum=datum, km=km, ml=round(liter * 1000), preis=round(preis * 1000),
                                  betrag=round(liter * preis * 100), voll=voll))
    return f


@pytest.fixture
def fenster(tmp_path, monkeypatch):
    monkeypatch.setenv("MONETLY_HOME", str(tmp_path))
    from app.backup import BackupManager
    from app.core import Config, Database
    from app.main_window import MainWindow, app_vorbereiten, stil_setzen
    app = app_vorbereiten(["t"])
    c = Config()
    stil_setzen(app, c)
    d = Database(c.get("data_dir"))
    w = MainWindow(c, d, BackupManager(d, c.get("backup_dir")))
    w.show()
    yield w
    w.close()
    w.deleteLater()                             # sonst wird jeder weitere Test langsamer
    from PySide6.QtCore import QCoreApplication, QEvent
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


@pytest.fixture
def auto_id(fenster):
    return fenster.db.save("fahrzeuge", dict(name="Testauto", symbol="auto", farbe="#2563eb"))
