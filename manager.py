"""Nedlasting, verifisering, sikkerhetskopi og installerflyt."""
import hashlib
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit
import requests
from packaging.version import Version
from config import DATA
from windows import discover, require_windows, contained

def allowed_url(url):
    u = urlsplit(url)
    return (u.scheme == "https" and u.username is None and u.password is None
            and u.port in (None, 443) and u.hostname in {
        "github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com",
        "github-releases.githubusercontent.com"
    })

def download(program, destination, progress):
    if not program.enabled:
        raise ValueError("Programmet er ikke publisert")
    url = program.url
    digest = hashlib.sha256()
    received = 0
    start = time.monotonic()
    with requests.Session() as session:
        for _ in range(6):
            if not allowed_url(url):
                raise ValueError("Uventet nedlastingsadresse")
            response = session.get(url, stream=True, timeout=(10, 30), allow_redirects=False)
            if response.is_redirect:
                from urllib.parse import urljoin
                url = urljoin(url, response.headers["Location"])
                response.close()
                continue
            break
        else:
            raise ValueError("For mange videresendinger")
        with response:
            if response.status_code != 200:
                raise RuntimeError(f"Nedlasting feilet (HTTP {response.status_code})")
            with destination.open("xb") as f:
                for chunk in response.iter_content(256 * 1024):
                    if not chunk:
                        continue
                    received += len(chunk)
                    if received > program.size:
                        raise ValueError("Filen er større enn oppgitt")
                    f.write(chunk)
                    digest.update(chunk)
                    speed = received / max(time.monotonic() - start, .01) / 1024**2
                    progress(received / program.size, f"Laster ned · {received/1024**2:.1f} MB / {program.size/1024**2:.1f} MB · {speed:.1f} MB/s")
    if received != program.size or digest.hexdigest() != program.sha256:
        raise ValueError("SHA-256 eller filstørrelse stemmer ikke. Installasjonen er blokkert.")
    with destination.open("rb") as f:
        if f.read(2) != b"MZ":
            raise ValueError("Filen er ikke en Windows EXE")
    progress(1, "SHA-256 og størrelse verifisert")

def newer(program, installed):
    if not installed or not installed.version:
        return False
    try:
        return Version(program.version) > Version(installed.version)
    except ValueError:
        return False

def backup(program, installed, progress):
    """Kopierer deklarerte mapper, uten å endre originaler."""
    sources = []
    for env in ("LOCALAPPDATA", "APPDATA"):
        if os.getenv(env):
            base = Path(os.environ[env])
            for rel in program.data_dirs:
                source = contained(base, base / rel)
                if source.exists():
                    sources.append((source, Path(env) / rel))
    if installed:
        for rel in program.legacy_paths:
            source = contained(installed.root, installed.root / rel)
            if source.exists():
                sources.append((source, Path("installasjon") / rel))
    if not sources:
        return None
    progress(None, "Sikkerhetskopierer brukerdata …")
    parent = DATA / "backups" / program.id
    parent.mkdir(parents=True, exist_ok=True)
    target = Path(tempfile.mkdtemp(prefix="backup-", dir=parent))
    try:
        for source, dest in sources:
            dest = target / dest
            dest.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir():
                shutil.copytree(source, dest, symlinks=True, dirs_exist_ok=True)
            else:
                shutil.copy2(source, dest, follow_symlinks=False)
    except Exception:
        shutil.rmtree(target, ignore_errors=True)
        raise
    return target

def install(program, progress):
    require_windows()
    current = discover(program)
    if not program.enabled:
        raise RuntimeError("Programmet er ikke publisert ennå")
    if current and not newer(program, current) and current.version != program.version:
        raise RuntimeError("Nedgradering eller ukjent lokal versjon er blokkert.")
    DATA.mkdir(parents=True, exist_ok=True)
    logs = DATA / "logs"
    logs.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="installer-", dir=DATA) as temp:
        exe = Path(temp) / program.asset
        download(program, exe, progress)
        saved = backup(program, current, progress)
        progress(None, "Kjører installasjonsprogram …")
        log = logs / f"{program.id}-{time.time_ns()}.log"
        proc = subprocess.run([str(exe), "/SP-", "/SILENT", "/NORESTART",
                               "/RESTARTEXITCODE=3010", f"/LOG={log}"], cwd=temp, shell=False)
        if proc.returncode not in (0, 3010):
            raise RuntimeError(f"Installasjonen feilet (kode {proc.returncode}). Logg: {log}")
        progress(None, "Kontrollerer installasjonen …")
        for attempt in range(11):
            result = discover(program)
            if not result:
                reason = f"Fant ikke registeroppføring med AppId {program.app_id}_is1"
            elif not any(path.is_file() for path in (result.executable, *result.extra_launchers.values())):
                reason = f"Fant ikke programfilen: {result.executable}"
            else:
                try:
                    valid_version = Version(result.version) == Version(program.version)
                except ValueError:
                    valid_version = False
                if valid_version:
                    break
                reason = f"Registrert versjon: {result.version!r}. Forventet: {program.version!r}"
            if attempt < 10:
                time.sleep(0.5)
        else:
            raise RuntimeError(f"Installasjon kunne ikke bekreftes: {reason}. Logg: {log}")
        return ("Installert" if not current else "Oppdatert") + (" · Omstart kreves" if proc.returncode == 3010 else "") + (f" · Backup: {saved}" if saved else "")

def uninstall(program, progress):
    require_windows()
    current = discover(program)
    if not current or not current.uninstaller:
        raise RuntimeError("Fant ikke gyldig Inno Setup-avinstallerer.")
    saved = backup(program, current, progress)
    progress(None, "Avinstallerer …")
    proc = subprocess.run([str(current.uninstaller), "/SILENT", "/NORESTART"], cwd=current.root, shell=False)
    if proc.returncode != 0 or discover(program):
        raise RuntimeError(f"Avinstallasjon kunne ikke bekreftes (kode {proc.returncode}).")
    return "Avinstallert" + (f" · Backup: {saved}" if saved else "")
