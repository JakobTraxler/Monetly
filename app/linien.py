"""Liniendiagramm mit echter Zeitachse: Linien hervorheben, vergleichen, einzelne Punkte anklicken."""
from datetime import date

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QToolTip, QWidget

from . import theme as T
from .core import MON_KURZ, datum
from .widgets import nette_schritte

GRAU = "#c3c8d0"


class Linien(QWidget):
    """linien: [dict(key, name, farbe, punkte=[(iso, wert|None)], breit=False, flaeche=False)]
    punkte: [dict(id, datum, wert, farbe, text)] – runde Marken, z. B. eigene Tankungen.
    gewaehlt: Schlüssel, die farbig bleiben; alle anderen werden grau. Leer = alle in Farbe."""
    linie_geklickt = Signal(object, bool)          # Schlüssel oder None, Strg gedrückt
    punkt_geklickt = Signal(object)

    def __init__(self, hoehe=240):
        super().__init__()
        self.setMinimumHeight(hoehe)
        self.setMouseTracking(True)
        self.linien, self.punkte, self.gewaehlt, self.fmt, self.leer = [], [], set(), str, "Noch keine Daten"
        self.x_maus = None
        self._lage = None

    def setzen(self, linien, fmt=str, punkte=(), gewaehlt=(), leer="Noch keine Daten"):
        self.linien, self.punkte, self.fmt, self.leer = [z for z in linien if any(w is not None for _d, w in z["punkte"])], list(punkte), fmt, leer
        self.gewaehlt = set(gewaehlt) & {z["key"] for z in self.linien}
        self.x_maus = None
        self.update()

    # ------------------------------------------------------------ Zeichnen
    def _rechnen(self, fm):
        werte = [w for z in self.linien for _d, w in z["punkte"] if w is not None] + [p["wert"] for p in self.punkte]
        tage = [date.fromisoformat(d).toordinal() for z in self.linien for d, _w in z["punkte"]] + [date.fromisoformat(p["datum"]).toordinal() for p in self.punkte]
        if not werte:
            return None
        achse = nette_schritte(min(werte), max(werte))
        links = max(fm.horizontalAdvance(self.fmt(a)) for a in achse) + 12
        r = QRectF(links, 26, self.width() - links - 10, self.height() - 50)
        a, b = min(tage), max(max(tage), min(tage) + 1)
        lo, hi = achse[0], achse[-1]
        return dict(r=r, achse=achse, a=a, b=b, x=lambda d: r.left() + (date.fromisoformat(d).toordinal() - a) / (b - a) * r.width(),
                    y=lambda v: r.bottom() - (v - lo) / (hi - lo) * r.height())

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        f = QFont(self.font())
        f.setPixelSize(11)
        p.setFont(f)
        fm = p.fontMetrics()
        la = self._lage = self._rechnen(fm)
        if not la:
            p.setPen(QColor(T.d("#9ca3af")))
            p.drawText(self.rect(), Qt.AlignCenter, self.leer)
            return
        r = la["r"]
        x = 0
        for z in [z for z in self.linien if not self.gewaehlt or z["key"] in self.gewaehlt]:
            n = fm.elidedText(z["name"], Qt.ElideRight, 190)
            if x + 32 + fm.horizontalAdvance(n) > self.width():
                p.setPen(QColor(T.d("#9ca3af")))
                p.drawText(QPointF(x, 12), "…")
                break
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T.c(z["farbe"])))
            p.drawRoundedRect(QRectF(x, 3, 10, 10), 3, 3)
            p.setPen(QColor(T.d("#4b5563")))
            p.drawText(QPointF(x + 15, 12), n)
            x += 32 + fm.horizontalAdvance(n)
        for a in la["achse"]:
            p.setPen(QPen(QColor(T.d("#c9cdd4" if a == 0 else "#eceef2")), 1))
            p.drawLine(QPointF(r.left(), la["y"](a)), QPointF(r.right(), la["y"](a)))
            p.setPen(QColor(T.d("#9ca3af")))
            p.drawText(QRectF(0, la["y"](a) - 8, r.left() - 8, 16), Qt.AlignRight | Qt.AlignVCenter, self.fmt(a))
        self._zeitachse(p, la)
        for z in sorted(self.linien, key=lambda z: (z["key"] in self.gewaehlt, z.get("breit", False))):
            an = not self.gewaehlt or z["key"] in self.gewaehlt
            c = QColor(T.c(z["farbe"]) if an else T.d(GRAU))
            pfad, offen, pts = QPainterPath(), False, []
            for d, w in z["punkte"]:
                if w is None:
                    offen = False
                    continue
                q = QPointF(la["x"](d), la["y"](w))
                pfad.lineTo(q) if offen else pfad.moveTo(q)
                offen = True
                pts.append(q)
            if z.get("flaeche") and len(pts) > 1:
                fl = QPainterPath(pfad)
                fl.lineTo(pts[-1].x(), r.bottom())
                fl.lineTo(pts[0].x(), r.bottom())
                fl.closeSubpath()
                h = QColor(c)
                h.setAlpha(26)
                p.fillPath(fl, h)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(c, 2.4 if an and (self.gewaehlt or z.get("breit")) else 1.8 if an else 1.4))
            p.drawPath(pfad)
            if len(pts) == 1:
                p.setBrush(c)
                p.drawEllipse(pts[0], 3, 3)
        for m in self.punkte:
            p.setPen(QPen(QColor(T.surface()), 2))
            p.setBrush(QColor(T.c(m["farbe"])))
            p.drawEllipse(QPointF(la["x"](m["datum"]), la["y"](m["wert"])), 6, 6)
        if self.x_maus is not None and self.linien:
            p.setPen(QPen(QColor(T.d("#9ca3af")), 1, Qt.DashLine))
            p.drawLine(QPointF(self.x_maus, r.top()), QPointF(self.x_maus, r.bottom()))

    def _zeitachse(self, p, la):
        r, a, b = la["r"], la["a"], la["b"]
        p.setPen(QColor(T.d("#9ca3af")))
        marken = []
        if b - a <= 45:
            schritt = max(1, (b - a) // 6)
            marken = [(o, datum(date.fromordinal(o).isoformat())[:6]) for o in range(a, b + 1, schritt)]
        else:
            d = date.fromordinal(a)
            y, m, je = d.year, d.month, max(1, round((b - a) / 30.4 / 8))
            je = next((s for s in (1, 2, 3, 6, 12, 24, 60) if s >= je), 120)
            while True:
                m += 1
                if m > 12:
                    y, m = y + 1, 1
                o = date(y, m, 1).toordinal()
                if o > b:
                    break
                if (y * 12 + m - 1) % je == 0:
                    marken.append((o, str(y) if m == 1 or je >= 12 else MON_KURZ[m - 1]))
        for o, t in marken:
            x = r.left() + (o - a) / (b - a) * r.width()
            p.drawText(QRectF(min(max(x - 40, 0), self.width() - 80), r.bottom() + 5, 80, 16), Qt.AlignCenter, t)

    # ------------------------------------------------------------ Maus
    def _naechste(self, pos):
        """(punkt oder None, linie oder None, tag) an der Mausposition"""
        la = self._lage
        if not la:
            return None, None, None
        pk = min(self.punkte, key=lambda m: (la["x"](m["datum"]) - pos.x()) ** 2 + (la["y"](m["wert"]) - pos.y()) ** 2, default=None)
        if pk and (la["x"](pk["datum"]) - pos.x()) ** 2 + (la["y"](pk["wert"]) - pos.y()) ** 2 > 100:
            pk = None
        o = la["a"] + (pos.x() - la["r"].left()) / la["r"].width() * (la["b"] - la["a"])
        tag, linie, best = date.fromordinal(round(min(max(o, la["a"]), la["b"]))).isoformat(), None, 14
        for z in self.linien:
            y = self._y_bei(z, pos.x())
            if y is not None and abs(y - pos.y()) < best:
                best, linie = abs(y - pos.y()), z
        return pk, linie, tag

    def _y_bei(self, z, x):
        la, vor = self._lage, None
        for d, w in z["punkte"]:
            if w is None:
                vor = None
                continue
            q = (la["x"](d), la["y"](w))
            if vor and vor[0] <= x <= q[0]:
                return vor[1] + (q[1] - vor[1]) * ((x - vor[0]) / (q[0] - vor[0]) if q[0] > vor[0] else 1)
            vor = q
        return None

    @staticmethod
    def wert_am(z, tag):
        w = None
        for d, x in z["punkte"]:
            if d > tag:
                break
            w = x if x is not None else w
        return w

    def mouseMoveEvent(self, e):
        pk, linie, tag = self._naechste(e.position())
        self.setCursor(Qt.PointingHandCursor if pk or linie else Qt.ArrowCursor)
        if not self._lage or not self._lage["r"].adjusted(-4, -4, 4, 20).contains(e.position()):
            self.x_maus = None
            QToolTip.hideText()
            self.update()
            return
        self.x_maus = min(max(e.position().x(), self._lage["r"].left()), self._lage["r"].right())
        self.update()
        if pk:
            t = pk["text"]
        else:
            zs = [z for z in self.linien if not self.gewaehlt or z["key"] in self.gewaehlt]
            if linie and linie not in zs:
                zs.append(linie)
            rows = [(z["name"], self.wert_am(z, tag)) for z in zs[:10]]
            t = datum(tag) + "\n" + "\n".join(f"{n}: {self.fmt(w)}" for n, w in rows if w is not None)
        QToolTip.showText(e.globalPosition().toPoint(), t, self)

    def leaveEvent(self, _):
        self.x_maus = None
        self.update()

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        pk, linie, _t = self._naechste(e.position())
        if pk:
            self.punkt_geklickt.emit(pk["id"])
        else:
            self.linie_geklickt.emit(linie["key"] if linie else None, bool(e.modifiers() & Qt.ControlModifier))
