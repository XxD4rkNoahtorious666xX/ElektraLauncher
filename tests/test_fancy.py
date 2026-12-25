import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from transfer import Transfer
from system_status import active_program_ids, discover_running
import elink_status

class TransferTests(unittest.TestCase):
    def test_real_callback_metrics(self):
        t = Transfer("Test", "T", "1.0", 100*1024**2)
        t.progress(.25, "T · Laster ned · 25.0 MB / 100.0 MB · 5.0 MB/s")
        self.assertEqual(t.received,25*1024**2)
        self.assertEqual(t.speed,5)
        self.assertEqual(t.eta(),15)
        t.progress(1,"SHA-256 og størrelse verifisert")
        self.assertTrue(t.downloaded)
        t.progress(None,"Kjører installasjonsprogram …")
        self.assertIsNone(t.fraction)
        self.assertIsNone(t.eta())
        self.assertEqual(t.samples,[5.0])
    def test_bounded_history(self):
        t = Transfer("Test","T","1",1024)
        for _ in range(200):
            t.progress(.2,"Laster ned · 1.0 MB/s")
        self.assertEqual(len(t.samples),180)

class ProcessTests(unittest.TestCase):
    def test_matching_exact_path(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp)
            a=p/"one"/"app.exe"; b=p/"two"/"app.exe"
            self.assertEqual(active_program_ids({"a":a,"b":b},[str(a),None]),{"a"})
    def test_actual_current_process(self):
        import psutil, os
        exe = psutil.Process(os.getpid()).exe()
        self.assertIn("self",discover_running({"self":exe}))

class ELinkTests(unittest.TestCase):
    def test_existing_status_protocol(self):
        data={"name":"Bar","hostname":"bar","version":"0.2.0","chip":"ESP32",
              "apName":"E-Link","serverIp":"","inputs":[],"adminEnabled":False}
        with patch("elink_status.build_opener") as opener:
            read=opener.return_value.open.return_value.__enter__.return_value.read
            read.return_value=json.dumps(data).encode()
            device=elink_status.get_status("192.168.1.22")
            self.assertEqual(device.name,"Bar")
            read.return_value=b'{"name":"Not an E-Link"}'
            self.assertIsNone(elink_status.get_status("192.168.1.22"))
    def test_protected(self):
        with patch("elink_status.build_opener") as opener:
            opener.return_value.open.side_effect=HTTPError(
               "http://192.168.1.3",401,"Unauthorized",{"WWW-Authenticate":'Basic realm="E-Link"'},None)
            self.assertEqual(elink_status.get_status("192.168.1.3").state, "Passordbeskyttet")
