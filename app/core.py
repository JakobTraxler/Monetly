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

VERSION = "0.4.0"
APP_TITLE = "Monetly"
ASSETS = Path(__file__).parent / "assets"
MONATE = ["Jänner", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November",
          "Dezember"]
MON_KURZ = ["Jän", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]

ARTEN = {"ausgabe": "Ausgabe", "einnahme": "Einnahme", "sparen": "Sparen", "umbuchung": "Umbuchung"}
EINHEITEN = {"tag": ("Tag", "Tage"), "woche": ("Woche", "Wochen"), "monat": ("Monat", "Monate"), "jahr": ("Jahr", "Jahre")}
STRG = "Cmd" if sys.platform == "darwin" else "Strg"
REPARATURARTEN = {"reparatur": ("Reparatur", "werkzeug", "#dc2626"), "service": ("Service", "tropfen", "#0f766e"),
                  "sonstiges": ("Sonstiges", "box", "#6b7280")}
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
            root = os.environ.get("LOCALAPPDATA") or (Path.home() / "Library" / "Application Support" if sys.platform == "darwin"
                                                      else Path.home() / ".config")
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
SCHRITT_2 = """
CREATE TABLE gruppen(id INTEGER PRIMARY KEY, name TEXT NOT NULL, wechsel INTEGER NOT NULL DEFAULT 0, modus TEXT NOT NULL DEFAULT 'km',
  symbol TEXT, farbe TEXT, archiv INTEGER NOT NULL DEFAULT 0);
CREATE TABLE gruppe_fahrzeuge(gruppe_id INTEGER NOT NULL REFERENCES gruppen(id) ON DELETE CASCADE,
  fahrzeug_id INTEGER NOT NULL REFERENCES fahrzeuge(id) ON DELETE CASCADE, prozent REAL, ab TEXT, bis TEXT,
  PRIMARY KEY(gruppe_id, fahrzeug_id));
CREATE TABLE reparaturen(id INTEGER PRIMARY KEY, fahrzeug_id INTEGER NOT NULL REFERENCES fahrzeuge(id), name TEXT NOT NULL,
  art TEXT NOT NULL DEFAULT 'reparatur', status TEXT NOT NULL DEFAULT 'fertig', datum TEXT, km INTEGER, notiz TEXT);
CREATE TABLE teile(id INTEGER PRIMARY KEY, reparatur_id INTEGER NOT NULL REFERENCES reparaturen(id) ON DELETE CASCADE, name TEXT NOT NULL,
  menge TEXT, preis INTEGER, nummer TEXT, haendler TEXT, intervall_km INTEGER, intervall_monate INTEGER,
  erledigt INTEGER NOT NULL DEFAULT 0);
CREATE TABLE personen(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
CREATE TABLE fix_mitzahler(fixkosten_id INTEGER NOT NULL REFERENCES fixkosten(id) ON DELETE CASCADE,
  person_id INTEGER NOT NULL REFERENCES personen(id), betrag INTEGER NOT NULL, PRIMARY KEY(fixkosten_id, person_id));
CREATE TABLE mitzahler(buchung_id INTEGER NOT NULL REFERENCES buchungen(id) ON DELETE CASCADE,
  person_id INTEGER NOT NULL REFERENCES personen(id), betrag INTEGER NOT NULL, PRIMARY KEY(buchung_id, person_id));
CREATE TABLE zahlungen(id INTEGER PRIMARY KEY, person_id INTEGER NOT NULL REFERENCES personen(id), datum TEXT NOT NULL,
  betrag INTEGER NOT NULL, konto_id INTEGER REFERENCES konten(id), notiz TEXT);
CREATE TABLE fix_preise(fixkosten_id INTEGER NOT NULL REFERENCES fixkosten(id) ON DELETE CASCADE, ab TEXT NOT NULL,
  betrag INTEGER NOT NULL, PRIMARY KEY(fixkosten_id, ab));
CREATE TABLE grundgehalt(ab TEXT PRIMARY KEY, brutto INTEGER, netto INTEGER, notiz TEXT);
CREATE TABLE kurse(wert_id INTEGER NOT NULL REFERENCES werte(id) ON DELETE CASCADE, datum TEXT NOT NULL, kurs_eur REAL NOT NULL,
  PRIMARY KEY(wert_id, datum));
CREATE TABLE spritpreise(datum TEXT NOT NULL, sorte TEXT NOT NULL, gebiet TEXT NOT NULL, median INTEGER NOT NULL, minimum INTEGER,
  maximum INTEGER, PRIMARY KEY(sorte, gebiet, datum));
ALTER TABLE buchungen ADD COLUMN brutto INTEGER;
ALTER TABLE buchungen ADD COLUMN sonder INTEGER NOT NULL DEFAULT 0;
ALTER TABLE buchungen ADD COLUMN details TEXT;
ALTER TABLE buchungen ADD COLUMN stichworte TEXT;
ALTER TABLE buchungen ADD COLUMN gruppe_id INTEGER REFERENCES gruppen(id);
ALTER TABLE buchungen ADD COLUMN reparatur_id INTEGER REFERENCES reparaturen(id);
ALTER TABLE buchungen ADD COLUMN wert_id INTEGER REFERENCES werte(id);
ALTER TABLE buchungen ADD COLUMN stueck REAL;
ALTER TABLE buchungen ADD COLUMN erspart INTEGER NOT NULL DEFAULT 0;
ALTER TABLE fixkosten ADD COLUMN einheit TEXT NOT NULL DEFAULT 'monat';
ALTER TABLE fixkosten ADD COLUMN ziel_konto_id INTEGER REFERENCES konten(id);
ALTER TABLE fixkosten ADD COLUMN wert_id INTEGER REFERENCES werte(id);
ALTER TABLE fixkosten ADD COLUMN gruppe_id INTEGER REFERENCES gruppen(id);
ALTER TABLE fixkosten ADD COLUMN auto INTEGER NOT NULL DEFAULT 0;
ALTER TABLE fixkosten ADD COLUMN pause INTEGER NOT NULL DEFAULT 0;
ALTER TABLE werte ADD COLUMN isin TEXT;
ALTER TABLE werte ADD COLUMN seit TEXT;
ALTER TABLE konten ADD COLUMN seit TEXT;
ALTER TABLE fahrzeuge ADD COLUMN sorte TEXT NOT NULL DEFAULT 'diesel';
ALTER TABLE dateien ADD COLUMN reparatur_id INTEGER REFERENCES reparaturen(id) ON DELETE CASCADE;
CREATE INDEX i_buch_rep ON buchungen(reparatur_id);
CREATE INDEX i_teile_rep ON teile(reparatur_id);
"""


