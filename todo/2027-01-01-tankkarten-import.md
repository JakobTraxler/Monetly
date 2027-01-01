# Abrechnungen von Tankkarten importieren

Von: Simon, 01.01.2027
Pull Request: #7 (fertig, nur prüfen und übernehmen)

## Was soll sich ändern?
Über „Importieren …“ lassen sich Abrechnungen von Tankkarten (PDF mit Text, CSV, Excel) als Tankungen übernehmen.

## Einzelheiten
- Nicht auf einen Anbieter festgelegt, ohne KI, ohne neues Paket.
- Mehrere Fahrzeuge pro Karte. Die Zuordnung wird gemerkt, die Kartennummer nicht.
- Schon Eingetragenes wird erkannt. Weicht der Betrag ab, gilt auf Wunsch der der Abrechnung.
- Mit einer echten Abrechnung geprüft, andere Formate nur mit erfundenen Daten. Am Mac und unter Windows noch nicht ausprobiert.
- Vor den drei anderen Tank-Einträgen übernehmen (Firmentankkarte, Rabatte, km-Stand), sie bauen darauf auf.
