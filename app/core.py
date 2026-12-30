"""Kern: Version, Einstellungen (config.json), Datenbank, Formatierung. Ohne Oberfläche.

Geld steht immer in CENT (int), Liter in MILLILITER (int), Preis pro Liter in ZEHNTEL-CENT (int, 1,595 € → 1595).
Datum immer als Text JJJJ-MM-TT oder NULL („ohne Datum“).
"""
import json
import os
import re
import shutil
import sqlite3
import sys
import uuid
from datetime import date
from pathlib import Path

VERSION = "0.1.0"
APP_TITLE = "Monetly"
ASSETS = Path(__file__).parent / "assets"
MONATE = ["Jänner", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November",
          "Dezember"]
MON_KURZ = ["Jän", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]

ARTEN = {"ausgabe": "Ausgabe", "einnahme": "Einnahme", "sparen": "Sparen", "umbuchung": "Umbuchung"}
RHYTHMEN = [(1, "monatlich"), (2, "alle 2 Monate"), (3, "vierteljährlich"), (6, "halbjährlich"), (12, "jährlich"),
            (24, "alle 2 Jahre")]
FAHRZEUGARTEN = [("Auto", "auto"), ("Bus / Transporter", "bus"), ("Motorrad", "motorrad"), ("Traktor", "traktor"),
                 ("Anhänger", "anhaenger"), ("Fahrrad", "fahrrad"), ("Boot", "boot")]


# ---------------------------------------------------------------- Formatierung
def euro(cent, vorzeichen=False):
    cent = int(cent or 0)
    s = f"{abs(cent) // 100:,}".replace(",", ".") + f",{abs(cent) % 100:02d} €"
    if cent < 0:
        return "−" + s
    return ("+" + s) if vorzeichen and cent else s


def zahl(x, stellen=0):
    if x is None:
        return "–"
    s = f"{x:,.{stellen}f}"
    return s.replace(",", "\0").replace(".", ",").replace("\0", ".").replace("-", "−")


def datum(iso, leer="ohne Datum"):
    return f"{iso[8:10]}.{iso[5:7]}.{iso[:4]}" if iso else leer


def zahl_lesen(text):
    """„1.234,50 €“, „1234.5“, „12,5“ → float. Leer oder unlesbar → None."""
    t = re.sub(r"[^\d,.\-−]", "", str(text or "")).replace("−", "-")
    if not re.search(r"\d", t):
        return None
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", t):          # 1.234 = Tausenderpunkt
        t = t.replace(".", "")
    try:
        return float(t)
    except ValueError:
        return None


def cent_lesen(text):
    x = zahl_lesen(text)
    return None if x is None else round(x * 100)


def monate_dazu(iso, n):
    """Datum + n Monate; 31.01. + 1 → 28./29.02."""
    import calendar
    d = date.fromisoformat(iso)
    m = d.year * 12 + d.month - 1 + n
    y, mo = divmod(m, 12)
    return date(y, mo + 1, min(d.day, calendar.monthrange(y, mo + 1)[1])).isoformat()


# ---------------------------------------------------------------- Einstellungen (pro Computer)
def _dokumente():
    if sys.platform == "win32":
        try:                                    # richtiger Dokumente-Ordner, auch wenn er in OneDrive liegt
            import ctypes
            buf = ctypes.create_unicode_buffer(520)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
                return Path(buf.value)
        except Exception:  # noqa: BLE001
            pass
    return Path.home() / "Documents"


