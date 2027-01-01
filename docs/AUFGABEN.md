# Aufgaben

Ideen, offene Prüfungen und Zurückgestelltes. Was fix in die nächste Version kommt, steht in [todo/](../todo/README.md).

Wer etwas übernimmt, trägt sich unter „Wer“ ein und legt einen Zweig an.
Version 0.4 enthält alles, was bis 01.01.2027 besprochen war.

## Offen
| Was | Einzelheiten | Wer |
|---|---|---|
| Mac ausprobieren | 0.3 oder älter am echten Mac ausprobiert, „geht soweit“. Ab 0.4 fehlt es noch: Tankkarten-Import mit einem echten PDF am Mac und unter Windows | – |
| Tankkarten anderer Anbieter | mit einer echten Abrechnung geprüft, andere Formate nur mit erfundenen Daten. Nicht Erkanntes zeigt das Import-Fenster an | – |
| Kontoauszug aus George prüfen | gebaut nach den üblichen Überschriften, noch nicht mit einem echten Export getestet. Fehlt eine Überschrift: `SPALTEN` in `app/bankimport.py` ergänzen | – |
| Trade-Republic-Export prüfen | gebaut nach öffentlichen Beschreibungen des Formats, noch nicht mit einer echten Datei getestet | – |

## Später
| Was | Einzelheiten | Stand |
|---|---|---|
| PDF-Kontoauszug von Trade Republic | nur, falls der CSV-Export nicht reicht; bräuchte `pypdf` und einen geschwärzten Auszug zum Testen | zurückgestellt |
| Preise einzelner Tankstellen | die E-Control erlaubt anderen Programmen den Abruf nicht; nur mit einer freigegebenen Quelle | zurückgestellt |