def _schritt_2(con):
    """0.1 → 0.2: neue Tabellen; Service-Liste und Reparatur-Kosten werden zu Reparaturen mit Teilen."""
    for befehl in SCHRITT_2.split(";"):
        if befehl.strip():
            con.execute(befehl)
    heute = date.today().isoformat()
    con.execute("UPDATE werte SET seit=?", (heute,))
    con.execute("UPDATE konten SET seit=COALESCE((SELECT MIN(datum) FROM buchungen b WHERE b.konto_id=konten.id OR b.ziel_konto_id=konten.id),?)", (heute,))
    con.execute("INSERT INTO kurse SELECT id, ?, COALESCE(kurs_eur, wert/100.0) FROM werte WHERE kurs_eur IS NOT NULL OR wert IS NOT NULL", (heute,))
    con.execute("INSERT INTO fix_preise SELECT id, MIN(naechste, ?), betrag FROM fixkosten", (heute,))
    con.execute("UPDATE buchungen SET sonder=1 WHERE kategorie_id=(SELECT id FROM kategorien WHERE name='Sonderzahlung' AND art='einnahme')")

    def neu(tabelle, **w):
        return con.execute(f"INSERT INTO {tabelle}({','.join(w)}) VALUES({','.join('?' * len(w))})", list(w.values())).lastrowid
    # Kosten für Wartung und Reparatur → je eine Reparatur, die Buchung bleibt als Zahlung
    for b in con.execute("""SELECT b.*, k.name kat FROM buchungen b JOIN kategorien k ON k.id=b.kategorie_id WHERE b.fahrzeug_id IS NOT NULL
            AND b.art='ausgabe' AND (k.name IN ('Fahrzeug: Wartung','Fahrzeug: Reparatur') OR b.id IN (SELECT buchung_id FROM service))
            AND b.id NOT IN (SELECT buchung_id FROM tankungen)""").fetchall():
        i = neu("reparaturen", fahrzeug_id=b["fahrzeug_id"], name=b["text"] or "Reparatur", datum=b["datum"], km=b["km"], notiz=b["notiz"],
                art="service" if b["kat"] == "Fahrzeug: Wartung" else "reparatur")
        con.execute("UPDATE buchungen SET reparatur_id=? WHERE id=?", (i, b["id"]))
        con.execute("UPDATE dateien SET reparatur_id=? WHERE buchung_id=?", (i, b["id"]))
    for s in con.execute("SELECT * FROM service").fetchall():
        r = con.execute("SELECT reparatur_id FROM buchungen WHERE id=?", (s["buchung_id"],)).fetchone() if s["buchung_id"] else None
        i = r[0] if r and r[0] else neu("reparaturen", fahrzeug_id=s["fahrzeug_id"], name=s["arbeit"], art="service", datum=s["datum"],
                                        km=s["km"], notiz=s["notiz"])
        neu("teile", reparatur_id=i, name=s["arbeit"], intervall_km=s["intervall_km"], intervall_monate=s["intervall_monate"], erledigt=s["erledigt"])
        con.execute("UPDATE dateien SET reparatur_id=? WHERE service_id=?", (i, s["id"]))
    con.execute("UPDATE dateien SET service_id=NULL")
    con.execute("DELETE FROM service")                    # Inhalt steht jetzt in reparaturen/teile; Tabelle bleibt leer bestehen


