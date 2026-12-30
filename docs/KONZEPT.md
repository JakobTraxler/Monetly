# Konzept

Monetly ersetzt zwei Excel-Tabellen (Auto-Kosten und private Finanzen) durch ein Programm. Alles Private an einem Ort, Fahrzeuge sind ein vollwertiger
Bereich darin, weil Sprit, Versicherung und Reparaturen ohnehin zu den Ausgaben gehören.

## Bereiche
- **Übersicht:** Monat oder Jahr auf einen Blick, „Was ist noch zu tun?“, Kacheln zum Anpassen
- **Geld:** Buchungen, Einkommen (Entwicklung des Gehalts), Fixkosten (gesammelt bestätigen, auf den Monat umgerechnet)
- **Vermögen:** Konten, Aktien und ETFs (Stückzahl × Kurs), andere Werte, Schulden; Sparziele und Budgets
- **Fahrzeuge:** beliebige Arten, je Fahrzeug Übersicht, Tanken, Kosten & Reparaturen, Service, Unterlagen
- **Ablage:** alle Belege und Fotos

## Ein Monat mit Monetly
1. Gehalt eintragen oder als Fixposten bestätigen
2. Fällige Fixkosten gesammelt bestätigen
3. Tanken: km, Liter, Preis; der Rest wird gerechnet
4. Reparatur mit Fotos: Kosten und Service-Eintrag in einem
5. Am Monatsende zeigt die Übersicht, was übrig geblieben ist

## Entscheidungen
| Datum | Entscheidung | Warum |
|---|---|---|
| 30.12.2026 | Eigenes Programm am PC, kein Handy-Programm | Handyfotos kommen später über einen Ordner in der Cloud |
| 30.12.2026 | Aussehen, Bedienung und Sicherung wie in Quittly, sonst keine Verbindung | gewohnt, aber zwei getrennte Welten |
| 30.12.2026 | Konten sind freiwillig | wer nur Einnahmen und Ausgaben sehen will, braucht sie nicht |
| 30.12.2026 | Geteilte Kosten über „Mein Anteil“ | Auswertung mit eigenem Anteil, Kontostand mit vollem Betrag |
| 30.12.2026 | Verbrauch nur von Volltankung zu Volltankung | sonst stimmt er nicht |
| 30.12.2026 | Kosten pro km ohne Kauf und ohne Ausgaben vor der ersten Tankung | sonst ist der Wert am Anfang viel zu hoch |
| 30.12.2026 | Kurse von Yahoo Finance (inoffiziell), austauschbar in `kurse.py` | kein Konto und kein Schlüssel nötig; fällt es aus, geht es von Hand |
| 30.12.2026 | Repository öffentlich | sonst könnten installierte Programme keine Updates laden |
| 30.12.2026 | Eine Hauptkategorie pro Buchung, dazu freie Stichwörter | zwei Kategorien würden in den Summen doppelt zählen |
| 30.12.2026 | Fixkosten sind nur Ausgaben; Sparraten zu „Sparen & Budgets“, Gehalt zu „Einkommen“ | jeder Bereich zeigt nur, was dort hingehört |
| 30.12.2026 | Automatisch gebucht wird nur, was der Benutzer selbst dafür angehakt hat | fixe Daueraufträge ohne Nachfrage, sonst bleibt es beim Bestätigen |
| 30.12.2026 | Gemeinsame Fahrzeugkosten werden nach gefahrenen km aufgeteilt | die km sind durch die Tankungen schon bekannt |
| 30.12.2026 | Geld von Mitzahlern senkt die Kosten und ist kein Einkommen | sonst stimmen Einkommen und Sparquote nicht |
