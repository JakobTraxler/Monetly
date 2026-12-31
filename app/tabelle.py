"""Eingabetabelle, die sich mit der Tastatur wie in Excel bedienen lässt."""
from PySide6.QtCore import QEvent, QItemSelection, QItemSelectionModel, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (QAbstractItemDelegate, QApplication, QHeaderView, QLineEdit, QMenu, QStyledItemDelegate, QTableWidget,
                               QTableWidgetItem)

PFEILE = {Qt.Key_Left: (0, -1), Qt.Key_Right: (0, 1), Qt.Key_Up: (-1, 0), Qt.Key_Down: (1, 0)}


class _Feld(QStyledItemDelegate):
    """Eingabefeld in einer Zelle: Tab, Enter und Pfeile übernehmen und springen weiter, Esc verwirft."""

    def createEditor(self, eltern, option, index):
        e = QLineEdit(eltern)
        e.setFrame(False)
        return e

    def eventFilter(self, feld, e):
        if e.type() == QEvent.ShortcutOverride and e.key() == Qt.Key_Escape:
            e.accept()                          # sonst schließt Esc gleich das ganze Fenster
            return True
        if e.type() == QEvent.KeyPress:
            t, k = self.parent(), e.key()
            if k == Qt.Key_Escape:
                self.closeEditor.emit(feld, QAbstractItemDelegate.RevertModelCache)
                return True
            if k in t.WEITER or (k in PFEILE and t.schnell):
                self.commitData.emit(feld)
                self.closeEditor.emit(feld, QAbstractItemDelegate.NoHint)
                t.weiter(k, e.modifiers())
                return True
        return super().eventFilter(feld, e)


