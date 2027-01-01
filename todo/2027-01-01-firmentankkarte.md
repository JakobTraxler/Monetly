# Tankkarten mit „Firma zahlt“

Von: Simon, 01.01.2027
Pull Request: –

## Was soll sich ändern?
Man legt Tankkarten einmal an: Name und „Ich zahle“ oder „Firma zahlt“. Beim Tanken wählt man „Bezahlt mit“, die zuletzt benutzte Karte ist vorgeschlagen. Oft wird gemischt getankt,
einmal mit Tankkarte und einmal mit Bankkarte, darum ist es bei jeder Tankung änderbar.

Bei „Firma zahlt“:
- In den eigenen Finanzen zählt die Tankung mit 0 €, und kein Konto wird belastet.
- Beim Fahrzeug zählen Liter, km und Verbrauch normal. Die Spritkosten stehen getrennt da: „von dir bezahlt“ und „von der Firma bezahlt“.

## Einzelheiten
- Der volle Preis bleibt in `betrag`, dazu `anteil = 0` und `konto_id = NULL`. So stimmen die Auswertungen mit `MEIN` von selbst.
- Achtung: `fahrzeug_werte()` und `tankliste()` rechnen den Sprit mit `betrag`, die Kategorien aber mit `MEIN`. Beides muss zusammenpassen.
- Achtung: `bankimport` verknüpft Umsätze auch mit Buchungen ohne Konto. Von der Firma bezahlte Tankungen dürfen dort nicht vorgeschlagen werden.
- Karten selbst bezahlt: Die Karte kann auf ein Konto zeigen. Die Abbuchung der Abrechnung ist dann eine Umbuchung Bankkonto → Tankkarte, sonst zählt der Sprit doppelt.
- Im Fenster vom Tankkarten-Import soll „Bezahlt mit“ dieselben Karten anbieten.
- Keine Kartennummern speichern, höchstens die letzten vier Stellen.
- Braucht einen Datenbankschritt. Mit den Einträgen Rabatte und km-Stand in **einen** gemeinsamen Schritt am Ende von `MIGRATIONEN` zusammenfassen.
