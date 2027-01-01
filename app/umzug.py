"""Datenordner wechseln: kopieren, prüfen, umstellen. Der alte Ordner bleibt immer unverändert stehen."""
import shutil
import sqlite3
from pathlib import Path

WOLKEN = ("onedrive", "dropbox", "icloud", "mobile documents", "cloudstorage", "google drive", "googledrive", "meine ablage", "nextcloud", "magentacloud")


class UmzugFehler(Exception):
    pass


def in_wolke(p):
    return any(w in teil.lower() for teil in Path(p).parts for w in WOLKEN)


def ist_monetly(ordner):
    """Liegt in diesem Ordner eine Monetly-Datenbank? Quittly nennt seine auch „daten.db“. Es wird nur gelesen."""
    p = Path(ordner) / "daten.db"
    if not p.is_file():
        return False
    con = None
    try:
        con = sqlite3.connect(f"{p.resolve().as_uri()}?mode=ro", uri=True)
        return con.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name IN ('buchungen','tankungen','fixkosten')").fetchone()[0] == 3
    except sqlite3.Error:
        return False
    finally:
        if con is not None:
            con.close()


def _in(a, b):
    """Liegt a in b (oder ist es derselbe Ordner)?"""
    a, b = Path(a).resolve(), Path(b).resolve()
    return a == b or b in a.parents


def ziel_pruefen(gewaehlt, daten, sicherungen):
    """→ (Ordner, 'leer' oder 'vorhanden'). Liegt im gewählten Ordner schon etwas anderes, wird darin ein eigener Ordner verwendet."""
    p = Path(gewaehlt)
    if (p / "daten.db").is_file():
        if _in(p, daten) and _in(daten, p):
            raise UmzugFehler("Das ist schon der jetzige Datenordner.")
        if not ist_monetly(p):
            raise UmzugFehler("In diesem Ordner liegen keine lesbaren Monetly-Daten, sondern vermutlich die eines anderen Programms wie Quittly. Bitte einen anderen Ordner wählen.")
        return p, "vorhanden"
    if p.is_dir() and any(x.name not in (".DS_Store", "desktop.ini", "Thumbs.db") for x in p.iterdir()):
        p = p / "Monetly-Daten"
        if (p / "daten.db").is_file():
            return ziel_pruefen(p, daten, sicherungen)
        if p.is_dir() and any(p.iterdir()):
            raise UmzugFehler(f"Im Ordner „{p}“ liegt schon etwas anderes. Bitte wähle einen leeren Ordner.")
    if any((x / "daten.db").is_file() and not ist_monetly(x) for x in p.resolve().parents):
        raise UmzugFehler("Dieser Ordner liegt im Datenordner eines anderen Programms, zum Beispiel von Quittly. Bitte einen anderen Ordner wählen.")
    if _in(p, daten):
        raise UmzugFehler("Der neue Ordner darf nicht im jetzigen Datenordner liegen.")
    if _in(p, sicherungen) or _in(sicherungen, p):
        raise UmzugFehler("Daten und Sicherungen sollen getrennt liegen. Bitte einen Ordner außerhalb der Sicherungen wählen.")
    return p, "leer"


def _zaehlen(con):
    return {t: con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()}


def kopieren(db, ziel):
    """Alles in den leeren Ordner ziel kopieren und nachzählen. Klappt etwas nicht, wird die halbe Kopie entfernt."""
    alt, ziel = db.data_dir, Path(ziel)
    war_da = ziel.is_dir()
    ziel.mkdir(parents=True, exist_ok=True)
    neu = []
    try:
        for x in alt.iterdir():
            if x.name.startswith("daten.db") and not x.name.startswith("daten.db.vor-"):
                continue                        # die Datenbank selbst kommt danach als saubere Kopie
            neu.append(ziel / x.name)
            shutil.copytree(x, ziel / x.name) if x.is_dir() else shutil.copy2(x, ziel / x.name)
        neu.append(ziel / "daten.db")
        k = sqlite3.connect(ziel / "daten.db")
        try:
            db.con.backup(k)
            if k.execute("PRAGMA integrity_check").fetchone()[0] != "ok" or _zaehlen(k) != _zaehlen(db.con):
                raise UmzugFehler("Die Kopie der Daten ist nicht vollständig.")
        finally:
            k.close()

        def liste(o):
            return {f.relative_to(o).as_posix(): f.stat().st_size for f in o.rglob("*") if f.is_file() and not (f.parent == o and f.name.startswith("daten.db") and ".vor-" not in f.name)}
        a, b = liste(alt), liste(ziel)
        if any(b.get(n) != g for n, g in a.items()):
            raise UmzugFehler("Beim Kopieren der Belege und Fotos fehlt etwas.")
    except (OSError, sqlite3.Error, UmzugFehler) as e:
        for x in neu:                           # nur, was hier gerade angelegt wurde
            shutil.rmtree(x, ignore_errors=True) if x.is_dir() else x.unlink(missing_ok=True)
        if not war_da:
            shutil.rmtree(ziel, ignore_errors=True)
        raise e if isinstance(e, UmzugFehler) else UmzugFehler(f"Das Kopieren hat nicht geklappt: {e}") from e
    return len(a)


def umstellen(db, config, ziel):
    """Mit den Daten in ziel weiterarbeiten. Lassen sie sich nicht öffnen, bleibt alles wie vorher."""
    alt = db.data_dir
    db.close()
    db.data_dir = Path(ziel)
    try:
        db.open()
    except Exception as e:  # noqa: BLE001
        db.data_dir = alt
        db.open()
        raise UmzugFehler(f"Die Daten in diesem Ordner lassen sich nicht öffnen: {e}") from e
    config.set("data_dir", str(ziel))
    config.set("daten_ort", str(ziel))


def fehlt(config):
    """True, wenn Monetly in diesem Ordner schon einmal Daten hatte und sie jetzt nicht erreichbar sind (Platte abgesteckt …)."""
    d = config.get("data_dir")
    return config.get("daten_ort") == d and not (Path(d) / "daten.db").is_file()