SCHRITT_3 = """
ALTER TABLE buchungen ADD COLUMN fremd INTEGER;
ALTER TABLE buchungen ADD COLUMN fremd_waehrung TEXT;
ALTER TABLE buchungen ADD COLUMN fremd_kurs REAL;
ALTER TABLE buchungen ADD COLUMN bank_id TEXT;
ALTER TABLE zahlungen ADD COLUMN bank_id TEXT;
CREATE INDEX i_buch_bank ON buchungen(bank_id);
CREATE INDEX i_buch_wert ON buchungen(wert_id);
"""

SCHRITT_4 = """
ALTER TABLE fahrzeuge ADD COLUMN fin TEXT;
ALTER TABLE fahrzeuge ADD COLUMN lack TEXT;
ALTER TABLE fahrzeuge ADD COLUMN baujahr TEXT;
ALTER TABLE fahrzeuge ADD COLUMN motor TEXT;
ALTER TABLE fahrzeuge ADD COLUMN kauf_datum TEXT;
ALTER TABLE fahrzeuge ADD COLUMN kauf_preis INTEGER;
ALTER TABLE fahrzeuge ADD COLUMN kauf_km INTEGER;
ALTER TABLE fahrzeuge ADD COLUMN verkauf_datum TEXT;
ALTER TABLE fahrzeuge ADD COLUMN verkauf_preis INTEGER;
ALTER TABLE fahrzeuge ADD COLUMN im_vermoegen INTEGER NOT NULL DEFAULT 0;
CREATE TABLE fahrzeug_werte(fahrzeug_id INTEGER NOT NULL REFERENCES fahrzeuge(id) ON DELETE CASCADE, datum TEXT NOT NULL,
  wert INTEGER NOT NULL, PRIMARY KEY(fahrzeug_id, datum));
"""

SCHRITT_5 = """
CREATE TABLE tankkarten(id INTEGER PRIMARY KEY, name TEXT NOT NULL, firma INTEGER NOT NULL DEFAULT 0, konto_id INTEGER REFERENCES konten(id) ON DELETE SET NULL,
  symbol TEXT, farbe TEXT, archiv INTEGER NOT NULL DEFAULT 0);
CREATE TABLE karten_rabatte(id INTEGER PRIMARY KEY, karte_id INTEGER NOT NULL REFERENCES tankkarten(id) ON DELETE CASCADE, je_liter INTEGER NOT NULL, marke TEXT, ab TEXT);
CREATE TABLE tankungen_neu(id INTEGER PRIMARY KEY, buchung_id INTEGER NOT NULL UNIQUE REFERENCES buchungen(id) ON DELETE CASCADE,
  fahrzeug_id INTEGER NOT NULL REFERENCES fahrzeuge(id), km INTEGER, ml INTEGER NOT NULL, preis INTEGER NOT NULL,
  voll INTEGER NOT NULL DEFAULT 1, ort TEXT, land TEXT, betreiber TEXT, rabatt INTEGER, karte_id INTEGER REFERENCES tankkarten(id) ON DELETE SET NULL);
INSERT INTO tankungen_neu(id,buchung_id,fahrzeug_id,km,ml,preis,voll,ort,land,betreiber) SELECT id,buchung_id,fahrzeug_id,km,ml,preis,voll,ort,land,betreiber FROM tankungen;
DROP TABLE tankungen;
ALTER TABLE tankungen_neu RENAME TO tankungen;
CREATE INDEX i_tank_fz ON tankungen(fahrzeug_id, km)
"""


