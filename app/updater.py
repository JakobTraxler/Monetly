"""Updates über GitHub-Releases (JakobTraxler/Monetly).

Beim Start wird höchstens einmal am Tag nachgesehen. Eine neue Version wird im Hintergrund geladen und geprüft (Größe und
SHA-256 von GitHub). Installiert wird erst, wenn man in der Seitenleiste auf „Version … installieren“ klickt.
Das funktioniert nur, solange das Repository öffentlich ist.
"""
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
import urllib.request
from datetime import date
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QUrl, Signal
from PySide6.QtGui import QDesktopServices

from .core import VERSION

REPO = "JakobTraxler/Monetly"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES = f"https://github.com/{REPO}/releases"
UA = f"Monetly/{VERSION} (Update-Pruefung)"
SETUP = "Monetly-Setup.exe"
DMG = {True: "Monetly-Mac-AppleSilicon.dmg", False: "Monetly-Mac-Intel.dmg"}


def mac_ist_apple():
    """Hat dieser Mac einen Apple-Chip? Auch dann True, wenn gerade die Intel-Version läuft (Rosetta)."""
    if platform.machine().lower() in ("arm64", "aarch64"):
        return True
    try:
        r = subprocess.run(["/usr/sbin/sysctl", "-n", "hw.optional.arm64"], capture_output=True, text=True, timeout=3)
        return r.stdout.strip() == "1"
    except (OSError, subprocess.SubprocessError):
        return False


def dateiname():
    """Welche Datei aus dem Release zu diesem Computer gehört (None: keine)"""
    return SETUP if sys.platform == "win32" else DMG[mac_ist_apple()] if sys.platform == "darwin" else None


def vtuple(v):
    t = [int(x) for x in re.findall(r"\d+", v or "")[:4]]
    return tuple(t + [0] * (4 - len(t)))


def is_newer(remote, local=VERSION):
    return vtuple(remote) > vtuple(local)


