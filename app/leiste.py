"""Seitenleiste anpassen: Bereiche ein- und ausblenden, ordnen, fertige Auswahlen. Ausgeblendetes bleibt immer gespeichert."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView, QCheckBox, QComboBox, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget

from .widgets import Dlg, icons, knopf, label

FEST = "einstellungen"                          # bleibt immer sichtbar, sonst käme man nicht mehr zurück
# Schlüssel → (Name, Beschreibung, Symbol, sichtbare Bereiche oder None = alle, nur planen, Kacheln der Übersicht oder None = alle)
AUSWAHLEN = {
    "alles": ("Alles", "Geld, Vermögen und Fahrzeuge", "uebersicht", None, False, None),
    "gehalt": ("Nur Gehalt & Fixkosten", "Monatsplan mit Gehalt, Fixkosten und Sparraten, ohne einzelne Buchungen", "gehalt", ("plan", "einkommen", "fixkosten", "sparen"), True,
               ["zahlen", "vermoegen", "ziele"]),
    "fahrzeuge": ("Nur Fahrzeuge", "Tanken, Reparaturen, Service und Spritpreise", "auto", ("fahrzeuge", "sprit", "dokumente"), False, ["todo", "fahrzeuge"]),
    "finanzen": ("Nur Finanzen", "Alles rund ums Geld, ohne Fahrzeuge", "geld", ("uebersicht", "plan", "buchungen", "einkommen", "fixkosten", "vermoegen", "sparen", "dokumente"), False,
                 ["zahlen", "todo", "kategorien", "verlauf", "vermoegen", "ziele"])}


def ordnung(config, nav):
    """Alle Bereiche in der gewählten Reihenfolge, Einstellungen zuletzt."""
    alle = [k for k, *_ in nav if k != FEST]
    r = [k for k in config.get("nav_reihe") or [] if k in alle]
    for i, k in enumerate(alle):                # neue Bereiche nach einem Update an ihrem üblichen Platz
        if k not in r:
            vor = [x for x in alle[:i] if x in r]
            r.insert(r.index(vor[-1]) + 1 if vor else 0, k)
    return r + [FEST]


def anwenden(config, key, nav):
    _n, _b, _s, sichtbar, nur_plan, kacheln = AUSWAHLEN[key]
    config.set("nav_aus", [k for k, *_ in nav if k != FEST and k not in sichtbar] if sichtbar else [])
    config.set("nav_reihe", None)
    config.set("nur_plan", nur_plan)
    config.set("kacheln", kacheln)


class Bearbeiten(QWidget):
    """Ersetzt die Seitenleiste, solange sie bearbeitet wird."""

    def __init__(self, main, fertig, abbruch):
        super().__init__()
        self.main, self.wahl = main, None
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.addWidget(label("Anhaken, was du sehen willst. Zum Ordnen ziehen.", "hint", True))
        self.fertige = QComboBox()
        self.fertige.addItem("Fertige Auswahl …", None)
        for k, a in AUSWAHLEN.items():
            self.fertige.addItem(a[0], k)
        self.fertige.activated.connect(self._fertige)
        v.addWidget(self.fertige)
        self.l = QListWidget()
        self.l.setDragDropMode(QAbstractItemView.InternalMove)
        self.l.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        v.addWidget(self.l, 1)
        self.nur = QCheckBox("Nur planen")
        self.nur.setToolTip("Gehalt, Fixkosten und Sparraten zählen nur im Monatsplan.\nMonetly meldet dann nichts als fällig und bucht nichts.")
        self.nur.setChecked(bool(main.config.get("nur_plan")))
        v.addWidget(self.nur)
        v.addWidget(label("Keine fälligen Zahlungen, nichts zu bestätigen", "hint", True))
        b = QPushButton("Fertig")
        b.setObjectName("primary")
        b.clicked.connect(lambda *_: fertig())
        v.addWidget(b)
        v.addWidget(knopf("Abbrechen", abbruch))
        self._fuellen(ordnung(main.config, main.NAV), set(main.config.get("nav_aus") or []))

    def _fuellen(self, reihe, aus):
        namen = {k: n for k, n, _c in self.main.NAV}
        self.l.clear()
        for k in reihe:
            if k == FEST:
                continue
            it = QListWidgetItem(icons.icon(self.main.nav_symbol(k), self.main.nav_farbe(k), 16), namen[k])
            it.setData(Qt.UserRole, k)
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDragEnabled | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked if k in aus else Qt.Checked)
            self.l.addItem(it)

    def _fertige(self, _i):
        k = self.fertige.currentData()
        if k:
            self.wahl, a = k, AUSWAHLEN[k]
            alle = [x for x, *_ in self.main.NAV]
            self._fuellen(alle, set() if a[3] is None else {x for x in alle if x not in a[3]})
            self.nur.setChecked(a[4])

    def speichern(self):
        c = self.main.config
        reihe, aus = [], []
        for i in range(self.l.count()):
            it = self.l.item(i)
            reihe.append(it.data(Qt.UserRole))
            if it.checkState() != Qt.Checked:
                aus.append(it.data(Qt.UserRole))
        if self.wahl:
            c.set("kacheln", AUSWAHLEN[self.wahl][5])
        c.set("nav_aus", aus)
        c.set("nav_reihe", None if reihe == [k for k, *_ in self.main.NAV if k != FEST] else reihe)
        c.set("nur_plan", self.nur.isChecked())


class StartDialog(Dlg):
    """Einmal beim allerersten Start: Wofür soll Monetly da sein?"""

    def __init__(self, main):
        super().__init__(main, "Willkommen bei Monetly", breite=560)
        self.wahl = None
        self.aussen.addWidget(label("Wofür möchtest du Monetly verwenden? Alles andere wird nur ausgeblendet. Ändern kannst du das jederzeit mit „Bearbeiten“ in der Seitenleiste.", umbruch=True))
        self.knoepfe = {}
        for k, (n, b, s, *_r) in AUSWAHLEN.items():
            w = QPushButton(f"  {n}\n  {b}".replace("&", "&&"))
            w.setIcon(icons.icon(s, self.main_farbe(k), 26))
            w.setIconSize(w.iconSize() * 1.6)
            w.setStyleSheet("text-align:left; padding:10px 14px")
            w.clicked.connect(lambda _=0, k=k: self._nimm(k))
            self.knoepfe[k] = w
            self.aussen.addWidget(w)

    @staticmethod
    def main_farbe(k):
        return {"alles": "#157D83", "gehalt": "#16a34a", "fahrzeuge": "#0891b2", "finanzen": "#7c3aed"}[k]

    def _nimm(self, k):
        self.wahl = k
        self.accept()
