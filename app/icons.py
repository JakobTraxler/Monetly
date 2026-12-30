"""Linien-Icons (eigene SVGs) und eigene Bilder als Symbole.

Ein Symbol ist ein Text: entweder ein Name aus PATHS oder „bild:<Datei>“ (liegt im Datenordner unter symbole/)."""
from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

PATHS = {
    "uebersicht": '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/>'
                  '<rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
    "einnahmen": '<path d="M12 19V5"/><path d="M5 12l7-7 7 7"/>',
    "ausgaben": '<path d="M12 5v14"/><path d="M19 12l-7 7-7-7"/>',
    "bank": '<path d="M3 10l9-6 9 6"/><path d="M5 10v8M9.5 10v8M14.5 10v8M19 10v8"/><path d="M3 21h18"/>',
    "rechnung": '<path d="M6 2h9l5 5v15H6z"/><path d="M14 2v6h6"/><path d="M9 13h6M9 17h6"/>',
    "equipment": '<path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/>',
    "produkte": '<path d="M3 7l9-4 9 4-9 4z"/><path d="M3 7v10l9 4 9-4V7"/><path d="M12 11v10"/>',
    "kontakte": '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.6 3.4-5.5 6.5-5.5s5.7 1.9 6.5 5.5"/>'
                '<path d="M16 4.5a3.5 3.5 0 010 7M18 14.8c1.8.7 3 2.4 3.5 5.2"/>',
    "einstellungen": '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1'
                     'M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1"/>',
    "fahrten": '<path d="M5 17h14M3 13l2-6h14l2 6v4H3z"/><circle cx="7" cy="17" r="2"/><circle cx="17" cy="17" r="2"/>',
    "anzeigen": '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    "import": '<path d="M12 15V3"/><path d="M7 8l5-5 5 5"/><path d="M5 21h14"/>',
    "export": '<path d="M12 3v12"/><path d="M7 10l5 5 5-5"/><path d="M5 21h14"/>',
    "mail": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>',
    "mahnung": '<path d="M6 16V11a6 6 0 0112 0v5l2 2H4z"/><path d="M10 21h4"/>',
    "bild": '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="M21 17l-5-5-8 8"/>',
    "werkzeug": '<path d="M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4l-2.5 2.5-2.4-.6-.6-2.4z"/>',
    "laptop": '<rect x="4" y="5" width="16" height="11" rx="1.5"/><path d="M2 19h20"/>',
    "lautsprecher": '<rect x="6" y="2" width="12" height="20" rx="2"/><circle cx="12" cy="14" r="4"/><circle cx="12" cy="6.5" r="1.2"/>',
    "musik": '<path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/>',
    "video": '<rect x="2" y="6" width="14" height="12" rx="2"/><path d="M16 10l6-3v10l-6-3z"/>',
    "box": '<path d="M3 7l9-4 9 4v10l-9 4-9-4z"/><path d="M3 7l9 4 9-4M12 11v10"/>',
    "koffer": '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M3 13h18"/>',
    "stern": '<path d="M12 3l2.8 5.7 6.2.9-4.5 4.4 1 6.2L12 17.3 6.5 20.2l1-6.2L3 9.6l6.2-.9z"/>',
    "herz": '<path d="M20.8 5.6a5 5 0 0 0-7.1 0L12 7.3l-1.7-1.7a5 5 0 0 0-7.1 7.1L12 21.5l8.8-8.8a5 5 0 0 0 0-7.1z"/>',
    "pinsel": '<path d="M18 2l4 4-9.5 9.5-4-4z"/><path d="M8.5 11.5C6 12 4 14 4 17c0 1.5-1 2.5-2 3 3 1 7 0 8.5-2.5.8-1.4.6-3 .5-3.5"/>',
    "kalender": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
    "auto": '<path d="M3 13l2-6h14l2 6v5H3z"/><circle cx="7" cy="17" r="1.5"/><circle cx="17" cy="17" r="1.5"/>',
    "ordner": '<path d="M3 6.5A1.5 1.5 0 014.5 5H9l2 2.5h8.5A1.5 1.5 0 0121 9v9a1.5 1.5 0 01-1.5 1.5h-15A1.5 1.5 0 013 18z"/>',
    "dokumente": '<path d="M3 6.5A1.5 1.5 0 014.5 5H9l2 2.5h8.5A1.5 1.5 0 0121 9v9a1.5 1.5 0 01-1.5 1.5h-15A1.5 1.5 0 013 18z"/>'
                 '<path d="M8 13h8M8 16h5"/>',
    "wiki": '<path d="M12 6.5C10 5 7 4.5 3.5 4.5v13.5c3.500 0 6.500.500 8.500 2 2-1.500 5-2 8.500-2V4.500C17 4.500 14 5 12 6.500z"/>'
            '<path d="M12 6.500V20"/>',
    "anleitungen": '<circle cx="12" cy="12" r="9"/><path d="M9.300 9.300a2.800 2.800 0 015.400 1c0 1.900-2.700 2.300-2.700 4"/><path d="M12 17.200v.2"/>',
    "spalten": '<rect x="3" y="4.500" width="18" height="15" rx="2"/><path d="M9 4.500v15M15 4.500v15"/>',
    "papierkorb": '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>',
    "auftraege": '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V5a2 2 0 012-2h4a2 2 0 012 2v2"/>'
                 '<path d="M3 13h18"/><path d="M11 13v2h2v-2"/>',
    "buchungen": '<path d="M7 20V5"/><path d="M3 9l4-4 4 4"/><path d="M17 4v15"/><path d="M13 15l4 4 4-4"/>',
    "clip": '<path d="M16 6l-8.4 8.6a2 2 0 002.8 2.8l8.4-8.6a4 4 0 10-5.6-5.6l-8.4 8.5a6 6 0 108.5 8.5l8.4-8.5"/>',
    "speichern": '<path d="M15.2 3a2 2 0 011.4.6l3.8 3.8a2 2 0 01.6 1.4V19a2 2 0 01-2 2H5a2 2 0 01-2-2V5a2 2 0 012-2z"/>'
                 '<path d="M17 21v-7a1 1 0 00-1-1H8a1 1 0 00-1 1v7"/><path d="M7 3v4a1 1 0 001 1h7"/>',
    "haken": '<path d="M20 6L9 17l-5-5"/>',
    "chevron": '<path d="M6 9l6 6 6-6"/>',
    "suche": '<circle cx="11" cy="11" r="6.5"/><path d="M20.5 20.5L16 16"/>',
    "warnung": '<path d="M12 3.5L2.5 20h19z"/><path d="M12 10v4.5M12 17.3v.2"/>',
    "idee": '<path d="M9 18h6M10 21h4"/><path d="M12 3a6.5 6.5 0 00-4 11.6c.7.6 1 1.2 1 2V15h6v1.6c0-.8.3-1.4 1-2A6.5 6.5 0 0012 3z"/>',
    "brille": '<circle cx="6.5" cy="14" r="3.5"/><circle cx="17.5" cy="14" r="3.5"/><path d="M10 13.4a2.4 2.4 0 014 0M3 13l2.2-6.5M21 13l-2.2-6.5"/>',
    "schloss": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7.5a4 4 0 018 0V11"/>',
    "schluessel": '<circle cx="8" cy="15.5" r="4.5"/><path d="M11.3 12.2L20 3.5M16 7.5l3 3M13.5 10l2 2"/>',
    "uhr": '<circle cx="12" cy="13" r="8"/><path d="M12 8.5V13l3 2M9.5 2.5h5"/>',
    "pause": '<path d="M8.5 5v14M15.5 5v14"/>',
    "stopp": '<rect x="6" y="6" width="12" height="12" rx="1.5"/>',
    "start": '<path d="M7 4.5l12 7.5-12 7.5z"/>',
    "stift": '<path d="M4 20l1-4.5L16.5 4a2 2 0 013 0l.5.5a2 2 0 010 3L8.5 19z"/><path d="M14.5 6l3.5 3.5"/>',
    "karte": '<path d="M3 6l6-2.5 6 2.5 6-2.5V18l-6 2.5L9 18l-6 2.5z"/><path d="M9 3.5V18M15 6v14.5"/>',
    "ort": '<path d="M12 21.5s7-6.600 7-12a7 7 0 00-14 0c0 5.400 7 12 7 12z"/><circle cx="12" cy="9.5" r="2.5"/>',
    "wiederholen": '<path d="M4 11V9.5A3.5 3.5 0 017.5 6H20"/><path d="M17 3l3 3-3 3"/><path d="M20 13v1.5a3.5 3.5 0 01-3.5 3.5H4"/><path d="M7 21l-3-3 3-3"/>',
    "blitz": '<path d="M13 2.5L4.5 13.5H11l-1 8L18.5 10H12z"/>',
    "schliessen": '<path d="M6 6l12 12M18 6L6 18"/>',
    "link": '<path d="M10 14a4 4 0 005.7 0l3.3-3.3a4 4 0 00-5.7-5.7l-1.3 1.3"/><path d="M14 10a4 4 0 00-5.7 0L5 13.3A4 4 0 0010.7 19l1.3-1.3"/>',
    "geld": '<rect x="2.5" y="6" width="19" height="12" rx="2"/><circle cx="12" cy="12" r="2.7"/><path d="M6 12h.1M18 12h.1"/>',
    "person": '<circle cx="12" cy="8" r="4"/><path d="M4.5 21c.8-4 3.8-6 7.5-6s6.7 2 7.5 6"/>',
    "sonne": '<circle cx="12" cy="12" r="4"/><path d="M12 2.5V5M12 19v2.5M2.5 12H5M19 12h2.5M5.3 5.3L7 7M17 17l1.7 1.7M5.3 18.7L7 17M17 7l1.7-1.7"/>',
    "mond": '<path d="M20 14.5A8.5 8.5 0 119.5 4 7 7 0 0020 14.5z"/>',
    "system": '<rect x="3" y="4" width="18" height="12" rx="1.5"/><path d="M9 20h6M12 16v4"/>',
    "tauschen": '<path d="M4 8h15M15 4l4 4-4 4M20 16H5M9 12l-4 4 4 4"/>',
    "abschluss": '<rect x="3" y="4" width="18" height="5" rx="1"/><path d="M5 9v11h14V9"/><path d="M10 13h4"/>',
    "zurueck": '<path d="M9 14L4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',
    "vor": '<path d="M15 14l5-5-5-5"/><path d="M20 9H9.5a5.5 5.5 0 0 0 0 11H13"/>',
    "links": '<path d="M21 6H3M15 12H3M17 18H3"/>',
    "mitte": '<path d="M21 6H3M17 12H7M19 18H5"/>',
    "rechts": '<path d="M21 6H3M21 12H9M21 18H7"/>',
    "textfeld": '<path d="M12 5v14M5 8V5h14v3M9 19h6"/>',
    "flaeche": '<rect x="3" y="5" width="18" height="14" rx="2"/>',
    "linie": '<path d="M4 18L20 6"/>',
    "qr": '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><path d="M14 14h3v3h-3zM21 14v.01M21 21v-3M17 21h.01"/>',
    "feld": '<path d="M8 3H7a2 2 0 0 0-2 2v5a2 2 0 0 1-2 2 2 2 0 0 1 2 2v5a2 2 0 0 0 2 2h1M16 21h1a2 2 0 0 0 2-2v-5a2 2 0 0 1 2-2 2 2 0 0 1-2-2V5a2 2 0 0 0-2-2h-1"/>',
    "tabelle": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 10h18M3 15h18M12 10v10"/>',
    "vorne": '<rect x="8" y="8" width="13" height="13" rx="2"/><path d="M5 16a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2"/>',
    "hinten": '<path d="M3 3h9v9H3z"/><path d="M15 8h4a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-9a2 2 0 0 1-2-2v-4" stroke-dasharray="2 3"/>',
    "kopieren": '<rect x="8" y="8" width="13" height="13" rx="2"/><path d="M4 16V5a2 2 0 0 1 2-2h10"/>',
    "abstand": '<path d="M11 6h10M11 12h10M11 18h10M5 5v14M2.5 7.5L5 5l2.5 2.5M2.5 16.5L5 19l2.5-2.5"/>',
    "motorrad": '<circle cx="5.500" cy="16" r="3.500"/><circle cx="18.500" cy="16" r="3.500"/><path d="M5.500 16l4-6h6l3 6M9.500 10L8 7.500H5.500M15.500 10l-1.500-4h3"/>',
    "bus": '<rect x="3" y="4" width="18" height="13" rx="2"/><path d="M3 11h18M9 4v7M15 4v7"/><circle cx="7.500" cy="18.500" r="1.700"/><circle cx="16.500" cy="18.500" r="1.700"/>',
    "traktor": '<circle cx="7" cy="16" r="5"/><circle cx="18.500" cy="18" r="3"/><path d="M7 11V5h6l2 6h5v4M12 16h3.500"/><circle cx="7" cy="16" r="1.500"/>',
    "anhaenger": '<rect x="6" y="6" width="15" height="9" rx="1.500"/><circle cx="14" cy="17.500" r="2.200"/><path d="M6 14H2"/>',
    "fahrrad": '<circle cx="5.500" cy="16" r="3.500"/><circle cx="18.500" cy="16" r="3.500"/><path d="M5.500 16L9 8.500h6l3.500 7.500M9 8.500l3.500 7.500H5.500M15 8.500L12.500 16M8 6h2.500M15 8.500V5.500h2.500"/>',
    "boot": '<path d="M3 14h18l-3 5.500H6z"/><path d="M12 14V3l6 8h-6M10 5l-4.500 6H10"/>',
    "zapfsaeule": '<path d="M4 21V5a2 2 0 012-2h6a2 2 0 012 2v16M3 21h12M6.500 7h5v4h-5z"/><path d="M14 11h2a2 2 0 012 2v4a1.500 1.500 0 003 0V9l-3-3"/>',
    "tropfen": '<path d="M12 3s6.500 6.800 6.500 11.500a6.500 6.500 0 01-13 0C5.500 9.800 12 3 12 3z"/>',
    "tacho": '<path d="M4.500 18a9 9 0 1115 0"/><path d="M12 14l4-5"/><circle cx="12" cy="14" r="1.300"/>',
    "schild": '<path d="M12 3l8 3v6c0 4.500-3.300 7.800-8 9-4.700-1.200-8-4.500-8-9V6z"/><path d="M9 12l2.200 2.200L15.500 10"/>',
    "sparschwein": '<path d="M4 12.500C4 9 7.500 7 11.500 7c1 0 2 .1 2.900.4L18 5.500V9c.8.700 1.300 1.500 1.600 2.500H21.500v4h-2.300A7 7 0 0117 17.800V20h-3v-1.300a13 13 0 01-5 0V20H6v-2.700A6 6 0 014 12.500z"/><path d="M9 10.300c1.200-.5 2.600-.6 4-.4M16 12v.1"/>',
    "ziel": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
    "haus": '<path d="M3 11l9-7.500 9 7.500"/><path d="M5.500 9.500V20h13V9.500M10 20v-6h4v6"/>',
    "einkauf": '<path d="M3 4h2.500l2.300 11h10l2.200-8H6.300"/><circle cx="9" cy="19" r="1.500"/><circle cx="16.500" cy="19" r="1.500"/>',
    "essen": '<path d="M7 3v7a2.500 2.500 0 01-5 0V3M4.500 12.500V21M4.500 3v6"/><path d="M17 21v-7h-3V8c0-3 1.500-5 4-5v18z"/>',
    "kaffee": '<path d="M4 9h13v6a5 5 0 01-5 5H9a5 5 0 01-5-5z"/><path d="M17 10.500h1.500a2.500 2.500 0 010 5H17M8 3v2.500M12.500 3v2.500"/>',
    "kleidung": '<path d="M8.500 3L3 6.500l2 4 2.500-1V21h9V9.500l2.500 1 2-4L15.500 3a3.500 3.500 0 01-7 0z"/>',
    "arzt": '<rect x="3" y="3" width="18" height="18" rx="4"/><path d="M12 8v8M8 12h8"/>',
    "sport": '<path d="M7 7v10M4 9.500v5M17 7v10M20 9.500v5M7 12h10"/>',
    "spiel": '<rect x="2.500" y="7" width="19" height="11" rx="5"/><path d="M7.500 10.500v4M5.500 12.500h4M15 11v.1M17.500 13.500v.1"/>',
    "handy": '<rect x="7" y="2.500" width="10" height="19" rx="2.200"/><path d="M11 18.500h2"/>',
    "wlan": '<path d="M3 9.500a13 13 0 0118 0M6 13a8.500 8.500 0 0112 0M9 16.300a4.300 4.300 0 016 0"/><path d="M12 19.500v.1"/>',
    "strom": '<path d="M9 3v5M15 3v5M6 8h12v3a6 6 0 01-12 0zM12 17v4"/>',
    "flugzeug": '<path d="M21 3L3 10.500l6.500 3 3 6.500z"/><path d="M21 3L9.500 13.500"/>',
    "tier": '<circle cx="7" cy="8" r="1.800"/><circle cx="12" cy="6" r="1.800"/><circle cx="17" cy="8" r="1.800"/><path d="M12 11c-3 0-5.500 3-5.500 5.500 0 3 3 2.500 5.500 2.500s5.500.5 5.500-2.500C17.500 14 15 11 12 11z"/>',
    "geschenk": '<rect x="3.500" y="8" width="17" height="4"/><path d="M5 12v9h14v-9M12 8v13M12 8C9 8 7 7 7 5s3-2.500 5 3c2-5.500 5-5 5-3s-2 3-5 3z"/>',
    "diagramm": '<path d="M4 4v16h16"/><path d="M8 16v-4M12 16V8M16 16v-6"/>',
    "verlauf": '<path d="M3 17l6-6 4 4 8-9"/><path d="M15.500 6H21v5.500"/>',
    "gehalt": '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V5a2 2 0 012-2h4a2 2 0 012 2v2M12 10.500v6M14.500 11.800c-1.200-1.200-4.800-1-4.800.7 0 2 4.900.8 4.900 2.700 0 1.600-3.600 1.900-5 .5"/>',
    "karte_bank": '<rect x="2.500" y="5" width="19" height="14" rx="2"/><path d="M2.500 9.500h19M6 15h4"/>',
    "reifen": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4"/><path d="M12 3v5M12 16v5M3 12h5M16 12h5"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "tag": '<path d="M3 12V4h8l10 10-8 7z"/><circle cx="7.500" cy="8" r="1.300"/>',
}


