"""Strengt validert katalog. Ingen shell-kommandoer fra manifestet."""
import json
import re
from dataclasses import dataclass
from pathlib import PureWindowsPath
from urllib.parse import quote, urlsplit
import requests
from packaging.version import Version
from config import MANIFEST_URL, RELEASE_ROOT, CACHE, MAX_MANIFEST

def safe_relative(value):
    if not isinstance(value, str) or not value or ":" in value:
        raise ValueError("Ugyldig relativ filbane")
    path = PureWindowsPath(value)
    if path.anchor or any(p in ("..", ".") or p.endswith((" ", ".")) or
                          re.search(r'[<>|"*?\x00-\x1f]', p) for p in path.parts) or not path.parts:
        raise ValueError("Ugyldig relativ filbane")
    if any(p.is_reserved() for p in [path, *path.parents] if p.parts):
        raise ValueError("Reservert filnavn")
    return str(path)

def pattern(value, expr):
    if not isinstance(value, str) or not re.fullmatch(expr, value):
        raise ValueError(f"Ugyldig katalogverdi: {value!r}")
    return value

@dataclass(frozen=True)
class Program:
    id: str
    name: str
    short: str
    description: str
    version: str
    app_id: str
    executable: str
    tag: str
    asset: str
    sha256: str
    size: int
    data_dirs: tuple
    legacy_paths: tuple
    enabled: bool
    extra_launchers: tuple = ()
    @property
    def url(self):
        return f"{RELEASE_ROOT}/{quote(self.tag, safe='')}/{quote(self.asset, safe='')}"

def parse_catalog(raw):
    if not isinstance(raw, dict) or raw.get("schema") != 1 or not isinstance(raw.get("programs"), list):
        raise ValueError("Ukjent katalogformat")
    if len(raw["programs"]) > 100:
        raise ValueError("For mange programmer")
    result = []
    ids = set()
    app_ids = set()
    for p in raw["programs"]:
        ident = pattern(p["id"], r"[a-z0-9_-]{1,60}")
        app_id = pattern(p["app_id"], r"[A-Za-z0-9_.{}-]{1,127}")
        if ident in ids or app_id.casefold() in app_ids:
            raise ValueError("Duplisert ID eller AppId")
        ids.add(ident)
        app_ids.add(app_id.casefold())
        version = str(Version(p["version"]))
        executable = safe_relative(p["executable"])
        if not executable.lower().endswith(".exe"):
            raise ValueError("Programmet må være en EXE")
        enabled = p.get("enabled", True)
        if type(enabled) is not bool:
            raise ValueError("enabled må være boolean")
        tag = pattern(p["tag"], r"[A-Za-z0-9_.-]{1,120}")
        asset = pattern(p["asset"], r"[A-Za-z0-9_.-]{1,150}\.exe")
        sha = p.get("sha256", "")
        size = p.get("size", 0)
        if enabled:
            pattern(sha, r"[a-fA-F0-9]{64}")
            if not isinstance(size, int) or isinstance(size, bool) or not 0 < size <= 4*1024**3:
                raise ValueError("Ugyldig størrelse")
        dirs = []
        for d in p.get("data_dirs", []):
            d = safe_relative(d)
            parts = PureWindowsPath(d).parts
            if len(parts) < 2 or parts[0].lower() != "elektra" or parts[1].lower() == "launcher":
                raise ValueError("Datamapper må ligge under Elektra, utenom Launcher")
            dirs.append(d)
        legacy = tuple(safe_relative(d) for d in p.get("legacy_paths", []))
        strings = [p[k] for k in ("name", "short", "description")]
        if not all(isinstance(s, str) and 0 < len(s) <= 500 for s in strings):
            raise ValueError("Ugyldig programtekst")
        extras = []
        for key, value in p.get("extra_launchers", {}).items():
            pattern(key, r"[a-z0-9_-]{1,40}")
            path = safe_relative(value)
            if not path.lower().endswith(".exe"):
                raise ValueError("Ekstra programfil må være EXE")
            extras.append((key, path))
        result.append(Program(ident,*strings,version,app_id,executable,tag,asset,sha.lower(),size,tuple(dirs),legacy,enabled,tuple(extras)))
    return result

def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)

def refresh_catalog():
    with requests.get(MANIFEST_URL, timeout=(8, 20), stream=True, allow_redirects=False) as response:
        if response.status_code != 200:
            raise RuntimeError(f"GitHub svarte HTTP {response.status_code}")
        chunks = bytearray()
        for chunk in response.iter_content(65536):
            chunks.extend(chunk)
            if len(chunks) > MAX_MANIFEST:
                raise ValueError("Katalogen er for stor")
    raw = json.loads(chunks)
    programs = parse_catalog(raw)
    write_json(CACHE, raw)
    return programs

def local_catalog():
    return parse_catalog(json.loads(CACHE.read_text(encoding="utf-8")))
