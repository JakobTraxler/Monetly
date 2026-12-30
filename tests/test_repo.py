"""Schutz vor privaten Daten: So etwas darf nie ins (öffentliche) Repository."""
import subprocess
from pathlib import Path

VERBOTEN = {".xlsx", ".xls", ".xlsm", ".csv", ".db", ".sqlite", ".zip", ".pdf", ".heic"}
BILDER = ("app/assets/", "docs/")


def test_keine_privaten_dateien():
    wurzel = Path(__file__).parent.parent
    r = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=wurzel, capture_output=True, text=True)
    schlecht = [f for f in r.stdout.splitlines() if Path(f).suffix.lower() in VERBOTEN
                or (Path(f).suffix.lower() in {".jpg", ".jpeg", ".png"} and not f.startswith(BILDER))]
    assert not schlecht, f"Private Daten? {schlecht}"
