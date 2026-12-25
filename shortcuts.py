"""Windows-skrivebordssnarveier, uten krav om administratorrettigheter."""
import os
import re
import subprocess
from pathlib import Path

# Fixed script. User/catalog values are passed as environment variables,
# never interpolated into executable PowerShell code.
_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$ws = New-Object -ComObject WScript.Shell
$desktop = $ws.SpecialFolders.Item('Desktop')
if (-not $desktop -or -not (Test-Path -LiteralPath $desktop -PathType Container)) {
    throw 'Fant ikke skrivebordsmappen.'
}
$file = Join-Path $desktop ($env:EL_SHORTCUT_NAME + '.lnk')
if (Test-Path -LiteralPath $file) {
    $existing = $ws.CreateShortcut($file)
    if ($existing.TargetPath -ine $env:EL_SHORTCUT_TARGET) {
        throw 'En annen snarvei med samme navn finnes allerede.'
    }
}
$link = $ws.CreateShortcut($file)
$link.TargetPath = $env:EL_SHORTCUT_TARGET
$link.WorkingDirectory = $env:EL_SHORTCUT_WORKDIR
$link.IconLocation = $env:EL_SHORTCUT_TARGET + ',0'
$link.Description = $env:EL_SHORTCUT_NAME
$link.Arguments = ''
$link.Save()
if (-not (Test-Path -LiteralPath $file -PathType Leaf)) {
    throw 'Snarveien ble ikke lagret.'
}
[Console]::WriteLine($file)
"""

def shortcut_name(value):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', str(value)).strip(' .')[:100].rstrip(' .')
    if not name:
        name = "Elektra-program"
    if re.match(r'^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)', name, re.I):
        name = "Elektra " + name
    return name

def create_desktop_shortcut(program, installed):
    if os.name != "nt":
        raise RuntimeError("Skrivebordssnarveier krever Windows.")
    if not installed or not installed.executable.is_file():
        raise RuntimeError("Fant ikke den installerte programfilen.")
    target = installed.executable.resolve()
    root = installed.root.resolve()
    if not target.is_relative_to(root) or target.suffix.lower() != ".exe":
        raise RuntimeError("Ugyldig programfil.")
    env = os.environ.copy()
    env.update(EL_SHORTCUT_NAME=shortcut_name(program.name),
               EL_SHORTCUT_TARGET=str(target), EL_SHORTCUT_WORKDIR=str(root))
    result = subprocess.run(
        ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", _SCRIPT],
        env=env, capture_output=True, encoding="utf-8", errors="replace",
        timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode != 0:
        detail = result.stderr.strip() or "Windows returnerte en feil."
        raise RuntimeError(detail[:700])
    path = result.stdout.strip()
    if not path:
        raise RuntimeError("Kunne ikke bekrefte snarveien.")
    return Path(path)
