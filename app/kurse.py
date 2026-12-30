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


def tageskurs(waehrung, tag):
    """Wie viel Fremdwährung ein Euro am Tag wert war (Referenzkurs der EZB, am Wochenende der vom Freitag). → (kurs, datum)"""
    d = _json(f"https://api.frankfurter.dev/v1/{tag}?base=EUR&symbols={urllib.parse.quote(waehrung)}")
    return float(d["rates"][waehrung]), d["date"]


def historie(kuerzel, von):
    """Tageskurse in Euro ab einem Datum: [(datum, kurs_eur)]. Fremdwährungen mit dem Umrechnungskurs des jeweiligen Tages."""
    a = int(datetime.combine(date.fromisoformat(von), datetime.min.time()).timestamp())
    e = int(datetime.now().timestamp()) + 86400
    w, rows = historie_auswerten(_json(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(kuerzel)}?period1={a}&period2={e}&interval=1d"))
    if w == "EUR" or not rows:
        return rows
    r = _json(f"https://api.frankfurter.dev/v1/{rows[0][0]}..?base={urllib.parse.quote(w)}&symbols=EUR")["rates"]
    return umrechnen(rows, sorted((d, float(x["EUR"])) for d, x in r.items()))


def historie_auswerten(d):
    e = ((d.get("chart") or {}).get("result") or [None])[0] or {}
    w = (e.get("meta") or {}).get("currency")
    zu = (((e.get("indicators") or {}).get("quote") or [{}])[0]).get("close") or []
    f = 100 if w in ("GBp", "GBX") else 1
    rows = [(datetime.fromtimestamp(t).date().isoformat(), x / f) for t, x in zip(e.get("timestamp") or [], zu) if x]
    return ("GBP" if f == 100 else w), sorted(dict(rows).items())


def umrechnen(rows, raten):
    """Jeden Kurs mit der letzten bekannten Rate davor umrechnen (am Wochenende gibt es keine neue)."""
    from bisect import bisect_right
    tage = [r[0] for r in raten]
    return [(d, x * raten[max(bisect_right(tage, d) - 1, 0)][1]) for d, x in rows]


def alle_laden(liste):
    """[(id, kürzel, historie ab oder None)] → ({id: (kurs, historie)}, [fehlgeschlagene kürzel]) – ein Ausfall stoppt die anderen nicht."""
    gut, schlecht = {}, []
    for i, s, ab in liste:
        try:
            k = kurs(s)
        except Exception:  # noqa: BLE001
            schlecht.append(s)
            continue
        try:
            h = historie(s, ab) if ab else []
        except Exception:  # noqa: BLE001 – ohne alte Kurse geht es auch
            h = []
        gut[i] = (k, h)
    return gut, schlecht


def ist_isin(text):
    """Prüft Aufbau und Prüfziffer einer ISIN (z. B. IE00B4L5Y983)."""
    t = text.replace(" ", "").upper()
    if len(t) != 12 or not t[:2].isalpha() or not t[:11].isalnum() or not t[11].isdigit():
        return False
    z = "".join(str(int(c, 36)) for c in t)
    s = sum(sum(divmod(int(c) * (2 if i % 2 else 1), 10)) for i, c in enumerate(reversed(z)))
    return s % 10 == 0


# ---------------------------------------------------------------- Hintergrund
class _Bote(QObject):
    gut = Signal(object)
    schlecht = Signal(str)


class _Lauf(QRunnable):
    def __init__(self, fn, bote, eigener_text=False):
        super().__init__()
        self.fn, self.bote, self.eigener_text = fn, bote, eigener_text

    def run(self):
        try:
            try:
                self.bote.gut.emit(self.fn())
            except RuntimeError:
                raise
            except Exception as e:  # noqa: BLE001
                t = str(e).lower()
                self.bote.schlecht.emit(str(e) if self.eigener_text else "Zu viele Abfragen, bitte später nochmal." if "429" in t else
                                        "Kein Kurs gefunden." if "kein kurs" in t or "404" in t else "Die Kursquelle ist gerade nicht erreichbar.")
        except RuntimeError:                    # Fenster inzwischen geschlossen
            pass


def im_hintergrund(besitzer, fn, gut, schlecht, eigener_text=False):
    """fn läuft nebenher; gut(ergebnis) oder schlecht(text) danach im Hauptprogramm. eigener_text: Fehlertext von fn selbst zeigen."""
    b = _Bote(besitzer)                         # verschwindet mit dem Fenster, dann kommt auch keine Antwort mehr an
    b.gut.connect(gut)
    b.schlecht.connect(schlecht)
    QThreadPool.globalInstance().start(_Lauf(fn, b, eigener_text))
