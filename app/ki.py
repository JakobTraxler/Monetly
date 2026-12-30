"""Freiwillige KI: läuft nur auf diesem Computer (Ollama mit einem Bildmodell in einem eigenen Ordner, nichts wird installiert).

Fotos verlassen den Computer nicht. Ins Internet geht nur der einmalige Download beim Einrichten. Die KI liest nur; nachgerechnet wird in
belege.py, übernommen wird erst auf Klick. Aufbau und Ablauf sind aus Jakobs Quittly übernommen. Hat Quittly auf diesem Computer schon eine KI,
kann Monetly deren Programm und Modell mitbenutzen, ohne dort etwas zu ändern. Daten werden nie ausgetauscht.
"""
import atexit
import base64
import ctypes
import hashlib
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from .core import VERSION

RELEASE = "https://github.com/ollama/ollama/releases/latest/download/"
PORT = 11545
UA = f"Monetly/{VERSION}"
FENSTERLOS = 0x08000000 if sys.platform == "win32" else 0
# (Schlüssel, Name, Download in GB, Hinweis, braucht Grafikspeicher in GB)
MODELLE = [("qwen3-vl:2b-instruct", "Klein", 1.9, "läuft auch ohne Grafikkarte", 0), ("qwen3-vl:4b-instruct", "Mittel", 3.3, "gute Mischung aus Tempo und Genauigkeit", 5.5),
           ("qwen3-vl:8b-instruct", "Groß", 6.2, "am genauesten, braucht viel Grafikspeicher", 11.5)]


class KiFehler(Exception):
    """Mit verständlichem Text für den Benutzer."""


class Abbruch(Exception):
    pass


def ordner():
    if os.environ.get("MONETLY_KI_ORDNER"):
        return Path(os.environ["MONETLY_KI_ORDNER"])
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / "Monetly-KI"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/Monetly-KI"
    return Path.home() / ".local/share/monetly-ki"