def svg_text(name, color="#6b7280", width=1.8):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            f'stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round">{PATHS[name]}</svg>')


BILDER = None                    # Ordner mit eigenen Symbolen (setzt das Hauptfenster)
_fertig = {}                    # (Name, Farbe, Größe) → Icon: in langen Listen steht dasselbe Icon tausendfach


def icon(name, color="#6b7280", size=20):
    from . import theme
    if not (name or "").startswith("bild:") and name not in PATHS:
        name = "tag"
    k = (name, theme.d(color), size)
    ic = _fertig.get(k)
    if ic is None:
        if len(_fertig) > 600:
            _fertig.clear()
        ic = _fertig[k] = _zeichnen(*k)
    return QIcon(ic)


def _zeichnen(name, color, size):
    if name.startswith("bild:"):
        pm = QPixmap(str(BILDER / name[5:])) if BILDER else QPixmap()
        if not pm.isNull():
            pm = pm.scaled(size * 2, size * 2, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            pm.setDevicePixelRatio(2)
            return QIcon(pm)
        name = "tag"
    svg = svg_text(name, color)
    r = QSvgRenderer(QByteArray(svg.encode()))
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    r.render(p, QRectF(0, 0, size * 2, size * 2))
    p.end()
    pm.setDevicePixelRatio(2)
    ic = QIcon(pm)
    ic.addPixmap(pm, QIcon.Selected)            # sonst wird das Symbol in ausgewählten Zeilen blass
    return ic


def img(name, color="#6b7280", size=15):
    """Icon als HTML-Bild – für Texte in QLabels (statt Emojis)."""
    from PySide6.QtCore import QBuffer, QIODevice
    pm = icon(name, color, size).pixmap(size * 2, size * 2)
    pm.setDevicePixelRatio(1)
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    pm.save(buf, "PNG")
    data = bytes(buf.data().toBase64()).decode()
    return f"<img src='data:image/png;base64,{data}' width='{size}' height='{size}' style='vertical-align:middle'>"


def rich(name, text, color="#6b7280", size=15):
    """Icon + (reiner) Text als HTML."""
    import html
    return f"{img(name, color, size)}&nbsp; {html.escape(text)}"


def search_icon(edit):
    """Lupe links ins Suchfeld."""
    from PySide6.QtWidgets import QLineEdit
    edit.addAction(icon("suche", "#9ca3af", 16), QLineEdit.LeadingPosition)
    edit.setProperty("suchfeld", True)


def push(name, text="", color="#374151", size=16):
    """Knopf mit Icon."""
    from PySide6.QtWidgets import QPushButton
    b = QPushButton(f" {text}" if text else "")
    b.setIcon(icon(name, color, size))
    return b
