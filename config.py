"""Felles konfigurasjon for launcher og publisering."""
import os
import sys
from pathlib import Path

VERSION = "1.0.0"
REPO = "XxD4rkNoahtorious666xX/Elektra-Download"
MANIFEST_URL = f"https://raw.githubusercontent.com/{REPO}/main/programs.json"
RELEASE_ROOT = f"https://github.com/{REPO}/releases/download"
DATA = Path(os.getenv("LOCALAPPDATA", Path.home() / ".local/share")) / "Elektra" / "Launcher"
RESOURCE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
CACHE = DATA / "catalog.json"
MAX_DOWNLOAD = 4 * 1024**3
MAX_MANIFEST = 1024**2
