# Aufgaben

Wer etwas übernimmt, trägt sich unter „Wer“ ein und legt einen Zweig an.
**Version 0.2 ist besprochen, aber noch nicht freigegeben. Gebaut wird erst, wenn Jakob das Startsignal gibt.**

## Version 0.2 – Geld und Vermögen
| Was | Einzelheiten | Wer |
|---|---|---|
| Sparraten | Eigener Reiter in „Sparen & Budgets“, nicht mehr bei den Fixkosten. Ziel: Konto, Sparziel oder Wertpapier. Summe pro Monat/Jahr, Sparquote, pausieren oder ändern ab Datum, Umleitung vorschlagen, wenn ein Ziel voll ist. Vorhandene Sparraten beim Update übernehmen | – |
| Sparrate in ETF/Aktie | Bestätigen erhöht Stückzahl und Einstand (Betrag ÷ Kurs vom Tag, vorher änderbar) und mindert das Konto. Neues Wertpapier direkt beim Anlegen suchen, startet mit 0 Stück | – |
| Fehler aus 0.1 | Sparrate bucht nur vom Konto ab und schreibt dem Zielkonto nichts gut (`fixkosten` hat kein Zielkonto) | – |
| Sparkonten | Beim Konto gleich eine Sparrate anlegen, auf Wunsch automatisch buchen. Abschöpfen als Ausgabe („aus Erspartem bezahlt“) oder Umbuchung. Kontostand abgleichen: Unterschied wird gebucht | – |
| Fixkosten nur für Ausgaben | Regelmäßiges Gehalt wandert zu „Einkommen“. Übersicht kann weiterhin alles Fällige auf einmal bestätigen | – |
| Freier Rhythmus | alle n Tage, Wochen, Monate oder Jahre; Umrechnung auf den Monat über das Jahr (14 Tage = rund 26 × im Jahr, nicht 24) | – |
| Wer zahlt mit? | Personen mit Betrag und eigenem Rhythmus, bei Fixkosten und einzelnen Ausgaben. Nur der eigene Anteil zählt. Eingänge abhaken, Offenes je Person. Kein Einkommen | – |
| Preisänderungen | Verlauf je Fixposten, z. B. „seit März um 2 € teurer“ | – |
| Gehalt brutto/netto | Netto zählt, Brutto ist freiwillig und nur Information. Abzüge, zwei Linien, Sonderzahlungen getrennt, Grundgehalt ab Datum, freiwillige Aufschlüsselung (Zulagen, Überstunden). Netto nie aus Brutto berechnen | – |
| Kontenplan | Jede Fixzahlung hat ein Konto; zeigt, wie viel pro Monat auf welches Konto muss | – |
| Vermögensverlauf | Auch in der Übersicht, Veränderung in € und %, Zeitraum wählbar, Einzahlungen und Kursgewinn getrennt. Alte Kurse nachladen, Konten aus Buchungen nachrechnen | – |
| Wertpapiere vergleichen | Auswahl farbig, Rest grau, mehrere mit Strg. Umschalten €/%; beim Vergleich % der reinen Kursentwicklung | – |
| ISIN | speichern, anzeigen; Suche damit testen | – |
| Stichwörter | frei, zusätzlich zur einen Hauptkategorie, zählen nicht in Summen doppelt | – |
| Kategorien aufräumen | „Fahrzeug: Fixkosten“ auflösen (Versicherung, Vignette & Maut, Mitgliedschaft); Umsortieren nur als Vorschlag | – |
| Jahresrückblick | eine Seite: Einnahmen, größte Ausgaben, gespart, km und Kosten pro Auto | – |
| Import der Finanz-Excel | Blatt Gehalt (Datum, Brutto, Netto, Notiz, Gehaltssprünge) und Blatt Fixkosten (monatlich, jährlich, Kostenbeteiligungen, Sparraten, Kontenlisten). Sprit und Essen als Budget vorschlagen, fehlenden Monat bei jährlichen Kosten abfragen, Unstimmigkeiten nur melden | – |

## Version 0.2 – Fahrzeuge
| Was | Einzelheiten | Wer |
|---|---|---|
| Reparatur-Mappe | Nur der Name ist Pflicht. Datum, km, Teile (Menge, Preis, Teilenummer, Händler), Notiz, Fotos, Rechnungen, Status geplant/in Arbeit/fertig. Teile können wieder fällig werden. Als Vorlage verwendbar, Teile durchsuchbar | – |
| Preis einer Reparatur | Es zählt der eingegebene Gesamtpreis. Summe der Teile nur als Vorschlag, Rechnung ist nur Anhang. Mehrere Zahlungen an verschiedenen Tagen möglich | – |
| Ein Reiter | „Reparaturen/Service/Sonstiges“ statt „Kosten & Reparaturen“ und „Service“: alles außer Tanken. Oben „Als Nächstes fällig“, darunter Filter | – |
| Datum und km freiwillig | überall nur Hinweis, nie sperren (0.1 verlangt sie bei Service mit Intervall) | – |
| Zusammenfassen | mehrere alte Kosten markieren und zu einer Reparatur machen, Summen bleiben gleich | – |
| Mehrere Fahrzeuge, Wechselkennzeichen | Eine Buchung kann für mehrere Fahrzeuge oder ein Wechselkennzeichen gelten. Aufteilung nach km (Standard, nur gemeinsam erfasster Zeitraum, laufender Zeitraum vorläufig) oder eigene Prozente. Ohne km bleibt der Betrag beim Kennzeichen | – |
| Handy-Ordner | Cloud-Ordner wählen, neue Fotos zuordnen, danach aufräumen. iPhone-Fotos (HEIC) verkleinern und in der Vorschau zeigen | – |
| Spritpreise | Eigener Bereich mit Preislinie (günstigster und Durchschnitt) und den Tankungen als Punkte je Fahrzeug, AT/CZ unterscheidbar. Mindestens einmal täglich abfragen, besser stündlich, sonst kurz vor und nach 12 Uhr; nur Änderungen speichern; Lücken zeigen. Orte einstellbar. Zusätzlich kleiner Sammler für einen Heimserver (Docker). **Vorher Nutzungsbedingungen der E-Control prüfen.** Sie liefert je Standort nur die 5 günstigsten der 10 nächsten | – |

## Version 0.2 – Mac
| Was | Einzelheiten | Wer |
|---|---|---|
| Mac-Version | Apple-Chip und Intel, GitHub baut und testet sie zusammen mit Windows und legt beide ins selbe Release. Eigene Ordner für Daten und Einstellungen, Tastenkürzel mit Cmd, Programmsymbol fürs Dock. Updates: richtige Datei laden, prüfen und öffnen; in „Programme“ zieht man sie selbst. Nicht bei Apple registriert: erster Start braucht eine eigene Freigabe, Anleitung dazu schreiben. Eine Sicherung muss sich auf beiden Systemen einspielen lassen | – |

## Später
| Was | Einzelheiten | Stand |
|---|---|---|
| Tankbelege mit KI lesen | nur am eigenen PC, freiwillig; Datum, Liter, Preis, Betrag, Tankstelle; Tachofoto → km und Fahrzeug; nur Vorschläge | besprochen |
| Kč-Belege | Betrag in Kronen, Tageskurs vorschlagen, beides merken | Idee |
| Kontoauszug importieren | Kartenzahlung und Tankbeleg als dieselbe Ausgabe erkennen | Idee |
| Service-Mappe als PDF | alle Arbeiten mit Fotos, für den Verkauf | Idee |
| Dividenden | als Einnahme mit Bezug zum Wertpapier | Idee |
