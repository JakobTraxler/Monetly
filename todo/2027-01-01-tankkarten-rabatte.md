# Rabatte bei Tankkarten

Von: Simon, 01.01.2027
Pull Request: –

## Was soll sich ändern?
Je Tankkarte kann man einen Rabatt in Cent pro Liter eintragen, auf Wunsch nur für eine Marke und ab einem Datum. Beim Tanken schlägt Monetly ihn vor. Man sieht den Preis an der Säule,
den Rabatt und was bezahlt wurde, dazu eine Summe „Gespart durch Rabatte“.

Beispiel (erfunden): 45,20 l × 1,639 € = 74,08 €, Rabatt 3 Cent pro Liter = 1,36 €, bezahlt 72,72 €.

## Einzelheiten
- Gebucht wird immer der bezahlte Betrag. Der Rabatt ist nur Information dazu und keine eigene Buchung.
- Vorschlag für die Datenbank: `tankungen.rabatt` in Cent (brutto, `NULL` = keiner). `preis` ist dann der Preis an der Säule, also `betrag` = Liter × `preis` − `rabatt`. Alte Einträge bleiben, wie sie sind.
- Überall anpassen, wo `preis` aus dem Betrag gerechnet wird: `TankDialog`, `bankimport._verbinden()`, `tankimport.uebernehmen()`. Der Vergleich mit den Spritpreisen soll den Preis an der Säule nehmen.
- Der Tankkarten-Import (#7) liest den Rabatt schon aus (`t["rabatt"]`, brutto), schreibt ihn aber nur in die Notiz. Künftig ins neue Feld. Kommt eine Abrechnung, gilt deren Rabatt und nicht der vorgeschlagene.
- Abrechnungen nennen Rabatte oft netto. Eingetragen und gezeigt wird brutto.
- Baut auf „Tankkarten mit ‚Firma zahlt‘“ auf. Datenbankschritt gemeinsam mit diesem Eintrag.
