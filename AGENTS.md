# Regeln für KI-Assistenten in diesem Repository

Monetly ist eine private Finanz-App für Windows und Mac: Einnahmen, Ausgaben, Fixkosten, Vermögen, Sparen und Fahrzeuge.
Jakob und ein Kollege arbeiten daran, jeder mit seiner eigenen KI. **Die KIs kennen die Chats der anderen nicht. Was alle
wissen müssen, steht hier oder in `docs/`.**

Vor dem ersten Schritt lesen: diese Datei, [docs/KONZEPT.md](docs/KONZEPT.md) (was und warum), [todo/README.md](todo/README.md) (was in die nächste Version kommt).

## 1. Private Daten
- Dieses Repository ist **öffentlich**. Nie hinein: echte Beträge, Gehälter, Belege, Kontoauszüge, Kennzeichen, Excel-Dateien, Datenbanken,
  Sicherungen, Zugangsdaten. Das gilt auch für Commit-Texte, Issues, Pull Requests und Bildschirmfotos.
- Beispiele und Testdaten immer erfinden. Bildschirmfotos nur mit `python docs/vorschau.py`.
- Gibt dir jemand seine echte Excel, lies sie nur außerhalb des Repository-Ordners.
- `tests/test_repo.py` und `.gitignore` sichern das ab. Nicht aufweichen.

## 2. Zusammenarbeit
1. Vor jeder Arbeit `git pull` und in `docs/AUFGABEN.md` sowie den offenen Issues und Pull Requests nachsehen, ob jemand schon dran ist, ebenso in `todo/`.
2. Eigener Zweig pro Aufgabe: `jakob/…` oder `<name>/…`. Nie direkt auf `main`, nie `--force` auf `main`.
   Wer etwas zu bauen beginnt, lädt den Zweig **sofort als Entwurf** (Draft Pull Request) hoch, noch vor der ersten Zeile Code. Nur so sieht die andere KI, dass schon jemand dran ist.
3. Kleine Pull Requests mit einem Thema. Der andere schaut drüber, bevor zusammengeführt wird. Ausnahmen: reine Einträge in `todo/` und
   „Baue die nächste Version“ (Abschnitt 3).
4. Nur ändern, was zur Aufgabe gehört. Fällt dir etwas anderes auf: in `docs/AUFGABEN.md` eintragen oder nachfragen.
5. Entscheidungen, die beide betreffen, in `docs/KONZEPT.md` festhalten (Datum, was, warum).
6. Commit-Texte auf Deutsch, in einem Satz, aus Sicht des Benutzers: „Tanken: Kč-Belege werden umgerechnet“.

## 3. Bevor du etwas baust
**Der To-do-Ordner `todo/` gilt für beide KIs. Zwei Sätze, egal ob von Jakob oder Simon** (genauer Ablauf in [todo/README.md](todo/README.md)):

| Der Mensch sagt | Das tust du |
|---|---|
| „Bau das in die nächste Version ein“ | Nur als Datei in `todo/` eintragen und nach `main` bringen. Noch nichts bauen. |
| „Baue die nächste Version“ | Alles in `todo/` abarbeiten, testen, `VERSION` erhöhen und auf GitHub veröffentlichen. Der Satz ist die Freigabe dafür. |

- **Erst besprechen, dann bauen.** Ideen und „was hältst du von …“ sind kein Auftrag. Gebaut wird, wenn der Mensch es sagt.
- Eine neue Version (`VERSION`) wird nur erhöht, wenn der Mensch das Veröffentlichen freigibt („Baue die nächste Version“ oder ausdrücklich): Auf `main` löst das sofort ein Release aus,
  das sich alle installierten Programme herunterladen.