def stand():
    try:
        return json.loads((ordner() / "stand.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def merken(**k):
    ordner().mkdir(parents=True, exist_ok=True)
    (ordner() / "stand.json").write_text(json.dumps(dict(stand(), **k), indent=1), encoding="utf-8")


# ------------------------------------------------------------------ KI von Quittly mitbenutzen (nur lesen, nie ändern oder löschen)
def quittly_ordner():
    if os.environ.get("QUITTLY_KI_ORDNER"):
        return Path(os.environ["QUITTLY_KI_ORDNER"])
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / "Quittly-KI"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/Quittly-KI"
    return Path.home() / ".local/share/quittly-ki"


def quittly_modell():
    """Modell der fertig eingerichteten KI von Quittly oder None"""
    try:
        s = json.loads((quittly_ordner() / "stand.json").read_text(encoding="utf-8"))
        return s["modell"] if s.get("fertig") and s.get("modell") and (quittly_ordner() / "modelle").is_dir() and _programm_in(quittly_ordner()) else None
    except (OSError, ValueError, KeyError, AttributeError):
        return None


def von_quittly():
    return stand().get("quelle") == "quittly"


def quittly_nutzen():
    """Auf die KI von Quittly umstellen. Eine eigene von Monetly wird dabei gelöscht, das spart den Platz."""
    if not quittly_modell():
        raise KiFehler("Die KI von Quittly ist nicht vollständig eingerichtet.")
    if not entfernen():
        raise KiFehler("Die bisherige KI ließ sich nicht löschen. Starte den Computer neu und versuche es nochmal.")
    merken(quelle="quittly", an=True)


def quelle():
    """Ordner, aus dem Programm und Modell kommen"""
    return quittly_ordner() if von_quittly() else ordner()


def modell():
    return quittly_modell() if von_quittly() else stand().get("modell")


def _programm_in(o):
    return next((p for p in (o / "programm" / n for n in ("ollama.exe", "ollama", "bin/ollama")) if p.is_file()), None)


def programm():
    return _programm_in(quelle())


def eingerichtet():
    return bool(quittly_modell()) if von_quittly() else bool(stand().get("fertig") and modell() and programm())


def aktiv():
    return eingerichtet() and stand().get("an", True)


# ------------------------------------------------------------------ Was kann dieser Computer?
def hardware():
    """dict(ram, vram, grafik, platte in GB, grund) – grund ist leer, wenn es klappen sollte"""
    h = dict(ram=0.0, vram=0.0, grafik="", platte=0.0, grund="")
    z = ordner()
    while not z.exists() and z != z.parent:
        z = z.parent
    try:
        h["platte"] = shutil.disk_usage(z).free / 1e9
        if sys.platform == "win32":
            class M(ctypes.Structure):
                _fields_ = [("l", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(f"a{i}", ctypes.c_ulonglong) for i in range(7)]
            m = M()
            m.l = ctypes.sizeof(M)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            h["ram"] = m.a0 / 1024 ** 3
        else:
            h["ram"] = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024 ** 3
    except (OSError, ValueError, AttributeError):
        pass
    if sys.platform == "darwin":
        if platform.machine() == "arm64":
            h.update(grafik="Apple-Chip", vram=h["ram"] * 0.6)
    else:
        for exe in ("nvidia-smi", r"C:\Windows\System32\nvidia-smi.exe"):
            try:
                r = subprocess.run([exe, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10, creationflags=FENSTERLOS)
                n, v = [x.strip() for x in r.stdout.strip().splitlines()[0].split(",")]
                h.update(grafik=n, vram=float(v) / 1024)
                break
            except (OSError, ValueError, IndexError, subprocess.SubprocessError):
                continue
    if 0 < h["ram"] < 7.5:
        h["grund"] = "Dieser Computer hat zu wenig Arbeitsspeicher (mindestens 8 GB)."
    elif sys.platform == "win32" and platform.machine().lower() in ("arm64", "aarch64"):
        h["grund"] = "Windows auf ARM wird noch nicht unterstützt."
    return h


def empfehlung(h):
    return [m[0] for m in MODELLE if h["vram"] >= m[4]][-1]


# ------------------------------------------------------------------ Laden
def _laden(url, ziel, melden, abbruch, versuche=6):
    """Datei laden, nach einer Unterbrechung an derselben Stelle weitermachen."""
    ziel.parent.mkdir(parents=True, exist_ok=True)
    teil, fehler = ziel.with_name(ziel.name + ".teil"), 0
    while True:
        da = teil.stat().st_size if teil.exists() else 0
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, **({"Range": f"bytes={da}-"} if da else {})})
            with urllib.request.urlopen(req, timeout=40) as r:
                if da and r.status != 206:
                    da = 0
                ges = da + int(r.headers.get("Content-Length") or 0)
                with open(teil, "ab" if da else "wb") as f:
                    while b := r.read(1 << 18):
                        if abbruch():
                            raise Abbruch()
                        f.write(b)
                        da += len(b)
                        fehler = 0
                        melden(da, ges)
            if ges and da < ges:
                raise OSError("Verbindung abgebrochen")
            os.replace(teil, ziel)
            return
        except urllib.error.HTTPError as e:
            if e.code == 416 and teil.exists():
                teil.unlink()
            elif e.code < 500 or fehler >= versuche:
                raise KiFehler(f"Der Download ist gerade nicht möglich (Fehler {e.code}).") from e
        except OSError as e:
            if e.errno == 28:
                raise KiFehler("Die Festplatte ist voll.") from e
            if fehler >= versuche:
                raise KiFehler("Keine Verbindung. Beim nächsten Versuch geht es dort weiter, wo es aufgehört hat.") from e
        fehler += 1
        _warten(min(2 ** fehler, 20), abbruch)


def _warten(sekunden, abbruch):
    for _ in range(int(sekunden * 5)):
        if abbruch():
            raise Abbruch()
        time.sleep(0.2)


def _pruefsumme(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def _entpacken(datei, ziel):
    """Archiv entpacken; nichts darf außerhalb des Zielordners landen."""
    neu = ziel.with_name(ziel.name + "_neu")
    shutil.rmtree(neu, ignore_errors=True)
    neu.mkdir(parents=True)
    if datei.suffix == ".zip":
        with zipfile.ZipFile(datei) as z:
            wurzel = neu.resolve()
            if any(wurzel not in (neu / n).resolve().parents and (neu / n).resolve() != wurzel for n in z.namelist()):
                raise KiFehler("Das geladene Paket ist nicht in Ordnung.")
            z.extractall(neu)
    else:
        with tarfile.open(datei) as t:
            t.extractall(neu, filter="data")
    shutil.rmtree(ziel, ignore_errors=True)
    os.replace(neu, ziel)


def einrichten(modell, melden, abbruch=lambda: False):
    """Programm und Modell laden. melden(text, anteil 0–1 oder None). Wirft KiFehler oder Abbruch."""
    o = ordner()
    o.mkdir(parents=True, exist_ok=True)
    if von_quittly():                           # ab jetzt wieder eine eigene
        dienst.stop()
        merken(quelle=None, fertig=False, modell=None)

    def gb(x):
        return f"{x / 1e9:.1f}".replace(".", ",")
    if not programm():
        name = {"darwin": "ollama-darwin.tgz", "win32": "ollama-windows-amd64.zip"}.get(sys.platform, "ollama-linux-amd64.tgz")
        melden("Programm wird geladen …", 0)
        with tempfile.TemporaryDirectory() as t:
            liste = Path(t) / "sha.txt"
            _laden(RELEASE + "sha256sum.txt", liste, lambda *_: None, abbruch)
            m = re.search(r"([0-9a-fA-F]{64})\s+\*?(?:\./)?" + re.escape(name) + r"\s*$", liste.read_text(errors="replace"), re.M)
        if not m:
            raise KiFehler("Die Prüfsumme des Programms fehlt, darum wurde aus Sicherheitsgründen abgebrochen.")
        d, sha = o / name, m[1].lower()
        if stand().get("sha") != sha:           # angefangener Download einer älteren Version
            d.with_name(d.name + ".teil").unlink(missing_ok=True)
        merken(sha=sha)
        _laden(RELEASE + name, d, lambda a, b: melden(f"Programm wird geladen: {gb(a)} von {gb(b)} GB", a / b if b else None), abbruch)
        melden("Download wird geprüft …", None)
        if _pruefsumme(d) != sha:
            d.unlink(missing_ok=True)
            raise KiFehler("Der Download ist beschädigt. Bitte noch einmal starten.")
        melden("Programm wird entpackt …", None)
        _entpacken(d, o / "programm")
        d.unlink(missing_ok=True)
        if not programm():
            raise KiFehler("Im geladenen Paket fehlt das Programm.")
        if sys.platform != "win32":
            programm().chmod(0o755)
    melden("Modell wird geladen …", 0)
    dienst.start()
    fehler, soll = 0, next((x[2] for x in MODELLE if x[0] == modell), 0) * 1e9
    while True:
        teile, fertig = {}, False
        try:
            for z in dienst.strom("/api/pull", dict(model=modell, stream=True), 120):
                if abbruch():
                    raise Abbruch()
                if z.get("error"):
                    raise KiFehler(f"Das Modell ließ sich nicht laden: {z['error']}")
                if z.get("total"):
                    teile[z.get("digest")] = (z.get("completed") or 0, z["total"])
                    a, b = sum(x[0] for x in teile.values()), max(sum(x[1] for x in teile.values()), soll)
                    melden(f"Modell wird geladen: {gb(a)} von {gb(b)} GB", a / b)
                    fehler = 0
                fertig = fertig or z.get("status") == "success"
            if fertig:
                break
            raise OSError("unterbrochen")
        except (OSError, ValueError) as e:
            fehler += 1
            if fehler > 6:
                raise KiFehler("Keine Verbindung. Beim nächsten Versuch geht es dort weiter, wo es aufgehört hat.") from e
            _warten(min(2 ** fehler, 20), abbruch)
    alt = stand().get("modell")
    merken(fertig=True, modell=modell, an=True)
    if alt and alt != modell:
        try:
            dienst.ruf("/api/delete", dict(model=alt), 30, "DELETE")
        except KiFehler:
            pass


def entfernen():
    """Eigenes Programm und Modell restlos löschen, die KI von Quittly bleibt immer. → True, wenn der Ordner weg ist"""
    dienst.stop()
    for _ in range(10):
        shutil.rmtree(ordner(), ignore_errors=True)
        if not ordner().exists():
            return True
        time.sleep(0.4)
    return False


# ------------------------------------------------------------------ Dienst
class Dienst:
    """Startet das KI-Programm nur bei Bedarf, nur für diesen Computer erreichbar, und beendet es mit Monetly."""

    def __init__(self):
        self.p, self.port, self.sperre = None, PORT, threading.RLock()
        self.offen, self.zuletzt = 0, 0.0

    def frage(self, daten, timeout):
        """Eine Frage stellen. Die KI von Quittly wird danach bald wieder freigegeben, damit Quittly sie ändern oder löschen kann."""
        self.offen += 1
        try:
            self.start()
            return self.ruf("/api/chat", daten, timeout)
        finally:
            self.offen -= 1
            self.zuletzt = time.time()
            if von_quittly():
                t = threading.Timer(120, self._ruhe)
                t.daemon = True
                t.start()

    def _ruhe(self):
        if not self.offen and time.time() - self.zuletzt >= 119:
            self.stop()

    def start(self):
        with self.sperre:
            if self.p is not None and self.p.poll() is None:
                return
            exe = programm()
            if not exe:
                raise KiFehler("Die KI ist nicht eingerichtet.")
            with socket.socket() as s:                       # freien Anschluss nehmen
                try:
                    s.bind(("127.0.0.1", PORT))
                except OSError:
                    s.close()
                    s = socket.socket()
                    s.bind(("127.0.0.1", 0))
                self.port = s.getsockname()[1]
                s.close()
            env = dict(os.environ, OLLAMA_HOST=f"127.0.0.1:{self.port}", OLLAMA_MODELS=str(quelle() / "modelle"), OLLAMA_NOPRUNE="1", OLLAMA_KEEP_ALIVE="3m", OLLAMA_NUM_PARALLEL="1",
                       OLLAMA_MAX_LOADED_MODELS="1", OLLAMA_CONTEXT_LENGTH="4096")
            with open(ordner() / "protokoll.txt", "wb") as log:
                self.p = subprocess.Popen([str(exe), "serve"], env=env, stdout=log, stderr=log, stdin=subprocess.DEVNULL, cwd=str(exe.parent), creationflags=FENSTERLOS)
            ende = time.time() + 45
            while time.time() < ende:
                if self.p.poll() is not None:
                    raise KiFehler("Das KI-Programm ist gleich wieder beendet worden. Ist dein Betriebssystem aktuell?")
                try:
                    self.ruf("/api/version", None, 3)
                    return
                except KiFehler:
                    time.sleep(0.3)
            self.stop()
            raise KiFehler("Das KI-Programm startet nicht.")

    def stop(self):
        p, self.p = self.p, None                # ohne Sperre: soll auch während des Startens gehen
        if p is None or p.poll() is not None:
            return
        try:
            if sys.platform == "win32":         # auch die Unterprozesse, die das Modell halten
                subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True, timeout=10, creationflags=FENSTERLOS)
            else:
                p.terminate()
            p.wait(8)
        except (OSError, subprocess.SubprocessError):
            p.kill()

    def _oeffnen(self, pfad, daten, timeout, art=None):
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{pfad}", method=art or ("GET" if daten is None else "POST"),
                                   data=None if daten is None else json.dumps(daten).encode(), headers={"Content-Type": "application/json"})
        return urllib.request.build_opener(urllib.request.ProxyHandler({})).open(r, timeout=timeout)       # nie über einen Proxy

    def ruf(self, pfad, daten, timeout=300, art=None):
        try:
            with self._oeffnen(pfad, daten, timeout, art) as r:
                t = r.read()
                return json.loads(t) if t.strip() else {}
        except urllib.error.HTTPError as e:
            t = e.read().decode("utf-8", "replace")[:200]
            raise KiFehler("Zu wenig Speicher für dieses Modell. Nimm ein kleineres." if "memory" in t.lower() else f"KI-Fehler: {t}") from e
        except (OSError, ValueError) as e:
            raise KiFehler("Die KI hat nicht geantwortet.") from e

    def strom(self, pfad, daten, timeout):
        with self._oeffnen(pfad, daten, timeout) as r:
            for z in r:
                if z.strip():
                    yield json.loads(z)


dienst = Dienst()
atexit.register(dienst.stop)

# ------------------------------------------------------------------ Fragen
_S, _Z = {"type": "string"}, {"type": ["number", "null"]}
SCHEMA = {"type": "object", "properties": {"art": {"type": "string", "enum": ["tankbeleg", "tacho", "anderes"]}, "datum": _S, "liter": _S, "preis_pro_liter": _S, "betrag": _S,
                                           "waehrung": _S, "tankstelle": _S, "ort": _S, "km_stand": _Z}}
SCHEMA["required"] = list(SCHEMA["properties"])
FRAGE = """Das Bild zeigt einen Tankbeleg, eine Zapfsäule oder den Tacho eines Fahrzeugs. Lies nur ab, was wirklich zu sehen ist, und rate nie.
art: "tankbeleg" bei Beleg oder Zapfsäule, "tacho" beim Armaturenbrett, sonst "anderes".
Schreibe liter, preis_pro_liter und betrag Zeichen für Zeichen ab, mit Komma und allen Nachkommastellen, zum Beispiel "38,57", "1,519", "58,59".
liter: getankte Menge. preis_pro_liter: Preis für einen Liter. betrag: Gesamtbetrag. waehrung: EUR, CZK …
datum: Datum des Belegs als TT.MM.JJJJ. tankstelle: Name der Kette. ort: nur der Ortsname.
km_stand: der Gesamt-Kilometerstand als ganze Zahl, nicht Tageskilometer (trip), Reichweite, Uhrzeit oder Temperatur.
Was nicht zu sehen ist: leerer Text, bei km_stand null."""


def beleg_lesen(bild):
    """Ein vorbereitetes JPG lesen lassen → rohe Antwort als dict"""
    return _fragen(dict(role="user", content=FRAGE, images=[base64.b64encode(Path(bild).read_bytes()).decode()]), SCHEMA, 400)


# Kurze Erklärung zu den mitgelieferten Kategorien; eigene Kategorien gehen nur mit ihrem Namen an die KI
HINWEISE = {"Wohnen": "Miete, Strom, Heizung, Möbel", "Lebensmittel": "Supermarkt, Bäckerei, Fleischerei, Drogerie", "Essen gehen": "Restaurant, Gasthaus, Imbiss, Bar",
            "Versicherung": "Versicherungen", "Handy & Internet": "Mobilfunk, Internetanschluss", "Abos & Mitgliedschaften": "Streaming, Software, Vereine, Fitnessstudio",
            "Freizeit": "Kino, Sport, Ausflüge, Eintritte, Spiele", "Kleidung": "Mode, Schuhe", "Gesundheit": "Arzt, Apotheke, Brille, Therapie", "Werkstatt & Hobby": "Baumarkt, Werkzeug, Elektronik",
            "Reisen": "Hotel, Flug, Bahn, Urlaub", "Geschenke": "Blumen, Geschenkladen", "Sprit": "Tankstelle", "Fahrzeug: Kauf": "Kauf eines Autos", "Fahrzeug: Wartung": "Service, Reifen, Autowäsche",
            "Fahrzeug: Reparatur": "Autowerkstatt", "Fahrzeug: Zubehör": "Autoteile", "Fahrzeug: Gebühren": "Parken, Zulassung", "Vignette & Maut": "Autobahn", "Sonstiges": "nur wenn sonst nichts passt"}


def umsaetze_sortieren(texte, kategorien, art="ausgabe"):
    """Banktexte einordnen (höchstens etwa 10 auf einmal). → rohe Liste [dict(nr, name, kategorie)], geprüft wird in bankimport.ki_pruefen"""
    zeile = {"type": "object", "properties": {"nr": {"type": "integer"}, "name": _S, "kategorie": {"type": "string", "enum": [*kategorien, "unklar"]}}, "required": ["nr", "name", "kategorie"]}
    schema = {"type": "object", "properties": {"zeilen": {"type": "array", "items": zeile}}, "required": ["zeilen"]}
    frage = (f"Das sind {'Einnahmen' if art == 'einnahme' else 'Ausgaben'} von einem privaten Bankkonto in Österreich. Gib für jede Zeile an:\n"
             "nr: die Nummer der Zeile.\n"
             "name: nur der Name des Geschäfts oder der Person, genau wie im Text, ohne Nummern, Datum, Ort und Bankkürzel.\n"
             "kategorie: überlege, was das Geschäft verkauft, und nimm die passendste aus dieser Liste. Bist du nicht sicher, nimm \"unklar\".\n"
             + "".join(f"- {k}" + (f" ({HINWEISE[k]})" if k in HINWEISE else "") + "\n" for k in kategorien) + "\nZeilen:\n"
             + "\n".join(f"{i}: {t}" for i, t in enumerate(texte, 1)))
    a = _fragen(dict(role="user", content=frage), schema, 80 * len(texte) + 100).get("zeilen")
    return a if isinstance(a, list) else []


def _fragen(nachricht, schema, laenge):
    a = dienst.frage(dict(model=modell(), stream=False, format=schema, options=dict(temperature=0, num_ctx=4096, num_predict=laenge), messages=[nachricht]), 420)
    try:
        d = json.loads((a.get("message") or {}).get("content") or "")
        if isinstance(d, dict):
            return d
    except ValueError:
        pass
    raise KiFehler("Die KI hat keine brauchbare Antwort gegeben.")