def _schritt_5(con):
    """0.3 → 0.4: Tankkarten mit Rabatten; der km-Stand einer Tankung darf fehlen (dafür muss SQLite die Tabelle neu anlegen)."""
    n = con.execute("SELECT COUNT(*) FROM tankungen").fetchone()[0]
    for befehl in SCHRITT_5.split(";"):
        con.execute(befehl)
    if con.execute("SELECT COUNT(*) FROM tankungen").fetchone()[0] != n:
        raise RuntimeError("Die Tankungen ließen sich nicht vollständig übernehmen.")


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
""", _schritt_2, SCHRITT_3, SCHRITT_4, _schritt_5]

# Vermögenswerte: art → (Bezeichnung, Symbol, Farbe, hat Stückzahl und Kurs)
WERTARTEN = {"aktie": ("Aktie", "verlauf", "#2563eb", True), "etf": ("ETF / Fonds", "diagramm", "#7c3aed", True),
             "krypto": ("Krypto / Sonstiges mit Kurs", "blitz", "#d97706", True), "sache": ("Anderer Wert", "box", "#0f766e", False),
             "schuld": ("Kredit / Schulden", "ausgaben", "#dc2626", False)}

START_KATEGORIEN = [
    ("Gehalt", "einnahme", "gehalt", "#16a34a"), ("Sonderzahlung", "einnahme", "stern", "#0d9488"),
    ("Zivildienst / Bundesheer", "einnahme", "schild", "#65a30d"), ("Verkauf", "einnahme", "tag", "#65a30d"), ("Dividende", "einnahme", "verlauf", "#7c3aed"), ("Zinsen", "einnahme", "bank", "#2563eb"), ("Sonstige Einnahme", "einnahme", "geld", "#6b7280"),
    ("Wohnen", "ausgabe", "haus", "#2563eb"), ("Lebensmittel", "ausgabe", "einkauf", "#16a34a"),
    ("Essen gehen", "ausgabe", "essen", "#ea580c"), ("Versicherung", "ausgabe", "schild", "#0891b2"),
    ("Handy & Internet", "ausgabe", "wlan", "#7c3aed"), ("Abos & Mitgliedschaften", "ausgabe", "wiederholen", "#db2777"),
    ("Freizeit", "ausgabe", "spiel", "#d97706"), ("Kleidung", "ausgabe", "kleidung", "#be185d"),
    ("Gesundheit", "ausgabe", "arzt", "#dc2626"), ("Werkstatt & Hobby", "ausgabe", "werkzeug", "#92400e"),
    ("Reisen", "ausgabe", "flugzeug", "#0284c7"), ("Geschenke", "ausgabe", "geschenk", "#e11d48"),
    ("Sprit", "ausgabe", "zapfsaeule", "#b45309"), ("Fahrzeug: Kauf", "ausgabe", "auto", "#374151"),
    ("Fahrzeug: Wartung", "ausgabe", "tropfen", "#0f766e"), ("Fahrzeug: Reparatur", "ausgabe", "werkzeug", "#dc2626"),
    ("Fahrzeug: Zubehör", "ausgabe", "box", "#7c3aed"), ("Fahrzeug: Gebühren", "ausgabe", "rechnung", "#6b7280"),
    ("Vignette & Maut", "ausgabe", "karte", "#1d4ed8"), ("Sonstiges", "ausgabe", "tag", "#6b7280")]

HEIC = {".heic", ".heif"}
BILDENDUNGEN = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"} | HEIC


def heic_lesen(pfad):
    """iPhone-Foto als QImage oder None, wenn es sich nicht lesen lässt."""
    try:
        import pi_heif
        from PySide6.QtGui import QImage
        h = pi_heif.open_heif(str(pfad), convert_hdr_to_8bit=True)
        fmt = QImage.Format_RGBA8888 if h.mode == "RGBA" else QImage.Format_RGB888
        return QImage(bytes(h.data), h.size[0], h.size[1], h.stride, fmt).copy()
    except Exception:  # noqa: BLE001 – dann wird das Original unverändert übernommen
        return None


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
        if 0 < stand < len(MIGRATIONEN):         # vor dem Umbau eine Kopie der Datenbank zurücklegen
            kopie = sqlite3.connect(self.data_dir / f"daten.db.vor-schritt-{stand + 1}")
            self.con.backup(kopie)
            kopie.close()
        for i in range(stand, len(MIGRATIONEN)):
            m = MIGRATIONEN[i]
            if isinstance(m, str):
                self.con.executescript(f"BEGIN;{m};PRAGMA user_version={i + 1};COMMIT;")
                continue
            self.con.commit()
            iso, self.con.isolation_level = self.con.isolation_level, None
            self.con.execute("PRAGMA foreign_keys=OFF")
            self.con.execute("BEGIN")
            try:
                m(self.con)
                self.con.execute(f"PRAGMA user_version={i + 1}")
                self.con.execute("COMMIT")
            except Exception:
                self.con.execute("ROLLBACK")
                self.con.close()
                raise
            self.con.execute("PRAGMA foreign_keys=ON")
            self.con.isolation_level = iso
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
        """w: fahrzeug_id, datum, km (oder None), ml, preis (an der Säule), voll, ort, land, betreiber, betrag (bezahlt), rabatt, karte_id, konto_id, notiz."""
        fz = self.one("SELECT name FROM fahrzeuge WHERE id=?", (w["fahrzeug_id"],))
        ort = w.get("betreiber") or w.get("ort")
        b = dict(art="ausgabe", datum=w["datum"], betrag=w["betrag"], text=f"Tanken {fz['name']}" + (f" – {ort}" if ort else ""),
                 fahrzeug_id=w["fahrzeug_id"], km=w["km"], konto_id=w.get("konto_id"), notiz=w.get("notiz"),
                 **{k: w.get(k) for k in ("fremd", "fremd_waehrung", "fremd_kurs")})
        t = {k: w.get(k) for k in ("fahrzeug_id", "km", "ml", "preis", "ort", "land", "betreiber", "rabatt", "karte_id")}
        t["voll"] = int(w.get("voll", 1))
        with self.con:
            alt = self.one("SELECT t.buchung_id, t.karte_id, b.konto_id, b.anteil FROM tankungen t JOIN buchungen b ON b.id=t.buchung_id WHERE t.id=?", (tank_id,)) if tank_id else None
            if alt and alt["karte_id"] and alt["karte_id"] == w.get("karte_id"):
                b["konto_id"] = alt["konto_id"]     # selbe Karte: bleibt, wie es damals war
            else:
                b.update(self.zahlung(w.get("karte_id"), w.get("konto_id"), alt))
            if not alt:
                b["kategorie_id"] = self.kategorie("Sprit")
            bid = self._save("buchungen", b, alt["buchung_id"] if alt else None)
            t["buchung_id"] = bid
            self._save("tankungen", t, tank_id)
        return bid

    def zahlung(self, karte, konto, alt=None):
        """Felder der Buchung je nachdem, womit bezahlt wurde. Zahlt die Firma: eigener Anteil 0 und kein Konto. alt: bisherige Tankung samt Buchung"""
        k = self.one("SELECT * FROM tankkarten WHERE id=?", (karte,)) if karte else None
        if k and k["firma"]:
            return dict(konto_id=None, anteil=0)
        d = dict(konto_id=k["konto_id"] if k else konto)
        if alt and alt["karte_id"] and alt["anteil"] == 0:
            d["anteil"] = None                  # vorher hat die Firma bezahlt, jetzt nicht mehr
        return d

    def buchung_loeschen(self, ids):
        """Buchungen samt Tankung, Service und angehängten Dateien löschen."""
        ids = list(ids)
        q = ",".join("?" * len(ids))
        with self.con:                          # Belege einer Reparatur bleiben bei der Reparatur
            self.con.execute(f"UPDATE dateien SET buchung_id=NULL WHERE reparatur_id IS NOT NULL AND buchung_id IN ({q})", ids)
            pfade = [r["pfad"] for r in self.all(f"SELECT pfad FROM dateien WHERE buchung_id IN ({q})", ids)]
            self.con.execute(f"DELETE FROM buchungen WHERE id IN ({q})", ids)
        self._dateien_weg(pfade)

    def reparatur_loeschen(self, ids):
        """Reparaturen samt Teilen, Zahlungen und Dateien löschen."""
        ids = list(ids)
        q = ",".join("?" * len(ids))
        with self.con:
            pfade = [r["pfad"] for r in self.all(f"SELECT pfad FROM dateien WHERE reparatur_id IN ({q}) OR buchung_id IN "
                                                 f"(SELECT id FROM buchungen WHERE reparatur_id IN ({q}))", ids + ids)]
            self.con.execute(f"DELETE FROM buchungen WHERE reparatur_id IN ({q})", ids)
            self.con.execute(f"DELETE FROM reparaturen WHERE id IN ({q})", ids)
        self._dateien_weg(pfade)

    # ------------------------------------------------------------ Dateien (Belege, Fotos)
    def datei_hinzufuegen(self, quelle, verkleinern=True, **bezug):
        """Kopiert eine Datei in den Datenordner. Das Original bleibt unverändert. bezug: buchung_id/reparatur_id/fahrzeug_id."""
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
        bild = heic_lesen(quelle) if Path(quelle).suffix.lower() in HEIC else None
        if bild is None:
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