## 4. Grundregeln der App
- **Jeder Euro ist genau einmal eine Buchung.** Tanken, Fixkosten, Reparaturen und Sparen sind nur Blickwinkel darauf. Nie Summen doppelt speichern.
- Sparen und Umbuchungen sind keine Ausgaben. Sparziele zählen nicht extra zum Vermögen, weil das Geld auf einem Konto liegt.
- Auswertungen rechnen mit dem eigenen Anteil (`anteil`), Kontostände mit dem vollen `betrag`.
- **Vorschlagen statt ausfüllen:** Nichts wird ungefragt eingetragen. Vorschläge sind mit einem Klick erreichbar. Das gilt auch für KI-Erkennung.
- **Möglichst frei:** keine Pflichtfelder ohne Grund, alles nachträglich änderbar. Bei Auffälligkeiten hinweisen, nicht sperren.
- Fehlt etwas (Datum, Kurs, km-Stand), wird das gezeigt und nicht geschätzt. Lieber „–“ als eine falsche Zahl.
- Alles läuft lokal. Ins Internet gehen nur Update-Prüfung (GitHub), Kurse (Yahoo Finance, frankfurter.dev) und Spritpreise (spritpreisverlauf.at), dazu auf Wunsch einmalig der Download der KI (GitHub, Ollama). Nie persönliche Daten, auch keine Fotos. Jede neue Verbindung vorher absprechen.
- Kein Bezug zu Quittly (Jakobs Buchhaltung). Nur Aussehen und Sicherung sind ihr nachempfunden, es gibt keinen Datenaustausch.
  Einzige Ausnahme: Auf Wunsch benutzt Monetly Programm und Modell der KI von Quittly mit (`app/ki.py`), nur lesend. In Quittlys Ordner nie etwas ändern oder löschen.

## 5. Bedienung und Aussehen
- Sprache: Deutsch (Österreich, „Jänner“), per Du, kurze Sätze, keine Fachwörter. Keine Emojis, stattdessen Symbole aus `app/icons.py`.
- Jeder Bereich gleich: Titel, ein Knopf „+ Neu ▾“, Filter und Suche, Liste, Summenzeile. Doppelklick öffnet, Rechtsklick zeigt alles Weitere.
- Jeder Bereich außer den Einstellungen kann ausgeblendet sein. Ist „Nur planen“ an (`main.nur_plan()`), nichts als fällig melden und nichts buchen.
- Einstellungen nur für Grundsätzliches, nie für tägliche Arbeit. Import nur über „Importieren …“ unten links.
- Farben im Code immer als Hell-Töne schreiben. `#E74011` ist der **Platzhalter für die Akzentfarbe**, nicht Orange. `theme.css()` und `theme.c()`
  übersetzen für Akzent und Dunkelmodus. Neue helle Töne in `DARK_MAP` ergänzen.
- Text aus Daten in Knöpfen und Menüs: `&` als `&&` schreiben (`knopf()` macht das selbst).
- Jede Änderung hell und dunkel ansehen: `python docs/vorschau.py ordner`.

