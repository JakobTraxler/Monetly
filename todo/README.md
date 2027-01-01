# To-do für die nächste Version

Gemeinsamer Ordner für Jakob, Simon und ihre KIs. Was hier liegt, kommt in die nächste Version.

## „Bau das in die nächste Version ein“
Sagt Jakob oder Simon das, wird die Änderung **nur hier eingetragen, noch nicht gebaut**:
1. Den neuesten Stand holen und nachsehen, ob es die Änderung hier schon gibt. Wenn ja, dort ergänzen.
2. Eine eigene Datei anlegen, z. B. `todo/2027-01-01-kurzer-name.md`, nach der Vorlage unten. Eine Datei pro Änderung, so kommt sich niemand in die Quere.
3. Gleich nach `main` bringen (eigener Zweig, kleiner Pull Request). Ändert er nur Dateien in `todo/`, darf ihn die KI sofort selbst zusammenführen, damit die andere ihn sieht.

## „Baue die nächste Version“
Sagt Jakob oder Simon das, wird **alles in diesem Ordner abgearbeitet und auf GitHub veröffentlicht**. Der Satz ist zugleich die Freigabe, der andere muss nicht mehr drüberschauen:
1. Den neuesten Stand holen. Gibt es schon einen Zweig oder Pull Request für die nächste Version, ist die andere KI dran: nicht doppelt bauen, nachfragen.
2. Einen Zweig `…/version-x.y.z` anlegen und gleich als Entwurf (Draft Pull Request) hochladen, damit die andere KI es sieht.
3. Alle Dateien hier abarbeiten. Nennt eine Datei einen fertigen Pull Request, diesen prüfen und übernehmen.
4. Testen, `VERSION` und `app/changelog.py` anpassen, erledigte Dateien hier löschen (diese `README.md` bleibt).
5. Zusammenführen. GitHub baut dann Windows und Mac und veröffentlicht. Danach die Downloads prüfen.

Ist etwas unklar oder geht nicht, bleibt die Datei mit dem Grund hier liegen. Der Rest wird trotzdem fertig gemacht, und der Mensch erfährt es.

## Was nicht hierher gehört
- Ideen und Fragen, die noch niemand in Auftrag gegeben hat. Die stehen in [docs/AUFGABEN.md](../docs/AUFGABEN.md).
- Offene Pull Requests zählen nur, wenn hier eine Datei auf sie verweist.
- Echte Beträge, Belege, Kennzeichen und Namen von Dritten. Das Repository ist öffentlich.

## Vorlage
```
# Kurzer Name der Änderung

Von: Jakob oder Simon, Datum
Pull Request: – (nur wenn es schon einen gibt)

## Was soll sich ändern?
Aus Sicht des Benutzers.

## Einzelheiten
Was besprochen wurde, damit die andere KI es ohne den Chat bauen kann.
```
