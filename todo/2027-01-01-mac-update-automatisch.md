# Mac: Updates installieren sich selbst

Von: Simon, 01.01.2027
Pull Request: –

## Was soll sich ändern?
Am Mac reicht ein Klick auf „Jetzt installieren“, wie unter Windows. Monetly sichert, beendet sich, ersetzt sich selbst und startet neu. Nichts mehr hineinziehen, und das Symbol im Dock bleibt.

## Einzelheiten
- Laden und Prüfen (Größe, SHA-256) gibt es schon. Neu ist nur der Schritt danach: `Updater.installieren()` in `app/updater.py` öffnet am Mac bisher das Abbild mit `open`.
- Vorschlag: ein kleines Skript, das nach dem Beenden weiterläuft. Es wartet, bis Monetly wirklich zu ist, hängt das Abbild ohne Fenster ein (`hdiutil attach -nobrowse -readonly`),
  kopiert die neue App mit `ditto` **neben** die alte, prüft sie (`codesign --verify`, Version), benennt die alte um, setzt die neue an genau denselben Ort, startet sie und hängt das Abbild aus.
- Die alte App erst löschen, wenn die neue an ihrem Platz ist. Geht etwas schief, kommt die alte zurück, und das Fenster zum Hineinziehen öffnet sich wie bisher.
- Der Ort ergibt sich aus der laufenden App (`sys.executable`), nicht fest `/Applications`. Pfade mit Leerzeichen und Umlauten beachten, Pfade als Argumente übergeben.
- Nicht selbst ersetzen, sondern das Fenster öffnen, wenn: Monetly aus dem Abbild läuft (`/Volumes/…`), der Mac es an einem Ersatzort gestartet hat (`/AppTranslocation/`) oder in den Ordner nicht geschrieben
  werden darf. Nie nach dem Administrator-Passwort fragen.
- Läuft Monetly direkt aus dem Abbild, darauf hinweisen, dass es zuerst nach „Programme“ gehört. Sonst hält auch das Dock-Symbol nicht.
- Text in `update_installieren()` (`app/main_window.py`) und `docs/MAC.txt` anpassen. Ersetzt wird nur die App, der Datenordner bleibt unberührt.
- Die App ist nicht bei Apple registriert. Der Mac kann nach einem Update erneut nach dem Zugriff auf Ordner fragen, das gehört in `docs/MAC.txt`.
- Der Tausch läuft in der **alten** Version: Das erste Update auf diese Version geht noch von Hand, erst das übernächste automatisch. Das in den Versionsverlauf schreiben.
- Prüfen: im Mac-Bau auf GitHub den Tausch mit zwei Kopien der fertigen App durchspielen, auch mit Abbruch mittendrin und mit einem Ordner ohne Schreibrecht. Danach einmal an einem echten Mac.
