import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import shortcuts


class ShortcutTests(unittest.TestCase):
    def test_safe_name(self):
        self.assertEqual(shortcuts.shortcut_name("A/B: C"), "A_B_ C")
        self.assertEqual(shortcuts.shortcut_name("CON"), "Elektra CON")
        self.assertEqual(shortcuts.shortcut_name("..."), "Elektra-program")

    def test_windows_invocation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            exe = root / "Program.exe"
            exe.touch()
            installed = SimpleNamespace(root=root, executable=exe)
            program = SimpleNamespace(name="Elektra Test")
            link = root / "Elektra Test.lnk"
            result = SimpleNamespace(returncode=0, stdout=str(link) + "\n", stderr="")
            with patch.object(shortcuts, "os", SimpleNamespace(name="nt", environ={})), \
                 patch.object(shortcuts.subprocess, "run", return_value=result) as run:
                self.assertEqual(shortcuts.create_desktop_shortcut(program, installed), link)
                self.assertEqual(run.call_args.kwargs["env"]["EL_SHORTCUT_TARGET"], str(exe.resolve()))
                self.assertEqual(run.call_args.kwargs["env"]["EL_SHORTCUT_NAME"], "Elektra Test")

    def test_executable_outside_installation_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            exe = base / "outside.exe"
            exe.touch()
            root = base / "installed"
            root.mkdir()
            with patch.object(shortcuts, "os", SimpleNamespace(name="nt", environ={})), \
                 patch.object(shortcuts.subprocess, "run") as run:
                with self.assertRaises(RuntimeError):
                    shortcuts.create_desktop_shortcut(SimpleNamespace(name="Test"),
                                                      SimpleNamespace(root=root, executable=exe))
                run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
