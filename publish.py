"""Oppdater lokal programs.json fra en ferdig Inno Setup-installasjonsfil."""
import argparse
import hashlib
import json
from pathlib import Path
from catalog import parse_catalog, write_json

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("id")
    ap.add_argument("version")
    ap.add_argument("tag")
    ap.add_argument("installer",type=Path)
    ap.add_argument("--manifest",type=Path,default=Path("programs.json"))
    args=ap.parse_args()
    src=args.manifest if args.manifest.exists() else Path(__file__).with_name("programs.example.json")
    raw=json.loads(src.read_text(encoding="utf-8"))
    p=next((p for p in raw["programs"] if p["id"]==args.id),None)
    if p is None: ap.error("Ukjent program-ID")
    with args.installer.open("rb") as f:
        if f.read(2)!=b"MZ": ap.error("Filen er ikke en Windows EXE")
        f.seek(0)
        h=hashlib.sha256()
        for chunk in iter(lambda:f.read(1024*1024),b""): h.update(chunk)
    p.update(version=args.version, tag=args.tag, asset=args.installer.name, sha256=h.hexdigest(),
             size=args.installer.stat().st_size, enabled=True)
    parse_catalog(raw)
    write_json(args.manifest,raw)
    print(f"Katalog oppdatert: {args.manifest}\nLast opp {args.installer.name} til release {args.tag}, deretter programs.json til main.")
if __name__=="__main__": main()
