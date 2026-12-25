"""Optional GUI smoke test: python tests/smoke_fancy.py (offscreen by default)."""
import os
import sys
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont
from PySide6.QtTest import QTest
from main import Launcher
import theme

app=QApplication([])
app.setStyle("Fusion")
app.setFont(QFont(theme.FONT,10))
app.setStyleSheet(theme.stylesheet())
w=Launcher(True)
w.show()
app.processEvents()
w.play_startup()
QTest.qWait(1500)
assert w.splash is None
for size in ((1120,760),(850,580)):
    w.resize(*size)
    for name in w.nav:
        w.nav[name].click()
        QTest.qWait(50)
        assert w.page==name and w.nav[name].isChecked()
        assert sum(b.isChecked() for b in w.nav.values())==1
    QTest.qWait(300)
w.nav["Systemstatus"].click()
QTest.qWait(700)
assert len(w.devices)==2
w.dialog=lambda *a,**kw:True
program=next(p for p in w.programs if p.id=="simulator")
w.batch([program])
QTest.qWait(2300)
assert w.busy and w.transfer.samples
QTest.qWait(3100)
assert not w.busy and w.transfer_result and w.demo_versions["simulator"]
w.nav["Innstillinger"].click()
QTest.qWait(300)
w.set_animations(False)
w.nav["Hjem"].click()
assert w._fade is None
w.close()
print("PASS: startup, navigation, system page, demo transfer, reduced motion.")
