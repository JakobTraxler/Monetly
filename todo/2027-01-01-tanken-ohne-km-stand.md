# Tanken ohne km-Stand

Von: Simon, 01.01.2027
Pull Request: –

## Was soll sich ändern?
Fehlt der km-Stand, zum Beispiel auf einer Abrechnung, wird die Tankung trotzdem gespeichert und in der Liste mit „km fehlt“ markiert. Ein Filter zeigt nur diese, und unter „Was ist noch zu tun?“
steht ein Hinweis. Nachtragen geht jederzeit.

## Einzelheiten
- Geschätzt wird nichts. Wo der km-Stand fehlt, steht „–“.
- Die Liter und Kosten müssen trotzdem in den Verbrauch bis zur nächsten Volltankung einfließen, sonst ist er zu niedrig. Einordnen nach Datum. Geht das nicht eindeutig, für diesen Abschnitt „–“.
- `tankungen.km` ist `NOT NULL`. SQLite kann das nicht einfach ändern, die Tabelle muss im Datenbankschritt neu angelegt und kopiert werden, samt Index `i_tank_fz`. Bestehende Daten mit Test absichern.
- Betroffen sind unter anderem `tankliste()` (sortiert nach km), `fahrzeug_werte()`, `_staende()`, `km_problem()`, `TankDialog.speichern()`, der Excel-Export und der Hinweis in `hinweise()`.
- Beim Tankkarten-Import (#7) sind Zeilen ohne km-Stand derzeit nicht angehakt und `uebernehmen()` lehnt sie ab. Beides dann ändern.
- Datenbankschritt gemeinsam mit Firmentankkarte und Rabatten.
