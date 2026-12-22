import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
from types import SimpleNamespace

from catalog import parse_catalog, safe_relative
from manager import download, allowed_url, newer, backup
from windows import contained

RAW = json.loads((Path(__file__).resolve().parents[1]/"programs.example.json").read_text())
PAYLOAD = b"MZ" + b"test-data"*1024

def active():
    raw=copy.deepcopy(RAW)
    p=raw["programs"][0]
    p.update(enabled=True,sha256=hashlib.sha256(PAYLOAD).hexdigest(),size=len(PAYLOAD))
    return raw

class Tests(unittest.TestCase):
    def test_manifest(self):
        items=parse_catalog(RAW)
        self.assertEqual(len(items),3)
        self.assertFalse(items[0].enabled)
        self.assertEqual(items[1].extra_launchers[0][0],"client")

    def test_missing_hash(self):
        raw=active(); raw["programs"][0]["sha256"]=""
        with self.assertRaises(ValueError): parse_catalog(raw)

    def test_duplicate_id(self):
        raw=active(); raw["programs"].append(raw["programs"][0])
        with self.assertRaises(ValueError): parse_catalog(raw)

    def test_relative_path(self):
        for path in ["../escape.exe","C:/bad.exe","//server/share","/bad","foo/../bar","CON.exe","a:stream"]:
            with self.subTest(path=path), self.assertRaises(ValueError): safe_relative(path)

    def test_unsafe_data(self):
        raw=active(); raw["programs"][0]["data_dirs"]=["Elektra/Launcher"]
        with self.assertRaises(ValueError): parse_catalog(raw)

    def test_urls(self):
        for url in ["http://github.com/a","https://github.com.evil.test/a","https://evil@github.com/a","https://github.com:8080/a"]:
            self.assertFalse(allowed_url(url))
        self.assertTrue(allowed_url("https://release-assets.githubusercontent.com/a"))

    def test_versions(self):
        p=parse_catalog(active())[0]
        self.assertTrue(newer(p,SimpleNamespace(version="1.1.9")))
        self.assertFalse(newer(p,SimpleNamespace(version="1.10.0")))
        self.assertFalse(newer(p,SimpleNamespace(version="ukjent")))

    def mock_response(self,payload):
        response=MagicMock()
        response.__enter__.return_value=response
        response.status_code=200; response.is_redirect=False
        response.iter_content.return_value=[payload]
        return response

    def test_download_integrity(self):
        program=parse_catalog(active())[0]
        with tempfile.TemporaryDirectory() as tmp, patch("manager.requests.Session") as sess:
            sess.return_value.__enter__.return_value.get.return_value=self.mock_response(PAYLOAD)
            dest=Path(tmp)/"setup.exe"
            download(program,dest,lambda *_:None)
            self.assertEqual(dest.read_bytes(),PAYLOAD)

    def test_reject_corruption(self):
        program=parse_catalog(active())[0]
        with tempfile.TemporaryDirectory() as tmp, patch("manager.requests.Session") as sess:
            sess.return_value.__enter__.return_value.get.return_value=self.mock_response(PAYLOAD[:-1]+b"x")
            with self.assertRaises(ValueError):
                download(program,Path(tmp)/"setup.exe",lambda *_:None)

    def test_reject_oversize(self):
        program=parse_catalog(active())[0]
        with tempfile.TemporaryDirectory() as tmp, patch("manager.requests.Session") as sess:
            sess.return_value.__enter__.return_value.get.return_value=self.mock_response(PAYLOAD+b"x")
            with self.assertRaises(ValueError):
                download(program,Path(tmp)/"setup.exe",lambda *_:None)

    def test_backup_legacy(self):
        program=parse_catalog(active())[0]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"app"; root.mkdir()
            (root/"config.py").write_text("USER DATA")
            with patch("manager.DATA",Path(tmp)/"launcher"), patch.dict("os.environ",{"LOCALAPPDATA":"","APPDATA":""}):
                output=backup(program,SimpleNamespace(root=root),lambda *_:None)
                self.assertEqual((output/"installasjon"/"config.py").read_text(),"USER DATA")
                self.assertEqual((root/"config.py").read_text(),"USER DATA")

    def test_containment(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError): contained(Path(tmp),Path(tmp)/".."/"other")

if __name__=="__main__": unittest.main()
