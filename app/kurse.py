"""Kurse für Aktien und ETFs aus dem Internet.

Quelle: Yahoo Finance (inoffiziell, ohne Zusage – kann sich jederzeit ändern), Währungen: frankfurter.dev (Referenzkurse).
Alles hier steckt hinter suchen() und kurs(); für eine andere Quelle nur diese beiden ersetzen. Fällt sie aus, bleibt der letzte
Kurs mit seinem Datum stehen und Kurse lassen sich von Hand eintragen. Übertragen wird nur Suchbegriff bzw. Kürzel, nie Stückzahlen.
"""
import json
import urllib.parse
import urllib.request
from datetime import date, datetime

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Monetly"
TYPEN = {"EQUITY": "Aktie", "ETF": "ETF", "MUTUALFUND": "Fonds", "CRYPTOCURRENCY": "Krypto", "INDEX": "Index", "CURRENCY": "Währung",
         "FUTURE": "Rohstoff"}


def _json(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"}), timeout=12) as r:
        return json.loads(r.read().decode("utf-8"))


def suchen(text):
    q = urllib.parse.urlencode(dict(q=text, quotesCount=12, newsCount=0, lang="de-DE", region="AT"))
    return treffer(_json(f"https://query1.finance.yahoo.com/v1/finance/search?{q}"))


def treffer(d):
    return [dict(kuerzel=x["symbol"], name=x.get("longname") or x.get("shortname") or x["symbol"], boerse=x.get("exchDisp") or x.get("exchange") or "",
                 typ=TYPEN.get(x.get("quoteType"), "")) for x in d.get("quotes", []) if x.get("symbol")]


def kurs(kuerzel):
    """→ dict(kurs, waehrung, kurs_eur, kurs_zeit)"""
    k = auswerten(_json(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(kuerzel)}?range=5d&interval=1d"))
    k["kurs_eur"] = k["kurs"] * in_euro(k["waehrung"])
    return k


def auswerten(d):
    e = ((d.get("chart") or {}).get("result") or [None])[0]
    m = (e or {}).get("meta") or {}
    p, w = m.get("regularMarketPrice"), m.get("currency")
    if not p or not w:
        raise ValueError("Kein Kurs gefunden")
    if w in ("GBp", "GBX"):                     # Londoner Kurse stehen in Pence
        p, w = p / 100, "GBP"
    t = m.get("regularMarketTime")
    return dict(kurs=float(p), waehrung=w, kurs_zeit=(datetime.fromtimestamp(t) if t else datetime.now()).isoformat(timespec="minutes"))


_raten = {}


def in_euro(w):
    """Wie viele Euro ist eine Einheit der Währung wert?"""
    if w == "EUR":
        return 1.0
    k = (w, date.today())
    if k not in _raten:
        _raten[k] = float(_json(f"https://api.frankfurter.dev/v1/latest?base={urllib.parse.quote(w)}&symbols=EUR")["rates"]["EUR"])
    return _raten[k]


def alle_laden(kuerzel):
    """[(id, kürzel)] → ({id: kurs}, [fehlgeschlagene kürzel]) – ein Ausfall stoppt die anderen nicht."""
    gut, schlecht = {}, []
    for i, s in kuerzel:
        try:
            gut[i] = kurs(s)
        except Exception:  # noqa: BLE001
            schlecht.append(s)
    return gut, schlecht


# ---------------------------------------------------------------- Hintergrund
class _Bote(QObject):
    gut = Signal(object)
    schlecht = Signal(str)


class _Lauf(QRunnable):
    def __init__(self, fn, bote):
        super().__init__()
        self.fn, self.bote = fn, bote

    def run(self):
        try:
            try:
                self.bote.gut.emit(self.fn())
            except RuntimeError:
                raise
            except Exception as e:  # noqa: BLE001
                t = str(e).lower()
                self.bote.schlecht.emit("Zu viele Abfragen, bitte später nochmal." if "429" in t else
                                        "Kein Kurs gefunden." if "kein kurs" in t or "404" in t else "Die Kursquelle ist gerade nicht erreichbar.")
        except RuntimeError:                    # Fenster inzwischen geschlossen
            pass


def im_hintergrund(besitzer, fn, gut, schlecht):
    b = _Bote(besitzer)                         # verschwindet mit dem Fenster, dann kommt auch keine Antwort mehr an
    b.gut.connect(gut)
    b.schlecht.connect(schlecht)
    QThreadPool.globalInstance().start(_Lauf(fn, b))