class Tabelle(QTableWidget):
    """Unten ist immer eine leere Zeile. spalten: [(Titel, Breite)], Breite 0 füllt den Rest. fest: Spalten nur zum Lesen."""
    WEITER = (Qt.Key_Tab, Qt.Key_Backtab, Qt.Key_Return, Qt.Key_Enter)

    def __init__(self, spalten, zeilen, hoehe=170, fest=()):
        super().__init__(0, len(spalten))
        self.fest, self.schnell, self.start = set(fest), True, 0     # start: Spalte, in die Enter nach Tab zurückspringt
        self.setHorizontalHeaderLabels([t for t, _b in spalten])
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(32)
        self.setMinimumHeight(hoehe)
        self.setItemDelegate(_Feld(self))
        self.setEditTriggers(QTableWidget.DoubleClicked | QTableWidget.EditKeyPressed | QTableWidget.AnyKeyPressed)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menue)
        self.setToolTip("Lostippen überschreibt, F2 oder Doppelklick ändert. Tab, Enter und Pfeile springen weiter.\nZeilen löschen und einfügen: Rechtsklick")
        for i, (_t, b) in enumerate(spalten):
            if b:
                self.setColumnWidth(i, b)
            else:
                self.horizontalHeader().setSectionResizeMode(i, QHeaderView.Stretch)
        self._baut = False
        self.setzen(zeilen)
        self.itemChanged.connect(self._nachher)

    # ------------------------------------------------------------ Inhalt
    def setzen(self, zeilen):
        self._baut = True
        self.setRowCount(0)
        for z in list(zeilen) + [[""] * self.columnCount()]:
            self._dazu(z)
        self._baut = False
        self._auf(0, 0)

    def _dazu(self, z, r=None):
        r = self.rowCount() if r is None else r
        self.insertRow(r)
        for s, w in enumerate(z):
            it = QTableWidgetItem(str(w or ""))
            if s in self.fest:
                it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            self.setItem(r, s, it)

    def _nachher(self, *_):
        if not self._baut and any(self.zeile(self.rowCount() - 1)):
            self._baut = True
            self._dazu([""] * self.columnCount())
            self._baut = False

    def zeile(self, r):
        return [(self.item(r, s).text().strip() if self.item(r, s) else "") for s in range(self.columnCount())]

    def werte(self):
        return [z for z in (self.zeile(r) for r in range(self.rowCount())) if any(z)]

    def _auf(self, r, s):
        """Genau eine Zelle wählen. Sonst würde bei gedrückter Strg- oder Umschalttaste die alte Markierung bleiben."""
        self.setCurrentCell(r, s, QItemSelectionModel.ClearAndSelect)

    def _still(self):
        self._baut = True
        self.blockSignals(True)

    def _gemeldet(self):
        """Nach mehreren Änderungen auf einmal: leere Zeile unten sicherstellen und einmal Bescheid geben."""
        self._baut = False
        self._nachher()
        self.blockSignals(False)
        self.itemChanged.emit(self.item(self.rowCount() - 1, 0))

    # ------------------------------------------------------------ Tastatur
    def edit(self, index, *a):
        if len(a) == 2:                         # F2 und Doppelklick: Pfeile bewegen den Cursor im Text; Lostippen: Pfeile springen weiter
            self.schnell = a[0] == QTableWidget.AnyKeyPressed
            return super().edit(index, *a)
        return super().edit(index)

    def weiter(self, taste, mods=Qt.NoModifier):
        r, s, n = self.currentRow(), self.currentColumn(), self.columnCount()
        zurueck = bool(mods & Qt.ShiftModifier) or taste == Qt.Key_Backtab
        if taste in (Qt.Key_Tab, Qt.Key_Backtab):
            i = r * n + s + (-1 if zurueck else 1)
            while 0 <= i < self.rowCount() * n and i % n in self.fest:
                i += -1 if zurueck else 1
            if 0 <= i < self.rowCount() * n:
                self._auf(*divmod(i, n))
            return
        if taste in PFEILE:
            dr, ds = PFEILE[taste]
            r, s = r + dr, s + ds
        else:
            r, s = r + (-1 if zurueck else 1), self.start
        self.start = max(0, min(s, n - 1))
        self._auf(max(0, min(r, self.rowCount() - 1)), self.start)

    def keyPressEvent(self, e):
        k, m = e.key(), e.modifiers()
        if e.matches(QKeySequence.Copy):
            self.kopieren()
        elif e.matches(QKeySequence.Paste):
            self.einfuegen()
        elif k == Qt.Key_Minus and m & Qt.ControlModifier:
            self.zeilen_weg()
        elif k in (Qt.Key_Delete, Qt.Key_Backspace):
            self._still()
            for i in self.selectedIndexes() or [self.currentIndex()]:
                if i.isValid() and i.column() not in self.fest:
                    self.item(i.row(), i.column()).setText("")
            self._gemeldet()
        elif k in self.WEITER or (k in PFEILE and not m & (Qt.ShiftModifier | Qt.ControlModifier)):
            self.weiter(k, m)                   # Enter speichert hier nie das ganze Fenster
        else:
            super().keyPressEvent(e)
            return
        e.accept()

    def mousePressEvent(self, e):
        super().mousePressEvent(e)
        self.start = max(0, self.currentColumn())

    # ------------------------------------------------------------ Zeilen, Kopieren, Einfügen
    def _menue(self, pos):
        m = QMenu(self)
        m.addAction("Kopieren", self.kopieren)
        m.addAction("Einfügen", self.einfuegen)
        m.addSeparator()
        m.addAction("Zeile darüber einfügen", self.zeile_neu)
        m.addAction("Zeile löschen", self.zeilen_weg)
        m.exec(self.viewport().mapToGlobal(pos))

    def zeile_neu(self):
        r = max(0, self.currentRow())
        self._still()
        self._dazu([""] * self.columnCount(), r)
        self._gemeldet()
        self._auf(r, 0)

    def zeilen_weg(self):
        s = max(0, self.currentColumn())
        weg = sorted({i.row() for i in self.selectedIndexes()} or {self.currentRow()}, reverse=True)
        self._still()
        for r in weg:
            if 0 <= r < self.rowCount():
                self.removeRow(r)
        if not self.rowCount():
            self._dazu([""] * self.columnCount())
        self._gemeldet()
        self._auf(min(weg[-1], self.rowCount() - 1), s)

    def kopieren(self):
        i = self.selectedIndexes()
        if i:
            rs, ss = [x.row() for x in i], [x.column() for x in i]
            QApplication.clipboard().setText("\n".join("\t".join(self.zeile(r)[min(ss):max(ss) + 1]) for r in range(min(rs), max(rs) + 1)))

    def einfuegen(self):
        """Zeilen und Spalten aus der Zwischenablage ab der gewählten Zelle, auch direkt aus Excel."""
        t = QApplication.clipboard().text().replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")
        if not t:
            return
        r0, s0 = max(0, self.currentRow()), max(0, self.currentColumn())
        zeilen = [z.split("\t") for z in t.split("\n")]
        self._still()
        for a, z in enumerate(zeilen):
            if r0 + a >= self.rowCount():
                self._dazu([""] * self.columnCount())
            for b, w in enumerate(z):
                if s0 + b < self.columnCount() and s0 + b not in self.fest:
                    self.item(r0 + a, s0 + b).setText(w.strip())
        self._gemeldet()
        mo = self.model()
        self.selectionModel().select(QItemSelection(mo.index(r0, s0), mo.index(r0 + len(zeilen) - 1, min(s0 + max(map(len, zeilen)), self.columnCount()) - 1)),
                                     QItemSelectionModel.ClearAndSelect)
