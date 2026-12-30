; Monetly - Installer-Skript fuer Inno Setup 6
; Wird vom GitHub-Workflow verwendet (dist\Monetly muss schon gebaut sein).
; Enthaelt NUR das Programm - keine Buchungen, Belege oder Einstellungen.

#ifndef MyAppVersion
  #define MyAppVersion "0.1.0"
#endif
#define MyAppName "Monetly"
#define MyAppExe  "Monetly.exe"

[Setup]
; Feste ID - NIE aendern, sonst erkennt Windows Updates nicht als dasselbe Programm
AppId={{8EDC1356-440E-4008-B353-09672CC3FF8B}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher=Monetly
; Installation nur fuer den aktuellen Benutzer -> keine Administratorrechte noetig
PrivilegesRequired=lowest
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=dist
OutputBaseFilename=Monetly-Setup
SetupIconFile=app\assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExe}
UninstallDisplayName={#MyAppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Laufendes Monetly vor einem Update schliessen
CloseApplications=yes

[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "Symbol auf dem Desktop anlegen"; GroupDescription: "Zusaetzliche Symbole:"

[Files]
Source: "dist\Monetly\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; alte Programmdateien bei einem Update entfernen (Daten liegen woanders und bleiben)
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{group}\{#MyAppName} deinstallieren"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "Monetly jetzt starten"; Flags: nowait postinstall skipifsilent
; nach einem Update aus Monetly heraus (stille Installation) automatisch wieder starten
Filename: "{app}\{#MyAppExe}"; Flags: nowait; Check: WizardSilent

[Messages]
de.FinishedLabel=Monetly wurde installiert.%n%nDeine Daten (Buchungen, Belege, Sicherungen) liegen getrennt vom Programm im Dokumente-Ordner und bleiben bei Updates und beim Deinstallieren erhalten.
