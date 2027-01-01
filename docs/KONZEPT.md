# Konzept

Monetly ersetzt zwei Excel-Tabellen (Auto-Kosten und private Finanzen) durch ein Programm. Alles Private an einem Ort, Fahrzeuge sind ein vollwertiger
Bereich darin, weil Sprit, Versicherung und Reparaturen ohnehin zu den Ausgaben gehören.

## Bereiche
- **Übersicht:** Monat oder Jahr auf einen Blick, „Was ist noch zu tun?“, Kacheln zum Anpassen
- **Geld:** Buchungen, Einkommen (Entwicklung, Regelmäßiges, Grundgehalt), Fixkosten (Fixkosten, Mitzahler, Kontenplan)
- **Vermögen:** Konten, Wertpapiere (Stückzahl × Kurs), andere Werte, Schulden, Verlauf und Vergleich; Sparraten, Sparziele, Budgets
- **Fahrzeuge:** je Fahrzeug Übersicht, Tanken, Reparaturen/Service/Sonstiges, Unterlagen; gemeinsame Kosten und Wechselkennzeichen; Spritpreise
- **Ablage:** alle Belege und Fotos, Fotos vom Handy über einen Cloud-Ordner

## Ein Monat mit Monetly
1. Alles Fällige gesammelt bestätigen: Gehalt, Fixkosten, Sparraten
2. Tanken: km, Liter, Preis; der Rest wird gerechnet
3. Reparatur mit Teilen, Fotos und Gesamtpreis in einer Mappe
4. Fotos vom Handy zuordnen
5. Am Monatsende zeigt die Übersicht, was übrig geblieben ist und wie sich das Vermögen entwickelt

## Wie gerechnet wird
- **Wertpapiere:** `werte.menge/einstand` ist nur der Anfangsbestand. Käufe sind Buchungen mit `wert_id` und `stueck`; der Bestand ist immer die Summe
  aus beidem. Löscht man eine Buchung, stimmt der Bestand wieder.
- **Vermögensverlauf:** aus Buchungen und `kurse` nachgerechnet, nichts wird extra gespeichert. Kursgewinn = Bestand × Kursänderung, alles andere ist Geld.
- **Mitzahler:** Anteile stehen je Buchung in `mitzahler`, Eingänge in `zahlungen`. Offen = Anteile − Zahlungen, die ältesten zuerst gedeckt.
- **Gemeinsame Fahrzeugkosten:** eine Buchung mit `gruppe_id`. Die Aufteilung entsteht erst in der Auswertung, nach km im Kalenderjahr der Zahlung und nur
  für den Zeitraum, in dem alle Fahrzeuge erfasst sind. Ohne km bleibt der Betrag bei der Gruppe.
- **Dividenden:** Einnahmen mit `wert_id`. Zum Bestand zählen nur Buchungen der Art `sparen`.
- **Fremdwährung:** `betrag` ist immer Euro. `fremd` (in Hundertsteln), `fremd_waehrung` und `fremd_kurs` (Fremdwährung je Euro) merken das Original.
- **Kontoauszug:** `bank_id` hält je Konto die Kennung des Umsatzes („k3:…“, bei Umbuchungen zwei). Was eine Kennung hat, wird nie nochmal gebucht.
- **Kontoauszug mit KI:** Zuerst Regeln und bisherige Buchungen, nur der Rest geht an die KI, ohne Beträge und Kontonummern. Namen zählen nur, wenn jedes Wort im
  Banktext steht. Beträge und Daten liest nie die KI. Von Hand Geändertes überschreibt sie nicht.
- **Belege:** Regeln auf dem erkannten Text zuerst; sicher ist nur, was Liter × Preis = Betrag erfüllt. Die KI wird erst danach gefragt und genauso nachgerechnet.
- **Tankkarten:** Abrechnungen werden ohne Vorlage je Anbieter gelesen. Eine Tankung zählt nur, wenn Liter × (Preis − Rabatt) den Betrag ergibt und Netto + Steuer das Brutto.
  Schon Eingetragenes wird erkannt; weicht der Betrag ab, gilt auf Wunsch der der Abrechnung. Gemerkt wird nur, welches Fahrzeug und Konto dazugehört, keine Kartennummer.
- **Womit getankt wurde:** `tankungen.karte_id` oder das Konto der Buchung. Zahlt die Firma, ist `anteil` 0 und das Konto leer, der volle Preis bleibt in `betrag`. Gerechnet wird beim
  Fahrzeug mit dem eigenen Anteil, daneben steht, was die Firma bezahlt hat. Ändert man die Karte später, bleiben alte Tankungen, wie sie waren.
