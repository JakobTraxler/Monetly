#!/bin/bash
# Monetly als Mac-App bauen: bash build_mac.sh → dist/Monetly.app und dist/Monetly-Mac.dmg (für den Chip dieses Macs)
set -e
cd "$(dirname "$0")"
python3 -m venv .venv-mac
source .venv-mac/bin/activate
pip install -q --upgrade pip
pip install -q -r requirements.txt pyinstaller

# Programmsymbol mit Rand nach Apple-Raster
rm -rf build/icon.iconset dist && mkdir -p build/icon.iconset
QT_QPA_PLATFORM=offscreen python3 -c "
from PySide6.QtGui import QGuiApplication; app = QGuiApplication([])
from app import theme
theme.app_pixmap(1024, 0.098).save('build/icon_mac.png')"
for s in 16 32 128 256 512; do
  sips -z $s $s build/icon_mac.png --out build/icon.iconset/icon_${s}x${s}.png >/dev/null
  sips -z $((s*2)) $((s*2)) build/icon_mac.png --out build/icon.iconset/icon_${s}x${s}@2x.png >/dev/null
done
iconutil -c icns build/icon.iconset -o build/Monetly.icns

VERSION=$(python3 -c "from app.core import VERSION; print(VERSION)")
pyinstaller --noconfirm --windowed --name Monetly --icon build/Monetly.icns --osx-bundle-identifier at.monetly.app \
  --add-data "app/assets:app/assets" --add-data "LICENSE:." --hidden-import pi_heif main.py
P=dist/Monetly.app/Contents/Info.plist
/usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $VERSION" $P
/usr/libexec/PlistBuddy -c "Add :CFBundleDevelopmentRegion string de" $P 2>/dev/null || true
codesign --force --deep --sign - dist/Monetly.app      # ohne Signatur startet auf Apple-Chips nichts

if [ -n "$CI" ]; then                                   # Läuft das fertige Programm?
  dist/Monetly.app/Contents/MacOS/Monetly --bautest "$PWD/bautest.txt" || { cat bautest.txt; exit 1; }
  cat bautest.txt
fi

rm -rf build/dmg && mkdir -p build/dmg
cp -R dist/Monetly.app build/dmg/
ln -s /Applications build/dmg/Programme
cp docs/MAC.txt "build/dmg/Bitte zuerst lesen.txt"
for i in 1 2 3; do                                      # hdiutil meldet auf Servern manchmal kurz „beschäftigt“
  hdiutil create -volname "Monetly $VERSION" -srcfolder build/dmg -ov -format UDZO dist/Monetly-Mac.dmg && break
  sleep 5
done
test -f dist/Monetly-Mac.dmg
echo "Fertig: dist/Monetly-Mac.dmg ($(uname -m))"
