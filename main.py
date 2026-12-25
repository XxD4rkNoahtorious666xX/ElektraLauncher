"""Elektra Launcher – PySide6-grensesnitt."""
import ctypes
import json
import os
import queue
import sys
import threading
import time
from types import SimpleNamespace

from PySide6.QtCore import QFileInfo, QTimer, Qt, QSize, QPointF, QRectF, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import QFont, QIcon, QPainter, QPixmap, QPen, QColor, QPainterPath
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QFrame, QLabel, QPushButton,
    QVBoxLayout, QHBoxLayout, QGridLayout, QScrollArea, QProgressBar,
    QCheckBox, QLineEdit, QMessageBox, QFileIconProvider, QSizePolicy, QGraphicsOpacityEffect,
)

import theme as t
from config import VERSION, DATA, RESOURCE, REPO
from catalog import parse_catalog, refresh_catalog, local_catalog, write_json
import manager
import windows
from shortcuts import create_desktop_shortcut
from visuals import Ambient, GlowCard, NavIndicator, SmoothProgress, UpdateBadge, SpeedGraph, StartupOverlay
from transfer import Transfer, size_text
import system_status
import elink_status


def nav_icon(kind, color):
    """ELC-style 18 px outline icons, no additional runtime dependencies."""
    pix = QPixmap(36, 36)
    pix.setDevicePixelRatio(2)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color), 1.55)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)

    def line(*points):
        path = QPainterPath(QPointF(*points[0]))
        for point in points[1:]:
            path.lineTo(QPointF(*point))
        painter.drawPath(path)

    if kind == "home":
        line((2, 8), (9, 2), (16, 8))
        line((4, 7), (4, 16), (7, 16), (7, 11), (11, 11), (11, 16), (14, 16), (14, 7))
    elif kind == "apps":
        for x in (2.5, 10):
            for y in (2.5, 10):
                painter.drawRoundedRect(QRectF(x, y, 5.5, 5.5), 1, 1)
    elif kind == "download":
        line((9, 2), (9, 11))
        line((5, 7), (9, 11), (13, 7))
        line((3, 12), (3, 16), (15, 16), (15, 12))
    elif kind == "profiles":
        painter.drawEllipse(QRectF(6, 2, 6, 6))
        path = QPainterPath(QPointF(3, 16))
        path.cubicTo(3, 8.5, 15, 8.5, 15, 16)
        painter.drawPath(path)
    elif kind == "system":
        painter.drawRoundedRect(QRectF(2,3,14,10),1.5,1.5)
        line((6,16),(12,16)); line((9,13),(9,16))
        line((4,8),(7,8),(8.5,5.5),(11,11),(12.5,8),(14,8))
    elif kind == "settings":
        import math
        points = []
        for idx in range(24):
            angle = math.pi * idx / 12
            radius = 7.1 if idx % 3 != 1 else 5.6
            points.append((9 + radius * math.cos(angle), 9 + radius * math.sin(angle)))
        line(*points, points[0])
        painter.drawEllipse(QRectF(6.5, 6.5, 5, 5))
    painter.end()
    return QIcon(pix)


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
        self.transfer = None
        self.transfer_result = ""
        self.download_widgets = None
        self.external_running = set()
        self.process_scan_active = False
        self.process_scan_ok = False
        self.devices = []
        self.device_scan_active = False
        self.device_scan_error = ""
        self.devices_checked = None
        self.splash = None
        self._nav_page = None
        self._fade = None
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
        self.settings = {"auto": True, "animations": True, "profiles": {
            "Kontor": ["eks", "elc"], "Fest": ["eks", "elc"],
            "Utvikling": ["elc", "simulator"]}}
        if not demo:
            try:
                settings = json.loads((DATA / "settings.json").read_text(encoding="utf-8"))
                if isinstance(settings.get("auto"), bool):
                    self.settings["auto"] = settings["auto"]
                if isinstance(settings.get("animations"), bool):
                    self.settings["animations"] = settings["animations"]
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
        self.process_timer = QTimer(self)
        self.process_timer.timeout.connect(self.scan_processes)
        self.process_timer.start(5000)
        self.device_timer = QTimer(self)
        self.device_timer.timeout.connect(self.periodic_device_scan)
        self.device_timer.start(30000)
        if not demo:
            QTimer.singleShot(100, self.scan_processes)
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
        frame = GlowCard(self.settings["animations"]) if name == "card" else QFrame()
        if name != "card":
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
        central = Ambient()
        central.setObjectName("ambient")
        outer = QVBoxLayout(central)
        outer.setContentsMargins(13, 13, 13, 9)
        outer.setSpacing(8)
        self.setCentralWidget(central)
        workspace = QHBoxLayout()
        workspace.setSpacing(8)
        outer.addLayout(workspace, 1)

        side, side_layout = self.frame("sidebar", margins=8, spacing=4)
        side.setFixedWidth(t.SIDEBAR_WIDTH)
        workspace.addWidget(side)
        brand = QWidget()
        brand.setObjectName("navBrand")
        brand_layout = QHBoxLayout(brand)
        brand_layout.setContentsMargins(3, 6, 3, 6)
        brand_layout.setSpacing(7)
        logo = self.label("")
        logo.setFixedSize(34, 34)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setPixmap(QIcon(str(RESOURCE / "Launcher.ico")).pixmap(32, 32))
        brand_layout.addWidget(logo)
        brand_text = QVBoxLayout()
        brand_text.setSpacing(0)
        brand_text.addWidget(self.label("ELEKTRA", "brand"))
        brand_text.addWidget(self.label("LAUNCHER", "brandSub"))
        brand_layout.addLayout(brand_text, 1)
        side_layout.addWidget(brand)
        self.nav = {}
        self.nav_kinds = {}
        for group, items in (
            ("PROGRAMMER", (("Hjem", "home"), ("Programmer", "apps"),
                            ("Nedlastinger", "download"))),
            ("SYSTEM", (("Profiler", "profiles"), ("Systemstatus", "system"), ("Innstillinger", "settings"))),
        ):
            heading = self.label(group, "navGroup")
            side_layout.addWidget(heading)
            for name, kind in items:
                b = self.button(name, lambda n=name: self.navigate(n), "nav")
                b.setCheckable(True)
                b.setFixedHeight(37)
                b.setIconSize(QSize(18, 18))
                self.nav[name] = b
                self.nav_kinds[name] = kind
                side_layout.addWidget(b)
        self.nav_indicator = NavIndicator(side)
        side_layout.addStretch(1)
        version = self.label(f"Versjon {VERSION}" + (" · DEMO" if self.demo else ""), "navVersion")
        side_layout.addWidget(version)
        self.scroll = QScrollArea()
        self.scroll.setObjectName("pages")
        self.scroll.viewport().setObjectName("pageViewport")
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        workspace.addWidget(self.scroll, 1)
        footer, footer_layout = self.frame("footer", margins=10, spacing=5)
        self.progress_label = self.label("Klar", "muted", True)
        self.bar = SmoothProgress(self.settings["animations"])
        self.status_label = self.label(self.status, "muted", True)
        footer_layout.addWidget(self.progress_label)
        footer_layout.addWidget(self.bar)
        footer_layout.addWidget(self.status_label)
        outer.addWidget(footer)

    def navigate(self, name):
        changed = self.page != name
        self.page = name
        self.render(reset_scroll=True, transition=changed)
        if changed and name == "Systemstatus":
            self.scan_processes()
            if self.devices_checked is None or time.monotonic()-self.devices_checked > 25:
                self.scan_devices()

    def play_startup(self):
        if self.settings["animations"]:
            overlay = StartupOverlay(self.centralWidget(), RESOURCE / "Launcher.ico")
            self.splash = overlay
            overlay.destroyed.connect(lambda *_: setattr(self, "splash", None))
            overlay.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self, "splash", None) is not None:
            self.splash.setGeometry(self.centralWidget().rect())
        if hasattr(self,"nav_indicator"):
            QTimer.singleShot(0, self.align_nav)

    def align_nav(self):
        if getattr(self,"nav",None) and self.page in self.nav:
            self.nav_indicator.move_to(self.nav[self.page], False)

    def installed(self, p):
        if self.demo:
            version = self.demo_versions.get(p.id)
            return SimpleNamespace(version=version, executable=None, uninstaller=True) if version else None
        return windows.discover(p)

    def is_running(self, p):
        proc = self.running.get(p.id)
        return bool(proc) if self.demo else ((proc is not None and proc.poll() is None) or p.id in self.external_running)

    def launchable(self, installed):
        return bool(installed and (self.demo or installed.executable.is_file()))

    def app_icon(self, p, installed, size=64):
        tile, layout = self.frame("iconTile", margins=8, spacing=0)
        tile.setFixedSize(size + 20, size + 20)
        label = self.label(p.short, "initials")
        fallback_size = max(9, min(21, int(size / max(1, len(p.short)) / .65)))
        label.setStyleSheet(f"font-size: {fallback_size}px;")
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

    def render(self, reset_scroll=False, transition=False):
        previous = self.scroll.verticalScrollBar().value()
        if self._fade is not None:
            self._fade.stop()
            self._fade = None
        self.download_widgets = None
        old = self.scroll.takeWidget()
        if old:
            old.deleteLater()
        panel = QWidget()
        panel.setObjectName("page")
        self.content = QVBoxLayout(panel)
        self.content.setContentsMargins(12, 8, 12, 12)
        self.content.setSpacing(12)
        self.content.addWidget(self.label(self.page, "heading"))
        for name, b in self.nav.items():
            active = name == self.page
            b.setChecked(active)
            b.setIcon(nav_icon(self.nav_kinds[name], t.ACCENT_LIGHT if active else t.MUTED))
        if self._nav_page != self.page:
            previous_page = self._nav_page
            self._nav_page = self.page
            if previous_page is None:
                QTimer.singleShot(0,self.align_nav)
            else:
                self.nav_indicator.move_to(self.nav[self.page],self.settings["animations"])
        getattr(self, {"Hjem":"home", "Programmer":"library", "Nedlastinger":"downloads",
            "Profiler":"profiles", "Systemstatus":"system_page", "Innstillinger":"preferences"}[self.page])()
        self.content.addStretch(1)
        self.scroll.setWidget(panel)
        if not reset_scroll:
            self.scroll.verticalScrollBar().setValue(previous)
        if transition and self.settings["animations"]:
            effect = QGraphicsOpacityEffect(panel)
            panel.setGraphicsEffect(effect)
            effect.setOpacity(.25)
            animation = QPropertyAnimation(effect,b"opacity",panel)
            animation.setDuration(220)
            animation.setStartValue(.25)
            animation.setEndValue(1.)
            animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._fade = animation
            def complete():
                self._fade = None
                panel.setGraphicsEffect(None)
                animation.deleteLater()
            animation.finished.connect(complete)
            animation.start()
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
            if p.enabled and manager.newer(p, info):
                details.addWidget(UpdateBadge(self.settings["animations"]),0,Qt.AlignmentFlag.AlignLeft)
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
            if update and p.enabled:
                details.addWidget(UpdateBadge(self.settings["animations"]),0,Qt.AlignmentFlag.AlignLeft)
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
        card, layout = self.frame(margins=16)
        title = self.label("Aktiv nedlasting" if self.busy and self.transfer else "Siste nedlasting", "title")
        layout.addWidget(title)
        name = self.label("", "title", True)
        phase = self.label("", "muted", True)
        layout.addWidget(name)
        layout.addWidget(phase)
        row = QHBoxLayout()
        percent = self.label("", "title")
        metric = self.label("", "muted", True)
        row.addWidget(percent)
        row.addStretch(1)
        row.addWidget(metric)
        layout.addLayout(row)
        progress = SmoothProgress(self.settings["animations"])
        progress.setObjectName("downloadProgress")
        layout.addWidget(progress)
        metrics = QHBoxLayout()
        speed = self.label("", "green")
        eta = self.label("", "muted")
        metrics.addWidget(speed)
        metrics.addStretch(1)
        metrics.addWidget(eta)
        layout.addLayout(metrics)
        graph = SpeedGraph()
        layout.addWidget(graph)
        self.content.addWidget(card)
        self.download_widgets = (title, name, phase, percent, metric, progress, speed, eta, graph)
        self.update_download_panel(immediate=True)
        self.content.addWidget(self.label("Aktivitet i denne økten", "title"))
        if not self.history:
            self.content.addWidget(self.label("Ingen fullførte installasjoner eller oppdateringer ennå.", "muted"))
        for program_name, result, ok in reversed(self.history):
            history_card, hl = self.frame()
            hl.addWidget(self.label(program_name, "title", True))
            hl.addWidget(self.label(result, "green" if ok else "red", True))
            self.content.addWidget(history_card)

    def update_download_panel(self, immediate=False):
        if self.page != "Nedlastinger" or not self.download_widgets:
            return
        title, name, phase, percent, metric, progress, speed, eta, graph = self.download_widgets
        x = self.transfer
        if not x:
            title.setText("Nedlastinger")
            name.setText("Ingen nedlasting")
            phase.setText("Installer eller oppdater et program for å se fremdriften.")
            percent.setText("0 %")
            metric.setText("—")
            progress.fraction(0, immediate=True)
            speed.setText("Hastighet: —")
            eta.setText("Tid igjen: —")
            graph.set_samples([])
            return
        title.setText("Aktiv nedlasting" if self.busy and not self.transfer_result else "Siste nedlasting")
        name.setText(f"{x.name}  ·  v{x.version}" + ("  ·  DEMO" if self.demo else ""))
        phase.setText(self.transfer_result or (x.short + " · Laster ned" + (" (demo)" if self.demo else "") if x.speed is not None else x.label))
        fraction = x.fraction
        if fraction is None and not self.busy:
            fraction = 1. if x.downloaded else x.received/max(1,x.size)
        percent.setText("—" if fraction is None else f"{round(fraction*100)} %")
        metric.setText(f"{size_text(x.received)} / {size_text(x.size)}")
        progress.fraction(fraction, immediate=immediate)
        speed.setText(f"{x.speed:.1f} MB/s" if x.speed is not None and not self.transfer_result else "Hastighet: —")
        estimate = x.eta()
        eta.setText(f"Ca. {max(1,round(estimate))} s igjen" if estimate is not None and not self.transfer_result else "Tid igjen: —")
        graph.set_samples(x.samples)

    def scan_processes(self):
        if self.demo or self.process_scan_active:
            return
        paths = {}
        for p in self.programs:
            info = self.installed(p)
            if info and info.executable.is_file():
                paths[p.id] = info.executable
        self.process_scan_active = True
        def work():
            try:
                self.events.put(("process_status", system_status.discover_running(paths), True))
            except Exception:
                self.events.put(("process_status", set(), False))
        threading.Thread(target=work,daemon=True).start()

    def periodic_device_scan(self):
        if self.page == "Systemstatus":
            self.scan_devices()

    def scan_devices(self):
        if self.device_scan_active:
            return
        self.device_scan_active = True
        self.device_scan_error = ""
        if self.page == "Systemstatus":
            self.render()
        def work():
            try:
                if self.demo:
                    time.sleep(.45)
                    devices = [
                        elink_status.Device("Bar – demo", "elink-bar-demo", "192.0.2.10", "ESP32", "0.2.0"),
                        elink_status.Device("Kontor – demo", "elink-kontor-demo", "192.0.2.11", "ESP32-S3", "0.2.0"),
                    ]
                else:
                    devices = elink_status.discover()
                self.events.put(("devices", devices, ""))
            except Exception as e:
                self.events.put(("devices", [], str(e)[:150]))
        threading.Thread(target=work,daemon=True).start()

    def system_page(self):
        installed = [(p,self.installed(p)) for p in self.programs]
        installed = [(p,info) for p,info in installed if info]
        summary = QHBoxLayout()
        summary.addWidget(self.label(f"{sum(self.is_running(p) for p,_ in installed)} aktive programmer", "muted"))
        summary.addStretch(1)
        summary.addWidget(self.button("Oppdater status", self.refresh_system, "secondary", not self.device_scan_active))
        self.content.addLayout(summary)
        card, layout = self.frame(margins=16)
        layout.addWidget(self.label("Elektra-programmer", "title"))
        if not self.demo and not self.process_scan_ok:
            layout.addWidget(self.label("Prosessoversikt er ikke bekreftet. Viser kjente prosesser startet herfra.", "muted", True))
        if not installed:
            layout.addWidget(self.label("Ingen installerte programmer.", "muted"))
        for p,info in installed:
            row=QHBoxLayout()
            row.addWidget(self.app_icon(p,info,28))
            row.addWidget(self.label(p.name, wrap=True),1)
            running=self.is_running(p)
            status="●  Kjører" if running else ("Ikke aktiv" if self.demo or self.process_scan_ok else "Ukjent")
            row.addWidget(self.label(status,"green" if running else "muted"))
            layout.addLayout(row)
        self.content.addWidget(card)
        card, layout = self.frame(margins=16)
        row=QHBoxLayout()
        row.addWidget(self.label("E-Link-enheter", "title"))
        row.addStretch(1)
        row.addWidget(self.label(f"{len(self.devices)} funnet" if self.devices_checked is not None and not self.device_scan_error else "—","muted"))
        layout.addLayout(row)
        if self.demo:
            layout.addWidget(self.label("Demodata – ingen nettverksskanning", "yellow"))
        if self.device_scan_active:
            layout.addWidget(self.label("Søker etter E-Link på lokalnettet …" + (" · viser forrige resultat" if self.devices else ""), "muted", True))
        elif self.device_scan_error:
            layout.addWidget(self.label("Søk feilet: "+self.device_scan_error,"red",True))
        elif self.devices_checked is None:
            layout.addWidget(self.label("Ingen søk utført ennå.","muted"))
        elif not self.devices:
            layout.addWidget(self.label("Ingen E-Link-enheter oppdaget på dette lokalnettet.","muted",True))
        else:
            layout.addWidget(self.label("Sist bekreftet ved siste nettverkssøk.","muted"))
        for dev in self.devices:
            text=self.label(f"{dev.name[:100]}  ·  {dev.ip}","title",True)
            layout.addWidget(text)
            layout.addWidget(self.label(f"{dev.state}  ·  {dev.chip or 'Ukjent brikke'}  ·  {(dev.version or 'Ukjent versjon')[:60]}",
                                        "green" if dev.state=="Online" else "yellow",True))
        self.content.addWidget(card)

    def refresh_system(self):
        self.scan_processes()
        self.scan_devices()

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
        visual=QCheckBox("Bruk grafiske animasjoner")
        visual.setChecked(self.settings["animations"])
        visual.toggled.connect(self.set_animations)
        layout.addWidget(visual)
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

    def set_animations(self, value):
        self.settings["animations"] = value
        self.bar.motion = value
        if not value:
            self.nav_indicator.anim.stop()
            if self.bar.maximum():
                self.bar.fraction(self.bar.target/1000,immediate=True)
        self.align_nav()
        self.save_settings()
        self.render()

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
        self.bar.fraction(0,immediate=True)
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
                total = 36*1024**2 if self.demo else p.size
                self.events.put(("transfer", p.name, p.short, p.version, total))
                try:
                    if self.demo:
                        started=time.monotonic()
                        for n in range(1, 37):
                            time.sleep(.11)
                            f=n/36
                            speed=f*total/1024**2/max(.01,time.monotonic()-started)
                            self.events.put(("progress",f,f"{p.short} · Laster ned (demo) · {speed:.1f} MB/s"))
                        self.events.put(("progress",1,p.short+" · SHA-256 og størrelse verifisert (demo)"))
                        self.events.put(("progress",None,p.short+" · Kjører installasjonsprogram (demo)"))
                        time.sleep(.35)
                        self.events.put(("demo-install", p))
                        result = "Fullført (demo)"
                    else:
                        result = manager.install(p, lambda f,s:self.events.put(("progress",f,p.short+" · "+s)))
                    self.events.put(("history", p.name, result, True))
                except Exception as e:
                    self.events.put(("history", p.name, str(e), False))
        self.begin(task, "Forbereder …")
        self.navigate("Nedlastinger")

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
            if kind == "transfer":
                self.transfer = Transfer(*args)
                self.transfer_result = ""
                self.bar.fraction(0, immediate=True)
                redraw = True
            elif kind == "progress":
                percent, label = args
                self.progress_label.setText(label)
                self.bar.fraction(percent)
                if self.transfer is not None and not self.transfer_result and self.busy:
                    self.transfer.progress(percent, label)
            elif kind == "process_status":
                self.process_scan_active = False
                changed = self.external_running != args[0] or self.process_scan_ok != args[1]
                self.external_running = args[0]
                self.process_scan_ok = args[1]
                redraw = redraw or changed
            elif kind == "devices":
                self.device_scan_active = False
                self.devices, self.device_scan_error = args
                self.devices_checked = time.monotonic()
                redraw = redraw or self.page == "Systemstatus"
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
                if self.transfer and not self.transfer_result and args[0] == self.transfer.name:
                    self.transfer_result = args[1]
                    self.transfer.speed = None
                redraw = True
                if not args[2]:
                    errors.append((args[0], args[1]))
            elif kind == "error":
                if self.transfer and not self.transfer_result:
                    self.transfer_result = "Feil: " + args[0]
                    self.transfer.speed = None
                errors.append(("Feil", args[0]))
            elif kind == "done":
                self.busy = False
                self.bar.fraction(0, immediate=True)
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
        else:
            self.update_download_panel()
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
    QTimer.singleShot(0, window.play_startup)
    sys.exit(app.exec())
