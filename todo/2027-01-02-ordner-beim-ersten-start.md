# Datenordner und Sicherungen beim ersten Start wählen

Von: Simon, 02.01.2027
Pull Request: –

## Was soll sich ändern?
Beim allerersten Start fragt Monetly vor „Willkommen bei Monetly“, wo die Daten liegen sollen: ein Ordner für die Daten, einer für die Sicherungen. Beide sind schon sinnvoll ausgefüllt,
wer nichts ändern will, klickt auf „Weiter“. Gleich für Windows und Mac.

Im selben Fenster:
- Liegen im gewählten Ordner schon Monetly-Daten, fragt Monetly, ob es damit weiterarbeiten soll. Praktisch auf einem neuen Computer.
- „Aus einer Sicherung wiederherstellen …“ holt alles aus einer ZIP-Datei zurück.

## Einzelheiten
- Bewusst **nicht** im Windows-Installer: Am Mac gibt es keinen, die Prüfungen wären doppelt, und Updates laufen über denselben Installer. `installer.iss` bleibt, wie es ist.
- Der Schritt muss in `run()` **vor** `Database(…)` kommen. `_willkommen()` läuft erst danach, da ist die leere Datenbank im Standardordner schon angelegt.
- Nur zeigen, wenn es wirklich der erste Start ist: keine `daten.db` im Datenordner und weder `daten_ort` noch `auswahl_gefragt` in den Einstellungen. Wer Monetly schon benutzt, sieht ihn nie,
  auch nicht nach einem Update. Der Fall „Ordner gerade nicht erreichbar“ (`daten_erreichbar()`) geht vor.
- Vorschläge wie bisher aus `Config`: Dokumente/Monetly/Daten und Dokumente/Monetly/Sicherungen. Ordner erst bei „Weiter“ anlegen. Bei „Abbrechen“ beendet sich Monetly und hat nichts angelegt.
- Prüfungen aus `app/umzug.py` benutzen (`ist_monetly`, `in_wolke`, Regeln aus `ziel_pruefen`): kein Ordner von Quittly, Daten und Sicherungen nicht ineinander, in vollen Ordnern ein eigener Unterordner.
  `ziel_pruefen` vergleicht mit dem jetzigen Datenordner, den es hier noch nicht gibt. Den gemeinsamen Teil herausziehen, nicht kopieren.
- Datenordner in der Cloud: gleicher Hinweis wie in den Einstellungen, aber nicht sperren. Für Sicherungen ist die Cloud gut, das im Fenster dazuschreiben.
- Nach Wiederherstellen oder Übernehmen vorhandener Daten kommt „Willkommen bei Monetly“ nicht mehr (`has_data()` regelt das schon).
- Nach dem ersten Start stehen `data_dir` und `backup_dir` in den Einstellungen. Ändern geht weiter unter Einstellungen → Daten & Sicherung.
- Tests: erster Start mit Vorschlägen, mit eigenem Ordner, mit vorhandenen Daten, mit Sicherung, mit Abbrechen; kein Fenster bei bestehenden Daten. Der Selbsttest (`--bautest`) darf nicht daran hängen bleiben.