def neueste(timeout=15):
    """Neuestes Release: dict(version, notes, url, setup={url,size,sha} oder None)."""
    req = urllib.request.Request(API, headers={"User-Agent": UA, "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return auswerten(json.loads(r.read().decode("utf-8")))


def auswerten(d, name=None):
    name = name or dateiname()
    a = next((x for x in d.get("assets", []) if x["name"] == name), None)
    sha = (a or {}).get("digest") or ""
    return dict(version=(d.get("tag_name") or "").lstrip("vV"), notes=d.get("body") or "", url=d.get("html_url") or RELEASES,
                setup=dict(name=name, url=a["browser_download_url"], size=a["size"], sha=sha[7:] if sha.startswith("sha256:") else "") if a else None)


def ziel(info):
    return Path(tempfile.gettempdir()) / "Monetly-Update" / ".".join(map(str, vtuple(info["version"]))) / info["setup"]["name"]


def geprueft(pfad, setup):
    """Ist die Datei vollständig und unverändert?"""
    try:
        if pfad.stat().st_size != setup["size"]:
            return False
        if not setup["sha"]:
            return True
        h = hashlib.sha256()
        with open(pfad, "rb") as f:
            while block := f.read(1 << 20):
                h.update(block)
        return h.hexdigest() == setup["sha"]
    except OSError:
        return False


def laden(info, fortschritt=lambda p: None):
    """Installer laden (oder schon geladenen verwenden) → Pfad. Fehler, wenn die Prüfung nicht passt."""
    s, z = info["setup"], ziel(info)
    if geprueft(z, s):
        return z
    if not s["url"].startswith(f"https://github.com/{REPO}/releases/download/"):
        raise ValueError("Unerwartete Download-Adresse")
    z.parent.mkdir(parents=True, exist_ok=True)
    teil = z.with_suffix(".teil")
    with urllib.request.urlopen(urllib.request.Request(s["url"], headers={"User-Agent": UA}), timeout=30) as r, open(teil, "wb") as f:
        da = 0
        while block := r.read(256 * 1024):
            f.write(block)
            da += len(block)
            fortschritt(min(99, da * 100 // max(s["size"], 1)))
    if not geprueft(teil, s):
        teil.unlink(missing_ok=True)
        raise ValueError("Die geladene Datei ist unvollständig oder beschädigt")
    os.replace(teil, z)
    return z


def fehlertext(e):
    t = str(e).lower()
    if "404" in t:
        return "Auf GitHub ist noch keine Version veröffentlicht (oder das Repository ist privat)."
    if "403" in t or "rate limit" in t:
        return "GitHub hat zu viele Anfragen gezählt. In einer Stunde klappt es wieder."
    if "ssl" in t or "certificate" in t:
        return "Die sichere Verbindung zu GitHub hat nicht geklappt. Oft liegt das am Virenscanner oder Firmennetz."
    if any(k in t for k in ("getaddrinfo", "name or service", "name resolution", "timed out", "timeout", "11001", "refused")):
        return "Keine Verbindung zu GitHub. Bitte Internet prüfen und später nochmal versuchen."
    return f"Das Update hat nicht geklappt: {e}"


class _Lauf(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        self.fn()


class Updater(QObject):
    """Zustand für die Oberfläche: '', 'suche', 'laedt', 'bereit', 'neu' (kein Installer für dieses System), 'aktuell', 'fehler'."""
    geaendert = Signal()
    _melden = Signal(str, object)

    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.config, self.stand, self.info, self.prozent, self.text, self.datei = config, "", None, 0, "", None
        self._melden.connect(self._setzen)

    def automatisch(self):
        return bool(self.config.get("update_auto", True))

    def beim_start(self):
        if self.automatisch() and (self.config.get("update_zuletzt") != date.today().isoformat() or self.config.get("update_offen")):
            self.suchen()

    def suchen(self):
        if self.stand in ("suche", "laedt"):
            return
        self._setzen("suche", None)
        QThreadPool.globalInstance().start(_Lauf(self._arbeit))

    def _arbeit(self):
        try:
            info = neueste()
            if not is_newer(info["version"]):
                return self._sicher("aktuell", info)
            if not info["setup"] or not getattr(sys, "frozen", False):
                return self._sicher("neu", info)
            self._sicher("laedt", info)
            pfad = laden(info, lambda p: self._sicher("prozent", p))
            self._sicher("bereit", pfad)
        except Exception as e:  # noqa: BLE001 – jede Störung wird als verständlicher Text gezeigt
            self._sicher("fehler", fehlertext(e))

    def _sicher(self, stand, wert):
        try:
            self._melden.emit(stand, wert)
        except RuntimeError:                  # Fenster wurde inzwischen geschlossen
            pass

    def _setzen(self, stand, wert):
        if stand == "prozent":
            if wert == self.prozent:
                return
            self.prozent = wert
        else:
            self.stand = stand
            if stand in ("aktuell", "neu", "laedt"):
                self.info = wert
                self.config.set("update_zuletzt", date.today().isoformat())
                self.config.set("update_offen", stand != "aktuell")
            elif stand == "bereit":
                self.datei = wert
            elif stand == "fehler":
                self.text = wert
        self.geaendert.emit()

    def seite_oeffnen(self):
        QDesktopServices.openUrl(QUrl((self.info or {}).get("url") or RELEASES))

    def installieren(self):
        """Windows: Installer starten, er schließt Monetly und startet es neu. Mac: das geladene Abbild öffnen. True, wenn es geklappt hat."""
        if self.stand != "bereit" or not geprueft(self.datei, self.info["setup"]):
            self._setzen("fehler", "Die geladene Datei fehlt oder ist beschädigt. Bitte nochmal suchen.")
            return False
        if sys.platform == "darwin":
            return subprocess.run(["/usr/bin/open", str(self.datei)], check=False).returncode == 0
        subprocess.Popen([str(self.datei), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"], close_fds=True,
                         creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
        return True
