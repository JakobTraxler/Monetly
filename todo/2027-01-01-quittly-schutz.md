# Datenordner: Der Ordner von Quittly wird nicht mehr versehentlich geöffnet

Von: Simon, 01.01.2027
Pull Request: #6 (fertig, nur prüfen und übernehmen)

## Was soll sich ändern?
Wählt man als Datenordner versehentlich den von Quittly, lehnt Monetly ihn mit einem Hinweis ab.

## Einzelheiten
- Fehler in 0.3.0: Beide Programme nennen ihre Datenbank `daten.db`. Monetly öffnet sie, legt darin seine Tabellen an und daneben die Ordner `dateien` und `symbole`.
- Die Lösung steht in `app/umzug.py` (`ist_monetly`) und gilt auch für „Anderen Ordner wählen …“ beim Start.
- Am Mac und unter Windows noch nicht ausprobiert.