class Config:
    """config.json im Einstellungsordner. MONETLY_HOME lenkt alles um (Tests, Vorführung)."""

    def __init__(self):
        home = os.environ.get("MONETLY_HOME")
        if home:
            self.dir, basis = Path(home) / "einstellungen", Path(home)
        else:
            root = os.environ.get("LOCALAPPDATA") or Path.home() / ".config"
            self.dir, basis = Path(root) / "Monetly", _dokumente() / "Monetly"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = self.dir / "config.json"
        self.data = {"data_dir": str(basis / "Daten"), "backup_dir": str(basis / "Sicherungen")}
        try:
            self.data.update(json.loads(self.path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value
        teil = self.path.with_suffix(".teil")
        teil.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(teil, self.path)


# ---------------------------------------------------------------- Datenbank
# Neue Schritte nur HINTEN anhängen, bestehende nie ändern: user_version = Anzahl erledigter Schritte.
MIGRATIONEN = ["""
CREATE TABLE konten(id INTEGER PRIMARY KEY, name TEXT NOT NULL, symbol TEXT, farbe TEXT, start INTEGER NOT NULL DEFAULT 0,
  archiv INTEGER NOT NULL DEFAULT 0);
CREATE TABLE kategorien(id INTEGER PRIMARY KEY, name TEXT NOT NULL, art TEXT NOT NULL, symbol TEXT, farbe TEXT,
  budget INTEGER, archiv INTEGER NOT NULL DEFAULT 0, UNIQUE(name, art));
CREATE TABLE fahrzeuge(id INTEGER PRIMARY KEY, name TEXT NOT NULL, art TEXT, kennzeichen TEXT, einheit TEXT NOT NULL DEFAULT 'km',
  tank INTEGER, symbol TEXT, farbe TEXT, notiz TEXT, felder TEXT, archiv INTEGER NOT NULL DEFAULT 0);
CREATE TABLE sparziele(id INTEGER PRIMARY KEY, name TEXT NOT NULL, ziel INTEGER, bis TEXT, symbol TEXT, farbe TEXT,
  start INTEGER NOT NULL DEFAULT 0, archiv INTEGER NOT NULL DEFAULT 0);
CREATE TABLE fixkosten(id INTEGER PRIMARY KEY, name TEXT NOT NULL, art TEXT NOT NULL DEFAULT 'ausgabe', betrag INTEGER NOT NULL,
  anteil INTEGER, rhythmus INTEGER NOT NULL DEFAULT 1, naechste TEXT NOT NULL, tag INTEGER, ende TEXT,
  kategorie_id INTEGER REFERENCES kategorien(id), konto_id INTEGER REFERENCES konten(id),
  fahrzeug_id INTEGER REFERENCES fahrzeuge(id), sparziel_id INTEGER REFERENCES sparziele(id), notiz TEXT);
CREATE TABLE buchungen(id INTEGER PRIMARY KEY, art TEXT NOT NULL, datum TEXT, betrag INTEGER NOT NULL, anteil INTEGER,
  text TEXT NOT NULL DEFAULT '', kategorie_id INTEGER REFERENCES kategorien(id), konto_id INTEGER REFERENCES konten(id),
  ziel_konto_id INTEGER REFERENCES konten(id), fahrzeug_id INTEGER REFERENCES fahrzeuge(id),
  fixkosten_id INTEGER REFERENCES fixkosten(id) ON DELETE SET NULL, sparziel_id INTEGER REFERENCES sparziele(id),
  einmalig INTEGER NOT NULL DEFAULT 0, km INTEGER, notiz TEXT);
CREATE TABLE tankungen(id INTEGER PRIMARY KEY, buchung_id INTEGER NOT NULL UNIQUE REFERENCES buchungen(id) ON DELETE CASCADE,
  fahrzeug_id INTEGER NOT NULL REFERENCES fahrzeuge(id), km INTEGER NOT NULL, ml INTEGER NOT NULL, preis INTEGER NOT NULL,
  voll INTEGER NOT NULL DEFAULT 1, ort TEXT, land TEXT, betreiber TEXT);
CREATE TABLE service(id INTEGER PRIMARY KEY, fahrzeug_id INTEGER NOT NULL REFERENCES fahrzeuge(id),
  buchung_id INTEGER REFERENCES buchungen(id) ON DELETE CASCADE, datum TEXT, km INTEGER, arbeit TEXT NOT NULL,
  intervall_km INTEGER, intervall_monate INTEGER, erledigt INTEGER NOT NULL DEFAULT 0, notiz TEXT);
CREATE TABLE dateien(id INTEGER PRIMARY KEY, buchung_id INTEGER REFERENCES buchungen(id) ON DELETE CASCADE,
  service_id INTEGER REFERENCES service(id) ON DELETE CASCADE, fahrzeug_id INTEGER REFERENCES fahrzeuge(id) ON DELETE CASCADE,
  name TEXT NOT NULL, pfad TEXT NOT NULL, datum TEXT);
CREATE TABLE werte(id INTEGER PRIMARY KEY, name TEXT NOT NULL, art TEXT NOT NULL, kuerzel TEXT, boerse TEXT, menge REAL,
  einstand INTEGER, kurs REAL, waehrung TEXT, kurs_eur REAL, kurs_zeit TEXT, wert INTEGER, symbol TEXT, farbe TEXT, notiz TEXT,
  archiv INTEGER NOT NULL DEFAULT 0);
CREATE TABLE verlauf(datum TEXT PRIMARY KEY, konten INTEGER NOT NULL, papiere INTEGER NOT NULL, sonst INTEGER NOT NULL,
  schulden INTEGER NOT NULL);
CREATE INDEX i_buch_datum ON buchungen(datum);
CREATE INDEX i_buch_fz ON buchungen(fahrzeug_id);
CREATE INDEX i_tank_fz ON tankungen(fahrzeug_id, km);
"""]

# Vermögenswerte: art → (Bezeichnung, Symbol, Farbe, hat Stückzahl und Kurs)
WERTARTEN = {"aktie": ("Aktie", "verlauf", "#2563eb", True), "etf": ("ETF / Fonds", "diagramm", "#7c3aed", True),
             "krypto": ("Krypto / Sonstiges mit Kurs", "blitz", "#d97706", True), "sache": ("Anderer Wert", "box", "#0f766e", False),
             "schuld": ("Kredit / Schulden", "ausgaben", "#dc2626", False)}

START_KATEGORIEN = [
    ("Gehalt", "einnahme", "gehalt", "#16a34a"), ("Sonderzahlung", "einnahme", "stern", "#0d9488"),
    ("Verkauf", "einnahme", "tag", "#65a30d"), ("Sonstige Einnahme", "einnahme", "geld", "#6b7280"),
    ("Wohnen", "ausgabe", "haus", "#2563eb"), ("Lebensmittel", "ausgabe", "einkauf", "#16a34a"),
    ("Essen gehen", "ausgabe", "essen", "#ea580c"), ("Versicherung", "ausgabe", "schild", "#0891b2"),
    ("Handy & Internet", "ausgabe", "wlan", "#7c3aed"), ("Abos & Mitgliedschaften", "ausgabe", "wiederholen", "#db2777"),
    ("Freizeit", "ausgabe", "spiel", "#d97706"), ("Kleidung", "ausgabe", "kleidung", "#be185d"),
    ("Gesundheit", "ausgabe", "arzt", "#dc2626"), ("Werkstatt & Hobby", "ausgabe", "werkzeug", "#92400e"),
    ("Reisen", "ausgabe", "flugzeug", "#0284c7"), ("Geschenke", "ausgabe", "geschenk", "#e11d48"),
    ("Sprit", "ausgabe", "zapfsaeule", "#b45309"), ("Fahrzeug: Kauf", "ausgabe", "auto", "#374151"),
    ("Fahrzeug: Wartung", "ausgabe", "tropfen", "#0f766e"), ("Fahrzeug: Reparatur", "ausgabe", "werkzeug", "#dc2626"),
    ("Fahrzeug: Zubehör", "ausgabe", "box", "#7c3aed"), ("Fahrzeug: Gebühren", "ausgabe", "rechnung", "#6b7280"),
    ("Fahrzeug: Fixkosten", "ausgabe", "schild", "#1d4ed8"), ("Sonstiges", "ausgabe", "tag", "#6b7280")]

BILDENDUNGEN = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
SPALTEN = {}


class Database:
    def __init__(self, data_dir):
        self.data_dir = Path(data_dir)
        self.con = None
        self.open()

    # ------------------------------------------------------------ öffnen, schließen, Struktur
    def open(self):
        self.data_dir.mkdir(parents=True, exist_ok=True)
        for d in ("dateien", "symbole"):
            (self.data_dir / d).mkdir(exist_ok=True)
        self.con = sqlite3.connect(self.data_dir / "daten.db")
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA foreign_keys=ON")
        stand = self.con.execute("PRAGMA user_version").fetchone()[0]
        if stand > len(MIGRATIONEN):
            self.con.close()
            raise RuntimeError("Diese Daten wurden mit einer neueren Monetly-Version angelegt. Bitte Monetly aktualisieren.")
        for i in range(stand, len(MIGRATIONEN)):
            self.con.executescript(f"BEGIN;{MIGRATIONEN[i]};PRAGMA user_version={i + 1};COMMIT;")
        if stand == 0:
            self.con.executemany("INSERT INTO kategorien(name,art,symbol,farbe) VALUES(?,?,?,?)", START_KATEGORIEN)
            self.con.commit()

    def close(self):
        if self.con:
            self.con.close()
            self.con = None

    # ------------------------------------------------------------ Zugriff
    def all(self, sql, args=()):
        return self.con.execute(sql, args).fetchall()

    def one(self, sql, args=()):
        return self.con.execute(sql, args).fetchone()

    def wert(self, sql, args=()):
        r = self.con.execute(sql, args).fetchone()
        return r[0] if r else None

    def run(self, sql, args=()):
        with self.con:
            return self.con.execute(sql, args)

    def save(self, tabelle, werte, id_=None):
        """Eintrag anlegen (id_ None) oder ändern. Speichert sofort und gibt die id zurück."""
        with self.con:
            return self._save(tabelle, werte, id_)

    def _save(self, tabelle, werte, id_=None):
        """Wie save, aber ohne eigenen Abschluss – für mehrere Schritte innerhalb von „with db.con:“."""
        if tabelle not in SPALTEN:
            SPALTEN[tabelle] = {r["name"] for r in self.con.execute(f"PRAGMA table_info({tabelle})")}
        falsch = set(werte) - SPALTEN[tabelle]
        if falsch or not SPALTEN[tabelle]:
            raise ValueError(f"Unbekannte Spalten in {tabelle}: {falsch}")
        k = list(werte)
        if id_ is None:
            return self.con.execute(f"INSERT INTO {tabelle}({','.join(k)}) VALUES({','.join('?' * len(k))})",
                                    [werte[x] for x in k]).lastrowid
        self.con.execute(f"UPDATE {tabelle} SET {','.join(x + '=?' for x in k)} WHERE id=?", [werte[x] for x in k] + [id_])
        return id_

    def kategorie(self, name, art="ausgabe"):
        """id einer Kategorie; legt sie an, falls es sie nicht (mehr) gibt."""
        i = self.wert("SELECT id FROM kategorien WHERE name=? AND art=?", (name, art))
        if i:
            return i
        vorlage = next((v for v in START_KATEGORIEN if v[:2] == (name, art)), (name, art, "tag", "#6b7280"))
        return self._save("kategorien", dict(zip(("name", "art", "symbol", "farbe"), vorlage)))

    def jahre(self):
        j = {int(r[0]) for r in self.all("SELECT DISTINCT substr(datum,1,4) FROM buchungen WHERE datum IS NOT NULL")}
        return sorted(j | {date.today().year}, reverse=True)

    # ------------------------------------------------------------ Tanken: Buchung + Tankung gehören zusammen
    def tankung_speichern(self, w, tank_id=None):
        """w: fahrzeug_id, datum, km, ml, preis, voll, ort, land, betreiber, betrag, konto_id, notiz."""
        fz = self.one("SELECT name FROM fahrzeuge WHERE id=?", (w["fahrzeug_id"],))
        ort = w.get("betreiber") or w.get("ort")
        b = dict(art="ausgabe", datum=w["datum"], betrag=w["betrag"], text=f"Tanken {fz['name']}" + (f" – {ort}" if ort else ""),
                 fahrzeug_id=w["fahrzeug_id"], km=w["km"], konto_id=w.get("konto_id"), notiz=w.get("notiz"))
        t = {k: w.get(k) for k in ("fahrzeug_id", "km", "ml", "preis", "ort", "land", "betreiber")}
        t["voll"] = int(w.get("voll", 1))
        with self.con:
            alt = self.one("SELECT buchung_id FROM tankungen WHERE id=?", (tank_id,)) if tank_id else None
            if not alt:
                b["kategorie_id"] = self.kategorie("Sprit")
            bid = self._save("buchungen", b, alt["buchung_id"] if alt else None)
            t["buchung_id"] = bid
            self._save("tankungen", t, tank_id)
        return bid

    def buchung_loeschen(self, ids):
        """Buchungen samt Tankung, Service und angehängten Dateien löschen."""
        ids = list(ids)
        q = ",".join("?" * len(ids))
        pfade = [r["pfad"] for r in self.all(
            f"SELECT pfad FROM dateien WHERE buchung_id IN ({q}) OR service_id IN "
            f"(SELECT id FROM service WHERE buchung_id IN ({q}))", ids + ids)]
        self.run(f"DELETE FROM buchungen WHERE id IN ({q})", ids)
        self._dateien_weg(pfade)

    # ------------------------------------------------------------ Dateien (Belege, Fotos)
    def datei_hinzufuegen(self, quelle, verkleinern=True, **bezug):
        """Kopiert eine Datei in den Datenordner. Das Original bleibt unverändert. bezug: buchung_id/service_id/fahrzeug_id."""
        quelle = Path(quelle)
        heute = date.today()
        ordner = self.data_dir / "dateien" / str(heute.year)
        ordner.mkdir(parents=True, exist_ok=True)
        endung = quelle.suffix.lower()
        ziel = ordner / f"{uuid.uuid4().hex[:12]}{endung}"
        if not (verkleinern and endung in BILDENDUNGEN and self._bild_klein(quelle, ziel.with_suffix(".jpg"))):
            shutil.copy2(quelle, ziel)
        else:
            ziel = ziel.with_suffix(".jpg")
        return self.save("dateien", dict(name=quelle.name, pfad=ziel.relative_to(self.data_dir).as_posix(),
                                         datum=heute.isoformat(), **bezug))

    @staticmethod
    def _bild_klein(quelle, ziel, kante=2000):
        from PySide6.QtCore import QSize, Qt
        from PySide6.QtGui import QImageReader
        r = QImageReader(str(quelle))
        r.setAutoTransform(True)
        bild = r.read()
        if bild.isNull():
            return False
        if max(bild.width(), bild.height()) > kante:
            bild = bild.scaled(QSize(kante, kante), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        return bild.convertToFormat(bild.Format.Format_RGB888).save(str(ziel), "JPG", 85)

    def datei_pfad(self, zeile):
        return self.data_dir / zeile["pfad"]

    def datei_loeschen(self, id_):
        r = self.one("SELECT pfad FROM dateien WHERE id=?", (id_,))
        self.run("DELETE FROM dateien WHERE id=?", (id_,))
        if r:
            self._dateien_weg([r["pfad"]])

    def _dateien_weg(self, pfade):
        for p in pfade:
            try:
                (self.data_dir / p).unlink(missing_ok=True)
            except OSError:
                pass
