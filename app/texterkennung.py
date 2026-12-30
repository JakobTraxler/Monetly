"""Text aus Fotos und PDFs lesen – mit der Texterkennung, die Windows bzw. macOS mitbringt. Nichts verlässt den Computer.

lesen(datei) → [Zeile], Zeile = Text, Spalten durch zwei Leerzeichen getrennt.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .core import BILDENDUNGEN, HEIC, heic_lesen

LESBAR = BILDENDUNGEN | {".pdf"}
_OHNE_FENSTER = 0x08000000 if sys.platform == "win32" else 0

_PS_KOPF = r"""
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null=[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
$m=([System.WindowsRuntimeSystemExtensions].GetMethods()|?{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'})[0]
function W($o,$t){$k=$m.MakeGenericMethod($t).Invoke($null,@($o));$k.Wait(-1)|Out-Null;$k.Result}
$f=W ([Windows.Storage.StorageFile]::GetFileFromPathAsync($env:MONETLY_BILD)) ([Windows.Storage.StorageFile])
"""
_PS_OCR = _PS_KOPF + r"""
$null=[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics,ContentType=WindowsRuntime]
$s=W ($f.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$d=W ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($s)) ([Windows.Graphics.Imaging.BitmapDecoder])
$b=W ($d.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$e=[Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if($e -eq $null){throw 'keine Sprache'}
$r=W ($e.RecognizeAsync($b)) ([Windows.Media.Ocr.OcrResult])
$o=@();foreach($l in $r.Lines){foreach($w in $l.Words){$q=$w.BoundingRect;$o+=,@($w.Text,$q.X,$q.Y,($q.X+$q.Width),($q.Y+$q.Height))}}
ConvertTo-Json -Compress -InputObject @($o)
"""
_PS_PDF = _PS_KOPF + r"""
$null=[Windows.Data.Pdf.PdfDocument,Windows.Data.Pdf,ContentType=WindowsRuntime]
$null=[Windows.Storage.Streams.InMemoryRandomAccessStream,Windows.Storage.Streams,ContentType=WindowsRuntime]
$ma=([System.WindowsRuntimeSystemExtensions].GetMethods()|?{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and !$_.IsGenericMethod})[0]
$p=W ([Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($f)) ([Windows.Data.Pdf.PdfDocument])
$opt=New-Object Windows.Data.Pdf.PdfPageRenderOptions;$opt.DestinationWidth=1700
$s=New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
$ma.Invoke($null,@($p.GetPage(0).RenderToStreamAsync($s,$opt))).Wait(-1)|Out-Null
$q=[System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($s.GetInputStreamAt(0))
$z=[IO.File]::Create($env:MONETLY_ZIEL);$q.CopyTo($z);$z.Close()
"""
_JXA = r"""
ObjC.import('Vision');ObjC.import('AppKit');
function run(a){
 var img=$.NSImage.alloc.initWithContentsOfFile(a[0]);var rep=$.NSBitmapImageRep.imageRepWithData(img.TIFFRepresentation);
 var B=rep.pixelsWide,H=rep.pixelsHigh;
 var h=$.VNImageRequestHandler.alloc.initWithURLOptions($.NSURL.fileURLWithPath(a[0]),$.NSDictionary.dictionary);
 var r=$.VNRecognizeTextRequest.alloc.init;r.recognitionLevel=0;r.usesLanguageCorrection=false;
 r.recognitionLanguages=$(['de-DE','en-US']);
 h.performRequestsError($([r]),null);var o=[];var n=r.results.count;
 for(var i=0;i<n;i++){var x=r.results.objectAtIndex(i);var c=x.topCandidates(1);if(c.count==0)continue;
  var b=x.boundingBox;o.push([ObjC.unwrap(c.objectAtIndex(0).string),b.origin.x*B,(1-b.origin.y-b.size.height)*H,(b.origin.x+b.size.width)*B,(1-b.origin.y)*H]);}
 return JSON.stringify(o);}
"""


class LeseFehler(Exception):
    """Mit verständlichem Text für den Benutzer."""


def moeglich():
    return sys.platform in ("win32", "darwin") or bool(shutil.which("tesseract"))


def _ps(skript, bild, ziel=None):
    env = dict(os.environ, MONETLY_BILD=str(Path(bild).resolve()), MONETLY_ZIEL=str(ziel or ""))
    return subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", skript], capture_output=True, env=env,
                          timeout=90, creationflags=_OHNE_FENSTER)


def als_bild(datei, ordner, kante=2200):
    """Foto (richtig gedreht, passend groß) oder erste PDF-Seite als JPG für Texterkennung und KI. → Pfad"""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QImage, QImageReader, QPainter
    datei, ziel = Path(datei), Path(ordner) / "bild.jpg"
    if datei.suffix.lower() == ".pdf":
        seite = Path(ordner) / "seite.png"
        try:
            if sys.platform == "win32":
                _ps(_PS_PDF, datei, seite)
            elif sys.platform == "darwin":
                subprocess.run(["/usr/bin/sips", "-s", "format", "png", "--resampleWidth", "1700", str(datei), "--out", str(seite)], capture_output=True, timeout=60)
            elif shutil.which("pdftoppm"):
                subprocess.run(["pdftoppm", "-png", "-singlefile", "-r", "200", str(datei), str(seite.with_suffix(""))], capture_output=True, timeout=60)
        except (OSError, subprocess.SubprocessError):
            pass
        bild = QImage(str(seite))
    elif datei.suffix.lower() in HEIC:
        bild = heic_lesen(datei) or QImage()
    else:
        r = QImageReader(str(datei))
        r.setAutoTransform(True)
        r.setDecideFormatFromContent(True)
        bild = r.read()
    if bild.isNull():
        raise LeseFehler("Diese Datei lässt sich nicht als Bild öffnen.")
    g = max(bild.width(), bild.height())
    if g < 1400:                                # kleine Bildschirmfotos vergrößern, sonst leidet die Erkennung
        bild = bild.scaled(bild.width() * 2, bild.height() * 2, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    elif g > kante:
        bild = bild.scaled(kante, kante, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    flach = QImage(bild.size(), QImage.Format_RGB32)
    flach.fill(QColor("white"))
    p = QPainter(flach)
    p.drawImage(0, 0, bild)
    p.end()
    if not flach.save(str(ziel), "JPG", 92):
        raise LeseFehler("Das Bild konnte nicht vorbereitet werden.")
    return ziel


def woerter(bild):
    """[(text, x0, y0, x1, y1)] aus einem Bild"""
    try:
        if sys.platform == "win32":
            r = _ps(_PS_OCR, bild)
            if r.returncode:
                raise LeseFehler("Für die Texterkennung fehlt in Windows ein Sprachpaket (Einstellungen → Zeit und Sprache)." if b"keine Sprache" in r.stderr
                                 else "Die Texterkennung von Windows hat nicht geantwortet.")
            return [tuple(w) for w in json.loads(r.stdout.decode("utf-8", "replace").strip() or "[]")]
        if sys.platform == "darwin":
            r = subprocess.run(["/usr/bin/osascript", "-l", "JavaScript", "-e", _JXA, str(bild)], capture_output=True, timeout=90)
            if r.returncode:
                raise LeseFehler("Die Texterkennung von macOS hat nicht geantwortet.")
            return [tuple(w) for w in json.loads(r.stdout.decode("utf-8", "replace") or "[]")]
        if shutil.which("tesseract"):           # nur zum Entwickeln unter Linux
            r = subprocess.run(["tesseract", str(bild), "-", "-l", "deu", "--psm", "6", "tsv"], capture_output=True, timeout=90)
            out = []
            for z in r.stdout.decode("utf-8", "replace").splitlines()[1:]:
                s = z.split("\t")
                if len(s) >= 12 and s[11].strip() and float(s[10]) > 15:
                    x, y, b, h = map(int, s[6:10])
                    out.append((s[11], x, y, x + b, y + h))
            return out
    except (OSError, subprocess.SubprocessError, ValueError) as e:
        raise LeseFehler("Die Texterkennung hat nicht funktioniert.") from e
    raise LeseFehler("Auf diesem Computer gibt es keine Texterkennung.")


def zeilen(ws):
    """Wörter nach ihrer Höhe zu Zeilen zusammensetzen; große Lücken werden zwei Leerzeichen."""
    out = []
    for w in sorted((w for w in ws if str(w[0]).strip()), key=lambda w: ((w[2] + w[4]) / 2, w[1])):
        m, h = (w[2] + w[4]) / 2, max(w[4] - w[2], 1)
        for z in reversed(out[-4:]):
            v = z[0]
            if abs((v[2] + v[4]) / 2 - m) < 0.55 * min(max(v[4] - v[2], 1), h):
                z.append(w)
                break
        else:
            out.append([w])
    text = []
    for z in out:
        z.sort(key=lambda w: w[1])
        text.append("".join(str(w[0]) if not i else ("  " if w[1] - z[i - 1][3] > 0.8 * max(w[4] - w[2], 1) else " ") + str(w[0]) for i, w in enumerate(z)))
    return text


def lesen(datei):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        return zeilen(woerter(als_bild(datei, t)))
