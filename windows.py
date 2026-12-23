"""Oppdag Inno Setup-programmer i Windows-registeret."""
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

@dataclass
class Installed:
    version: str
    root: Path
    executable: Path
    uninstaller: Path | None
    extra_launchers: dict

def contained(root, path):
    root = root.resolve()
    path = path.resolve()
    if not path.is_relative_to(root) or path == root:
        raise ValueError("Filbane utenfor forventet mappe")
    return path

def discover(program):
    if os.name != "nt":
        return None
    import winreg
    key = r"Software\Microsoft\Windows\CurrentVersion\Uninstall" + chr(92) + program.app_id + "_is1"
    fallback = None
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for flag in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY, 0):
            try:
                with winreg.OpenKey(hive, key, 0, winreg.KEY_READ | flag) as h:
                    def read(name):
                        try:
                            return winreg.QueryValueEx(h, name)[0]
                        except OSError:
                            return ""
                    location = read("InstallLocation")
                    if not location or not Path(location).is_absolute():
                        continue
                    root = Path(location).resolve()
                    exe = contained(root, root / program.executable)
                    raw = read("UninstallString").strip()
                    match = re.match(r'^"([^"]+)"|^(.+?\.exe)(?:\s|$)', raw, re.I)
                    uninstaller = None
                    if match:
                        try:
                            candidate = contained(root, Path(match.group(1) or match.group(2)))
                            if re.fullmatch(r"unins\d+\.exe", candidate.name, re.I) and candidate.is_file():
                                uninstaller = candidate
                        except ValueError:
                            pass
                    entries = program.extra_launchers
                    if isinstance(entries, dict):
                        entries = entries.items()
                    result = Installed(read("DisplayVersion"), root, exe, uninstaller, {k: contained(root, root / rel) for k, rel in entries})
                    if any(path.is_file() for path in (result.executable, *result.extra_launchers.values())):
                        return result
                    if fallback is None:
                        fallback = result
            except (OSError, ValueError, TypeError):
                continue
    return fallback

def launch(installed, target=None):
    exe = (installed.extra_launchers.get(target) if target else installed.executable) if installed else None
    if not exe or not exe.is_file():
        raise RuntimeError("Fant ikke programfilen. Kontroller installasjonen.")
    return subprocess.Popen([str(exe)], cwd=installed.root, shell=False)

def require_windows():
    if os.name != "nt":
        raise RuntimeError("Installasjon og avinstallasjon krever Windows.")