- **Rabatte:** `betrag` = bezahlt, `preis` = an der Säule, `rabatt` = Unterschied in Cent inklusive Steuer. Der Rabatt ist nur Information und nie eine eigene Buchung.
- **Tanken ohne km-Stand:** Eingereiht wird nach dem Datum, Liter und Kosten zählen bis zur nächsten Volltankung mit. Ist die Reihenfolge nicht eindeutig (selber Tag wie eine Volltankung,
  Datum fehlt), wird dort nicht getrennt, sondern über beide Abschnitte gemeinsam gerechnet.
- **Reparaturen:** `reparaturen` mit `teile`; Geld steht nur in Buchungen mit `reparatur_id` (eine oder mehrere Zahlungen).

### Monatsplan
Ein Durchschnittsmonat aus laufendem Einkommen, Fixkosten (eigener Anteil), Budgets und Sparraten. Ein Budget zählt nur, soweit es über die Fixkosten derselben
Kategorie hinausgeht. Gibt es kein laufendes Gehalt, zählt das letzte ohne Sonderzahlung. „Was wäre, wenn?“ wird nie gespeichert. Die Hinweise nennen nur
Tatsachen aus den eigenen Zahlen, keine Ratschläge.

### Wert eines Fahrzeugs
Kaufpreis ist der eingetragene Betrag, sonst die Buchungen der Kategorie „Fahrzeug: Kauf“ (nie beides). Der heutige Wert wird von Hand eingetragen, als Hilfe gibt
es den mittleren Preis (Median) aus Vergleichsinseraten. Automatisch geholt wird nichts. Wertverlust pro Jahr erst ab 90 Tagen, pro km erst ab 500 km.

### Datenordner
Beim Wechseln wird gesichert, kopiert, nachgezählt und erst dann umgestellt. Der alte Ordner bleibt. Fehlt der gewohnte Ordner beim Start, fragt Monetly nach,
statt leer anzufangen.

## Entscheidungen
| Datum | Entscheidung | Warum |
|---|---|---|
| 30.12.2026 | Eigenes Programm am PC, kein Handy-Programm | Handyfotos kommen später über einen Ordner in der Cloud |
| 01.01.2027 | Gemeinsamer Ordner `todo/`: „Bau das in die nächste Version ein“ trägt ein, „Baue die nächste Version“ arbeitet alles ab und veröffentlicht | beide KIs sollen gleich arbeiten, ohne die Chats der anderen zu kennen |
| 31.12.2026 | Monatsplan als eigener Bereich, „Nur planen“ und fertige Auswahlen für die Seitenleiste | wer nur Gehalt und Fixkosten oder nur das Auto will, soll vom Rest nichts sehen |
| 31.12.2026 | Neues Paket PySide6-Pdf | Vorschau für PDFs, rund 3 MB |
| 30.12.2026 | KI ist immer freiwillig: kein Download ohne Klick, läuft im Hintergrund; die KI von Quittly darf mitbenutzt werden | war verwirrend; spart 4 bis 8 GB |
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
| 30.12.2026 | Spritpreise von spritpreisverlauf.at (Tagesmedian je Bundesland, CC BY 4.0, Quellenangabe bleibt sichtbar) statt direkt von der E-Control | Die E-Control hat keine freigegebene Schnittstelle für andere Programme. So gibt es auch die Tage, an denen der Computer aus war |
| 30.12.2026 | Bei Reparaturen zählt der eingegebene Gesamtpreis | Teile und Rechnung sind nur Information |
| 30.12.2026 | Mac-Version ohne Registrierung bei Apple | kostet jährlich; dafür braucht der erste Start eine Freigabe (docs/MAC.txt) |
| 30.12.2026 | Texterkennung von Windows und macOS, KI freiwillig und nur lokal (Ollama in eigenem Ordner) | Belege sind privat; ohne Download geht es für normale Belege auch |
| 30.12.2026 | Kontoauszug nur als CSV, Excel, CAMT oder OFX, nicht als PDF | aus PDFs lassen sich Beträge nicht zuverlässig zuordnen |
| 01.01.2027 | Tankkarten-Abrechnungen als PDF, CSV oder Excel, für alle Anbieter gleich und ohne KI | Tankungen lassen sich nachrechnen, darum geht hier auch PDF zuverlässig |
| 01.01.2027 | Von der Firma bezahlte Tankungen zählen beim Fahrzeug, aber mit 0 € in den eigenen Finanzen | Verbrauch stimmt, Ausgaben auch |
| 01.01.2027 | Jede begonnene Änderung wird sofort als Entwurf hochgeladen, nicht nur ganze Versionen | der Wechsel des Datenordners wurde von beiden KIs gleichzeitig gebaut |