## 6. Aufbau des Codes
| Datei | Inhalt |
|---|---|
| `app/core.py` | Version, Einstellungen, Datenbank samt Struktur, Geld- und Datumsformat |
| `app/rechnen.py` | **alle** Berechnungen, ohne Oberfläche |
| `app/widgets.py` | Bausteine: Seite, Karte, Liste mit wählbaren Spalten, Diagramm, Felder, Symbolauswahl |
| `app/linien.py` | Liniendiagramm mit Zeitachse, Hervorheben und anklickbaren Punkten |
| `app/dialoge.py`, `app/dialoge_geld.py`, `app/dialoge_fahrzeug.py` | Eingabefenster (Grundlage: `Dlg`, `speichern()` gibt Fehlertext oder `None` zurück) |
| `app/seiten.py`, `app/fahrzeuge.py`, `app/spritseite.py`, `app/einstellungen.py` | die Bereiche |
| `app/rueckblick.py`, `app/servicemappe.py`, `app/handy.py` | Jahresrückblick und Service-Mappe als PDF, Fotos aus dem Cloud-Ordner |
| `app/texterkennung.py`, `app/belege.py`, `app/ki.py` | Text aus Fotos, Tankbeleg und Tacho deuten, freiwillige lokale KI |
| `app/plan.py`, `app/leiste.py` | Monatsplan; Seitenleiste bearbeiten, fertige Auswahlen, Startfrage |
| `app/tabelle.py`, `app/ansicht.py` | Eingabetabelle wie in Excel (`Tabelle`); Vorschau für PDF, Bilder, Text |
| `app/umzug.py` | Datenordner wechseln |
| `app/main_window.py` | Fenster, Menü, Aktionen, Start |
| `app/backup.py`, `app/updater.py`, `app/kurse.py`, `app/sprit.py`, `app/excelimport.py`, `app/finanzimport.py`, `app/bankimport.py`, `app/tankimport.py`, `app/export.py` | Sicherung, Updates, Kurse, Spritpreise, Import (Auto, Finanzen, Kontoauszug, Tankkarte), Export |
| `app/theme.py`, `app/stil.py`, `app/icons.py` | Farben, Stylesheet, Symbole |
| `app/bautest.py`, `build_mac.sh` | Prüfung des fertigen Programms, Bau der Mac-App |

- Python ab 3.11, PySide6 (nur Essentials und PySide6-Pdf für die Vorschau), openpyxl und pi-heif (iPhone-Fotos). Neue Pakete nur nach Absprache.
- **Geld in Cent, Liter in Millilitern, Literpreis in Zehntel-Cent**, immer als `int`. Nie mit `float` summieren. Datum als `JJJJ-MM-TT` oder `NULL`.
- Rechnen gehört nach `rechnen.py`, nicht in die Oberfläche.
- Wie Bestände, Verlauf, Mitzahler und gemeinsame Kosten gerechnet werden, steht in docs/KONZEPT.md.
- Datenbank: Neue Schritte nur **hinten** an `MIGRATIONEN` anhängen, veröffentlichte nie ändern. Bestehende Daten müssen erhalten bleiben.
- Mehrere Schreibschritte zusammen: `with db.con:` und darin `db._save(…)`. Einzeln: `db.save(…)`. SQL-Werte immer mit `?`.
- Nach jeder Änderung an Daten `main.geaendert()` aufrufen (`main.dialog()` macht das selbst).
- Internet und alles Langsame im Hintergrund (`kurse.im_hintergrund`), Ausfälle als verständlicher Satz.
- Dateien des Benutzers nie verändern oder löschen, nur kopieren.

## 7. Prüfen
```
pip install -r requirements.txt pytest pyflakes
python -m pyflakes app main.py
python -m pytest -q
python docs/vorschau.py bilder        # Bildschirmfotos mit erfundenen Daten
start.bat                             # Monetly aus dem Quellcode, mit eigenem Testordner
```
- Ohne grüne Tests kein Pull Request. Neue Berechnung = neuer Test, behobener Fehler = Test, der ihn vorher gezeigt hätte.
- Beim Entwickeln nie die echten Daten benutzen: `MONETLY_HOME` auf einen Testordner setzen (macht `start.bat`).
- Was du nicht prüfen konntest, sag offen dazu.

## 8. Veröffentlichen (nur nach Freigabe)
1. `VERSION` in `app/core.py` erhöhen, oben in `app/changelog.py` einen Eintrag mit derselben Nummer schreiben (für Benutzer verständlich).
2. Nach dem Zusammenführen baut und testet GitHub Windows und Mac und legt das Release an.
   Testversion ohne Veröffentlichen: Actions → „Run workflow“ → Zweig wählen → Ergebnis unter „Artifacts“.
3. Die `AppId` in `installer.iss` und den Dateinamen `Monetly-Setup.exe`, `Monetly-Mac-AppleSilicon.dmg` und `Monetly-Mac-Intel.dmg` nie ändern, sonst funktionieren Updates nicht mehr.
