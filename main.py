"""Elektra Launcher – PySide6-grensesnitt."""
import ctypes
import json
import os
import queue
import sys
import threading
import time
from types import SimpleNamespace

from PySide6.QtCore import QFileInfo, QTimer, Qt
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QFrame, QLabel, QPushButton,
    QVBoxLayout, QHBoxLayout, QGridLayout, QScrollArea, QProgressBar,
    QCheckBox, QLineEdit, QMessageBox, QFileIconProvider, QSizePolicy,
)

import theme as t
from config import VERSION, DATA, RESOURCE, REPO
from catalog import parse_catalog, refresh_catalog, local_catalog, write_json
import manager
import windows
from shortcuts import create_desktop_shortcut


class Launcher(QMainWindow):
    def __init__(self, demo=False):
        super().__init__()
        self.demo = demo
        self.setWindowTitle("Elektra Launcher" + (" – DEMO" if demo else ""))
        icon = RESOURCE / "Launcher.ico"
        if icon.is_file():
            self.setWindowIcon(QIcon(str(icon)))
        self.resize(1120, 760)
        self.setMinimumSize(850, 580)
        self.events = queue.Queue()
        self.busy = False
        self.online = False
        self.page = "Hjem"
        self.program_filter = "Alle"
        self.running = {}
        self.history = []
        self.demo_versions = {"elc": "1.2.0", "eks": "2.0.0"}
        self.icon_cache = {}
        self.icon_provider = QFileIconProvider()
        raw = json.loads((RESOURCE / "programs.example.json").read_text(encoding="utf-8"))
        if demo:
            for p in raw["programs"]:
                p.update(enabled=True, sha256="0" * 64, size=100)
        self.programs = parse_catalog(raw)
        if not demo:
            try:
                self.programs = local_catalog()
            except (OSError, ValueError, KeyError, TypeError):
                pass
        self.settings = {"auto": True, "profiles": {
            "Kontor": ["eks", "elc"], "Fest": ["eks", "elc"],
            "Utvikling": ["elc", "simulator"]}}
        if not demo:
            try:
                settings = json.loads((DATA / "settings.json").read_text(encoding="utf-8"))
                if isinstance(settings.get("auto"), bool):
                    self.settings["auto"] = settings["auto"]
                if isinstance(settings.get("profiles"), dict):
                    self.settings["profiles"] = {n: v for n, v in settings["profiles"].items()
                        if isinstance(n, str) and isinstance(v, list) and all(isinstance(i, str) for i in v)}
            except (OSError, ValueError, TypeError, AttributeError):
                pass
        self.status = "Demomodus · ingen endringer på PC-en" if demo else "Frakoblet · sjekker katalog …"
        self.last_progress = ""
        self.make_shell()
        self.render()
        self.poll_timer = QTimer(self)
        self.poll_timer.timeout.connect(self.poll)
        self.poll_timer.start(100)
        self.auto_timer = QTimer(self)
        self.auto_timer.timeout.connect(self.auto_check)
        self.auto_timer.start(300000)
        if not demo:
            QTimer.singleShot(300, self.refresh)

    def label(self, text, role=None, wrap=False):
        widget = QLabel(str(text))
        widget.setTextFormat(Qt.TextFormat.PlainText)
        if role:
            widget.setProperty("role", role)
        widget.setWordWrap(wrap)
        return widget

    def button(self, text, action, role=None, enabled=True):
        widget = QPushButton(text)
        if role:
            widget.setProperty("role", role)
        widget.setCursor(Qt.CursorShape.PointingHandCursor)
        widget.setEnabled(enabled)
        widget.clicked.connect(lambda _checked=False: action())
        return widget

    def frame(self, name="card", horizontal=False, margins=14, spacing=10):
        frame = QFrame()
        frame.setObjectName(name)
        layout = QHBoxLayout(frame) if horizontal else QVBoxLayout(frame)
        layout.setContentsMargins(margins, margins, margins, margins)
        layout.setSpacing(spacing)
        return frame, layout

    def dialog(self, title, text, question=False, error=False):
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(str(text))
        box.setIcon(QMessageBox.Icon.Question if question else
                    QMessageBox.Icon.Critical if error else QMessageBox.Icon.Information)
        if question:
            box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            box.setDefaultButton(QMessageBox.StandardButton.No)
            box.button(QMessageBox.StandardButton.Yes).setText("Ja")
            box.button(QMessageBox.StandardButton.No).setText("Nei")
        else:
            box.setStandardButtons(QMessageBox.StandardButton.Ok)
        return box.exec() == QMessageBox.StandardButton.Yes

    def make_shell(self):
        central = QWidget()
        outer = QHBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.setCentralWidget(central)
        side, side_layout = self.frame("sidebar", margins=16, spacing=8)
        side.setFixedWidth(218)
        outer.addWidget(side)
        brand = self.label("ELEKTRA", "brand")
        side_layout.addWidget(brand)
        side_layout.addWidget(self.label("LAUNCHER", "muted"))
        side_layout.addSpacing(24)
        self.nav = {}
        for name in ("Hjem", "Programmer", "Nedlastinger", "Profiler", "Innstillinger"):
            b = self.button(name, lambda n=name: self.navigate(n), "nav")
            b.setCheckable(True)
            self.nav[name] = b
            side_layout.addWidget(b)
        side_layout.addStretch(1)
        side_layout.addWidget(self.label(f"Versjon {VERSION}" + (" · DEMO" if self.demo else ""), "muted"))
        main = QWidget()
        main_layout = QVBoxLayout(main)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        outer.addWidget(main, 1)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        main_layout.addWidget(self.scroll, 1)
        footer, footer_layout = self.frame("footer", margins=14, spacing=6)
        self.progress_label = self.label("Klar", "muted", True)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setRange(0, 1000)
        self.bar.setValue(0)
        self.status_label = self.label(self.status, "muted", True)
        footer_layout.addWidget(self.progress_label)
        footer_layout.addWidget(self.bar)
        footer_layout.addWidget(self.status_label)
        main_layout.addWidget(footer)

    def navigate(self, name):
        self.page = name
        self.render(reset_scroll=True)

    def installed(self, p):
        if self.demo:
            version = self.demo_versions.get(p.id)
            return SimpleNamespace(version=version, executable=None, uninstaller=True) if version else None
        return windows.discover(p)

    def is_running(self, p):
        proc = self.running.get(p.id)
        return bool(proc) if self.demo else proc is not None and proc.poll() is None

    def launchable(self, installed):
        return bool(installed and (self.demo or installed.executable.is_file()))

    def app_icon(self, p, installed, size=64):
        tile, layout = self.frame("iconTile", margins=8, spacing=0)
        tile.setFixedSize(size + 20, size + 20)
        label = self.label(p.short, "initials")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if installed and not self.demo and self.launchable(installed):
            try:
                exe = installed.executable
                stat = exe.stat()
                key = (str(exe), stat.st_mtime_ns, stat.st_size, size)
                if key not in self.icon_cache:
                    if len(self.icon_cache) >= 128:
                        self.icon_cache.clear()
                    icon = self.icon_provider.icon(QFileInfo(str(exe)))
                    self.icon_cache[key] = icon.pixmap(size, size) if not icon.isNull() else None
                pixmap = self.icon_cache[key]
                if pixmap is not None and not pixmap.isNull():
                    label.setPixmap(pixmap)
            except (OSError, ValueError, RuntimeError):
                pass
        layout.addWidget(label)
        return tile

    def render(self, reset_scroll=False):
        previous = self.scroll.verticalScrollBar().value()
        old = self.scroll.takeWidget()
        if old:
            old.deleteLater()
        panel = QWidget()
        self.content = QVBoxLayout(panel)
        self.content.setContentsMargins(24, 22, 24, 20)
        self.content.setSpacing(12)
        self.content.addWidget(self.label(self.page, "heading"))
        for name, b in self.nav.items():
            b.setChecked(name == self.page)
        getattr(self, {"Hjem":"home", "Programmer":"library", "Nedlastinger":"downloads",
            "Profiler":"profiles", "Innstillinger":"preferences"}[self.page])()
        self.content.addStretch(1)
        self.scroll.setWidget(panel)
        if not reset_scroll:
            self.scroll.verticalScrollBar().setValue(previous)
        self.status_label.setText(self.status)

    def home(self):
        entries = [(p, self.installed(p)) for p in self.programs]
        entries = [(p, info) for p, info in entries if info]
        self.content.addWidget(self.label(f"{len(entries)} installerte programmer", "muted"))
        if not entries:
            card, layout = self.frame()
            layout.addWidget(self.label("Ingen programmer installert", "title"))
            layout.addWidget(self.label("Installer programmer under Programmer.", "muted"))
            self.content.addWidget(card)
            return
        grid = QGridLayout()
        grid.setSpacing(12)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        for i, (p, info) in enumerate(entries):
            card, layout = self.frame(margins=16)
            row = QHBoxLayout()
            row.setSpacing(14)
            row.addWidget(self.app_icon(p, info), 0, Qt.AlignmentFlag.AlignTop)
            details = QVBoxLayout()
            details.addWidget(self.label(p.name, "title", True))
            running = self.is_running(p)
            ready = self.launchable(info)
            details.addWidget(self.label("Kjører" if running else "Klar" if ready else "Programfil mangler",
                                        "green" if running else "muted" if ready else "red", True))
            details.addStretch(1)
            row.addLayout(details, 1)
            layout.addLayout(row)
            layout.addWidget(self.button("Kjører" if running else "Start", lambda p=p: self.start(p),
                enabled=ready and not running and not self.busy))
            grid.addWidget(card, i // 2, i % 2)
        self.content.addLayout(grid)

    def updates(self):
        return [p for p in self.programs if p.enabled and manager.newer(p, self.installed(p))]

    def set_program_filter(self, value):
        self.program_filter = value
        self.render()

    def library(self):
        entries = [(p, self.installed(p)) for p in self.programs]
        entries = [(p, info) for p, info in entries if p.enabled or info]
        toolbar = QHBoxLayout()
        toolbar.addWidget(self.label(f"{len(entries)} programmer", "muted"))
        toolbar.addStretch(1)
        ups = self.updates()
        toolbar.addWidget(self.button("Oppdater alle", lambda: self.batch(ups),
            enabled=bool(ups) and not self.busy and (self.online or self.demo)))
        toolbar.addWidget(self.button("Sjekk katalog", self.refresh, "secondary", not self.busy))
        self.content.addLayout(toolbar)
        filters = QHBoxLayout()
        for v in ("Alle", "Installert", "Ikke installert"):
            b = self.button(v, lambda v=v: self.set_program_filter(v), "filter")
            b.setCheckable(True)
            b.setChecked(v == self.program_filter)
            filters.addWidget(b)
        filters.addStretch(1)
        self.content.addLayout(filters)
        if self.program_filter == "Installert":
            entries = [(p, info) for p, info in entries if info]
        elif self.program_filter == "Ikke installert":
            entries = [(p, info) for p, info in entries if not info]
        if not entries:
            self.content.addWidget(self.label("Ingen programmer i denne visningen.", "muted"))
        for p, info in entries:
            card, layout = self.frame()
            header = QHBoxLayout()
            header.setSpacing(14)
            header.addWidget(self.app_icon(p, info, 48), 0, Qt.AlignmentFlag.AlignTop)
            details = QVBoxLayout()
            details.addWidget(self.label(p.name, "title", True))
            details.addWidget(self.label(p.description, "muted", True))
            running = self.is_running(p)
            update = manager.newer(p, info)
            available = p.enabled and (self.online or self.demo)
            ready = self.launchable(info)
            if info:
                status = f"Installert · {info.version or 'ukjent versjon'}"
                if update:
                    status += f" → {p.version}"
                if running:
                    status += " · Kjører"
                if not ready:
                    status += " · Programfil mangler"
                role = "red" if not ready else "yellow" if update else "green"
            else:
                status, role = f"Tilgjengelig · v{p.version}", "muted"
            details.addWidget(self.label(status, role, True))
            header.addLayout(details, 1)
            layout.addLayout(header)
            actions = QHBoxLayout()
            if info:
                if update:
                    actions.addWidget(self.button("Oppdater", lambda p=p:self.batch([p]),
                        enabled=available and not self.busy and not running))
                elif not ready and info.version == p.version:
                    actions.addWidget(self.button("Reparer", lambda p=p:self.batch([p]),
                        enabled=available and not self.busy and not running))
                actions.addWidget(self.button("Skrivebordssnarvei", lambda p=p:self.shortcut(p),
                    "secondary", ready and not self.busy and (self.demo or os.name == "nt")))
                actions.addStretch(1)
                actions.addWidget(self.button("Avinstaller", lambda p=p:self.remove(p), "secondary",
                    bool(info.uninstaller) and not self.busy and not running))
            else:
                actions.addStretch(1)
                actions.addWidget(self.button("Installer", lambda p=p:self.batch([p]),
                    enabled=available and not self.busy))
            layout.addLayout(actions)
            self.content.addWidget(card)

    def shortcut(self, p):
        if self.busy:
            return
        if self.demo:
            self.dialog("Skrivebordssnarvei", f"Demo: snarvei til {p.name} ville blitt opprettet.")
            return
        try:
            path = create_desktop_shortcut(p, self.installed(p))
            self.dialog("Skrivebordssnarvei", f"Snarveien er opprettet:\n{path}")
        except Exception as e:
            self.dialog("Kunne ikke opprette snarvei", str(e), error=True)

    def downloads(self):
        self.content.addWidget(self.label("Aktivitet i denne økten", "muted"))
        if not self.history:
            self.content.addWidget(self.label("Ingen installasjoner eller oppdateringer ennå.", "muted"))
        for name, result, ok in reversed(self.history):
            card, layout = self.frame()
            layout.addWidget(self.label(name, "title", True))
            layout.addWidget(self.label(result, "green" if ok else "red", True))
            self.content.addWidget(card)

    def profiles(self):
        self.content.addWidget(self.label("Velg programmene som skal startes sammen.", "muted"))
        for name, ids in list(self.settings["profiles"].items()):
            card, layout = self.frame()
            layout.addWidget(self.label(name, "title", True))
            for p in self.programs:
                checkbox = QCheckBox(p.name)
                checkbox.setChecked(p.id in ids)
                checkbox.toggled.connect(lambda checked, n=name, i=p.id:self.profile_toggle(n,i,checked))
                layout.addWidget(checkbox)
            row = QHBoxLayout()
            row.addWidget(self.button("Start profil", lambda n=name:self.run_profile(n), enabled=not self.busy))
            row.addStretch(1)
            row.addWidget(self.button("Slett", lambda n=name:self.delete_profile(n), "secondary"))
            layout.addLayout(row)
            self.content.addWidget(card)
        row = QHBoxLayout()
        entry = QLineEdit()
        entry.setPlaceholderText("Navn på ny profil")
        row.addWidget(entry, 1)
        row.addWidget(self.button("Legg til", lambda:self.add_profile(entry.text())))
        entry.returnPressed.connect(lambda:self.add_profile(entry.text()))
        self.content.addLayout(row)

    def profile_toggle(self, name, i, checked):
        ids = self.settings["profiles"][name]
        if checked and i not in ids:
            ids.append(i)
        if not checked and i in ids:
            ids.remove(i)
        self.save_settings()

    def delete_profile(self, name):
        if self.dialog("Slett profil", f"Slette {name}?", question=True):
            self.settings["profiles"].pop(name, None)
            self.save_settings()
            self.render()

    def add_profile(self, name):
        name = name.strip()
        if name and name not in self.settings["profiles"]:
            self.settings["profiles"][name] = []
            self.save_settings()
            self.render()

    def run_profile(self, name):
        if self.busy:
            return
        skipped = []
        for p in self.programs:
            if p.id in self.settings["profiles"][name]:
                if not self.launchable(self.installed(p)):
                    skipped.append(p.short)
                elif not self.is_running(p):
                    self.start(p, redraw=False)
        if skipped:
            self.dialog("Oppstartsprofil", "Ikke tilgjengelig: " + ", ".join(skipped))
        self.render()

    def preferences(self):
        card, layout = self.frame()
        check = QCheckBox("Sjekk automatisk etter oppdateringer hvert 5. minutt")
        check.setChecked(self.settings["auto"])
        check.toggled.connect(self.set_auto)
        layout.addWidget(check)
        layout.addWidget(self.label("Distribusjon", "title"))
        layout.addWidget(self.label(REPO, "muted", True))
        layout.addWidget(self.label("Data, logger og sikkerhetskopier", "title"))
        layout.addWidget(self.label(str(DATA), "muted", True))
        layout.addWidget(self.button("Åpne datamappe", self.open_data, "secondary",
                                     not self.demo and os.name == "nt"), 0, Qt.AlignmentFlag.AlignLeft)
        self.content.addWidget(card)
        self.content.addWidget(self.label("Demomodus: python main.py --demo", "muted"))

    def open_data(self):
        try:
            DATA.mkdir(parents=True, exist_ok=True)
            os.startfile(DATA)
        except Exception as e:
            self.dialog("Kunne ikke åpne datamappe", str(e), error=True)

    def set_auto(self, value):
        self.settings["auto"] = value
        self.save_settings()

    def save_settings(self):
        if not self.demo:
            try:
                write_json(DATA / "settings.json", self.settings)
            except OSError as e:
                self.dialog("Lagringsfeil", str(e), error=True)

    def start(self, p, redraw=True):
        try:
            info = self.installed(p)
            if self.busy or self.is_running(p):
                return
            if not self.launchable(info):
                raise RuntimeError("Fant ikke programfilen. Kontroller installasjonen.")
            if self.demo:
                self.running[p.id] = True
                QTimer.singleShot(2500, lambda key=p.id:self.finish_demo_launch(key))
            else:
                self.running[p.id] = windows.launch(info)
        except Exception as e:
            self.dialog("Kunne ikke starte", str(e), error=True)
        if redraw:
            self.render()

    def finish_demo_launch(self, key):
        self.running.pop(key, None)
        self.render()

    def refresh(self):
        if self.busy:
            return
        if self.demo:
            self.status = "Demo · katalog oppdatert"
            self.render()
            return
        def task():
            try:
                self.events.put(("catalog", refresh_catalog()))
            except Exception as e:
                self.events.put(("offline", str(e)))
        self.begin(task, "Henter katalog fra GitHub …")

    def auto_check(self):
        if not self.demo and self.settings["auto"] and not self.busy:
            self.refresh()

    def begin(self, task, label):
        self.busy = True
        self.progress_label.setText(label)
        self.bar.setRange(0, 1000)
        self.bar.setValue(0)
        self.render()
        def guarded():
            try:
                task()
            except Exception as e:
                self.events.put(("error", str(e)))
            finally:
                self.events.put(("done",))
        threading.Thread(target=guarded, daemon=True).start()

    def batch(self, programs):
        if self.busy or not programs or (not self.demo and not self.online):
            return
        if any(self.is_running(p) for p in programs):
            self.dialog("Program kjører", "Lukk programmene før oppdatering.")
            return
        if not self.dialog("Installer / oppdater", "Fortsette med " + ", ".join(p.short for p in programs) +
                           "?\nLukk programmene først. Sikkerhetskopierer deklarerte brukerdata.", question=True):
            return
        def task():
            for p in programs:
                try:
                    if self.demo:
                        for n in range(1, 21):
                            time.sleep(.045)
                            self.events.put(("progress", n / 20, p.short + " · simulerer nedlasting"))
                        self.events.put(("demo-install", p))
                        result = "Fullført (demo)"
                    else:
                        result = manager.install(p, lambda f,s:self.events.put(("progress",f,p.short+" · "+s)))
                    self.events.put(("history", p.name, result, True))
                except Exception as e:
                    self.events.put(("history", p.name, str(e), False))
        self.begin(task, "Forbereder …")

    def remove(self, p):
        if self.busy or self.is_running(p):
            return
        if not self.dialog("Avinstaller", f"Avinstallere {p.name}?\nLukk programmet først. Deklarerte data sikkerhetskopieres.", question=True):
            return
        def task():
            try:
                if self.demo:
                    time.sleep(.4)
                    self.events.put(("demo-remove", p))
                    result = "Avinstallert (demo)"
                else:
                    result = manager.uninstall(p, lambda f,s:self.events.put(("progress",f,s)))
                self.events.put(("history", p.name, result, True))
            except Exception as e:
                self.events.put(("history", p.name, str(e), False))
        self.begin(task, "Avinstallerer …")

    def poll(self):
        redraw = False
        errors = []
        while True:
            try:
                kind, *args = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == "progress":
                percent, label = args
                self.progress_label.setText(label)
                if percent is None:
                    self.bar.setRange(0, 0)
                else:
                    self.bar.setRange(0, 1000)
                    self.bar.setValue(max(0, min(1000, int(percent * 1000))))
            elif kind == "catalog":
                self.programs = args[0]
                self.online = True
                self.status = "Tilkoblet · katalog oppdatert"
                redraw = True
            elif kind == "offline":
                self.online = False
                self.status = "Frakoblet · " + args[0][:130]
                redraw = True
            elif kind == "demo-install":
                self.demo_versions[args[0].id] = args[0].version
                redraw = True
            elif kind == "demo-remove":
                self.demo_versions.pop(args[0].id, None)
                redraw = True
            elif kind == "history":
                self.history.append(tuple(args))
                self.last_progress = args[1]
                redraw = True
                if not args[2]:
                    errors.append((args[0], args[1]))
            elif kind == "error":
                errors.append(("Feil", args[0]))
            elif kind == "done":
                self.busy = False
                self.bar.setRange(0, 1000)
                self.bar.setValue(0)
                self.progress_label.setText(self.last_progress or "Klar")
                self.last_progress = ""
                redraw = True
        if not self.demo:
            for k, proc in list(self.running.items()):
                if proc.poll() is not None:
                    self.running.pop(k)
                    redraw = True
        if redraw:
            self.render()
        if errors:
            self.poll_timer.stop()
            try:
                for title, message in errors:
                    self.dialog(title, message, error=True)
            finally:
                self.poll_timer.start(100)

    def closeEvent(self, event):
        if self.busy:
            self.dialog("Operasjon pågår", "Vent til installasjonen eller katalogsjekken er ferdig.")
            event.ignore()
        else:
            event.accept()


if __name__ == "__main__":
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Elektra.Launcher")
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setFont(QFont(t.FONT, 10))
    app.setStyleSheet(t.stylesheet())
    launch_icon = RESOURCE / "Launcher.ico"
    if launch_icon.is_file():
        app.setWindowIcon(QIcon(str(launch_icon)))
    window = Launcher("--demo" in sys.argv)
    window.show()
    sys.exit(app.exec())
