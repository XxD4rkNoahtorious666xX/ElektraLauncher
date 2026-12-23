"""Publiser ferdige installasjonsfiler til Launcher-repositoriet."""
import hashlib
import json
import queue
import re
import shutil
import subprocess
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

import customtkinter as ctk
from tkinter import filedialog, messagebox
from packaging.version import Version

from catalog import parse_catalog, write_json
from config import REPO

ROOT = Path(__file__).resolve().parent


@dataclass(frozen=True)
class AccessStatus:
    username: str | None
    allowed: bool
    message: str


def github_api(endpoint, jq):
    """Bruk aktiv GitHub CLI-identitet, uten å hente eller vise token."""
    return subprocess.check_output(
        ("gh", "api", "--hostname", "github.com", endpoint, "--jq", jq),
        cwd=ROOT, text=True, encoding="utf-8", stderr=subprocess.PIPE,
        stdin=subprocess.DEVNULL, timeout=30,
    ).strip()


def check_access():
    """Bare et eksplisitt true fra GitHub åpner publisering."""
    username = None
    try:
        username = github_api("user", ".login")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,99}", username):
            return AccessStatus(None, False, "Kunne ikke bekrefte GitHub-kontoen.")
        push = github_api(f"repos/{REPO}", ".permissions.push")
        if push == "true":
            return AccessStatus(username, True, "Skrivetilgang bekreftet.")
        if push == "false":
            return AccessStatus(username, False, "Kontoen mangler skrivetilgang.")
        return AccessStatus(username, False, "GitHub returnerte ukjent tilgangsstatus.")
    except FileNotFoundError:
        return AccessStatus(None, False, "GitHub CLI (gh) er ikke installert eller i PATH.")
    except subprocess.TimeoutExpired:
        return AccessStatus(username, False, "GitHub svarte ikke. Prøv på nytt.")
    except (subprocess.CalledProcessError, OSError, UnicodeError):
        message = (
            "Kunne ikke bekrefte skrivetilgang. Sjekk nettverk og GitHub-tilgang."
            if username else
            "Kunne ikke bekrefte innlogging. Sjekk nettverk og kjør gh auth login."
        )
        return AccessStatus(username, False, message)


def require_access(expected_user=None):
    status = check_access()
    if not status.allowed:
        raise PermissionError(status.message)
    if expected_user and status.username.casefold() != expected_user.casefold():
        raise PermissionError("GitHub-kontoen er endret. Kontroller tilgangen og bekreft på nytt.")
    return status.username


def run(*args):
    return subprocess.check_output(
        args, cwd=ROOT, text=True, stderr=subprocess.STDOUT
    ).strip()


def publish(ident, version, installer, log, expected_user=None):
    # Kontrollen gjelder også ved direkte bruk av publish(), uten GUI.
    log("Kontrollerer GitHub-tilgang …")
    username = require_access(expected_user)
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Bruk X.Y.Z")
    installer = Path(installer).resolve()
    if not installer.is_file():
        raise FileNotFoundError(f"Finner ikke installasjonsfilen: {installer}")
    raw = json.loads((ROOT / "programs.json").read_text(encoding="utf-8"))
    p = next(x for x in raw["programs"] if x["id"] == ident)
    if p["enabled"] and Version(version) <= Version(p["version"]):
        raise ValueError("Ny versjon må være høyere enn publisert versjon")
    tag = f"{ident}-v{version}"
    if run("git", "branch", "--show-current") != "main":
        raise ValueError("Bytt til main først")
    if run("git", "status", "--porcelain"):
        raise ValueError("Commit lokale endringer først")
    allowed_remotes = (
        f"https://github.com/{REPO}.git", f"https://github.com/{REPO}",
        f"git@github.com:{REPO}.git", f"git@github.com:{REPO}",
    )
    for args in [("origin",), ("--push", "origin")]:
        remote = run("git", "remote", "get-url", *args).rstrip("/")
        if remote.casefold() not in tuple(r.casefold() for r in allowed_remotes):
            raise ValueError("origin peker ikke til Launcher-repoet")
    run("git", "pull", "--ff-only", "origin", "main")
    raw = json.loads((ROOT / "programs.json").read_text(encoding="utf-8"))
    p = next(x for x in raw["programs"] if x["id"] == ident)
    if p["enabled"] and Version(version) <= Version(p["version"]):
        raise ValueError("Versjonen er allerede publisert")
    with tempfile.TemporaryDirectory() as tmp:
        asset = Path(tmp) / f"{ident}_Setup.exe"
        shutil.copyfile(installer, asset)
        with asset.open("rb") as f:
            if f.read(2) != b"MZ":
                raise ValueError("Ikke en EXE")
            f.seek(0)
            sha = hashlib.file_digest(f, "sha256").hexdigest()
        p.update(version=version, tag=tag, asset=asset.name, sha256=sha,
                 size=asset.stat().st_size, enabled=True)
        parse_catalog(raw)
        # Sjekk på nytt rett før første eksterne skriveoperasjon.
        require_access(username)
        log("Oppretter release og laster opp EXE …")
        run("gh", "release", "create", tag, str(asset),
            "--repo", f"github.com/{REPO}", "--target", run("git", "rev-parse", "HEAD"),
            "--title", f'{p["name"]} {version}', "--notes", f"Versjon {version}")
        log("Oppdaterer katalog …")
        write_json(ROOT / "programs.json", raw)
        run("git", "add", "--", "programs.json")
        run("git", "commit", "-m", f"Publish {ident} {version}")
        run("git", "push", "origin", "main")
    log("Publisert!")


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Elektra Publisher")
        self.geometry("700x660")
        self.minsize(580, 600)
        self.q = queue.Queue()
        self.access = AccessStatus(None, False, "Kontrollerer tilgang …")
        self.checking = False
        self.publishing = False

        self.programs = json.loads((ROOT / "programs.json").read_text(encoding="utf-8"))["programs"]
        self.ids = {p["name"]: p for p in self.programs}

        ctk.CTkLabel(self, text="Elektra Publisher", font=("Arial", 25, "bold")).pack(pady=18)
        panel = ctk.CTkFrame(self, corner_radius=10)
        panel.pack(fill="x", padx=25, pady=(0, 16))
        top = ctk.CTkFrame(panel, fg_color="transparent")
        top.pack(fill="x", padx=14, pady=(12, 0))
        ctk.CTkLabel(top, text="GitHub-tilgang", font=("Arial", 16, "bold")).pack(side="left")
        self.refresh = ctk.CTkButton(top, text="Sjekk tilgang", width=120,
                                     command=self.refresh_access)
        self.refresh.pack(side="right")
        self.account = ctk.CTkLabel(panel, text="Konto: –", anchor="w")
        self.account.pack(fill="x", padx=14, pady=(8, 0))
        ctk.CTkLabel(panel, text=f"Repo: {REPO}", anchor="w", wraplength=500,
                     justify="left").pack(fill="x", padx=14)
        self.status = ctk.CTkLabel(panel, text="Kontrollerer tilgang …",
                                   anchor="w", justify="left", wraplength=500)
        self.status.pack(fill="x", padx=14, pady=(4, 12))

        self.choice = ctk.CTkOptionMenu(self, values=list(self.ids), command=self.select)
        self.choice.pack(fill="x", padx=25)
        self.version = ctk.CTkEntry(self)
        self.version.pack(fill="x", padx=25, pady=8)
        row = ctk.CTkFrame(self)
        row.pack(fill="x", padx=25)
        for i, name in enumerate(("Major", "Minor", "Patch")):
            ctk.CTkButton(row, text=name, command=lambda i=i: self.bump(i)).pack(
                side="left", expand=True, fill="x", padx=3, pady=4)
        self.path = ctk.CTkEntry(self, placeholder_text="Installasjonsfil")
        self.path.pack(fill="x", padx=25, pady=8)
        ctk.CTkButton(self, text="Velg ferdig EXE", command=self.pick).pack()
        self.go = ctk.CTkButton(self, text="Publiser", command=self.start, state="disabled")
        self.go.pack(pady=10)
        self.output = ctk.CTkTextbox(self)
        self.output.pack(fill="both", expand=True, padx=25, pady=10)
        self.select(self.choice.get())
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(100, self.poll)
        self.after(0, self.refresh_access)

    def update_buttons(self):
        can_publish = self.access.allowed and not self.checking and not self.publishing
        self.go.configure(state="normal" if can_publish else "disabled")
        self.refresh.configure(state="disabled" if self.checking or self.publishing else "normal")

    def refresh_access(self):
        if self.checking or self.publishing:
            return
        self.checking = True
        self.access = AccessStatus(None, False, "Kontrollerer tilgang …")
        self.account.configure(text="Konto: –")
        self.status.configure(text=self.access.message, text_color=("#956500", "#FFCC66"))
        self.update_buttons()

        def work():
            try:
                result = check_access()
            except Exception:
                result = AccessStatus(None, False, "Kunne ikke kontrollere tilgang.")
            self.q.put(("access", result))
        threading.Thread(target=work, daemon=True).start()

    def select(self, name):
        self.version.delete(0, "end")
        self.version.insert(0, self.ids[name]["version"])

    def bump(self, i):
        try:
            v = list(map(int, self.version.get().split(".")))
            if len(v) != 3 or min(v) < 0:
                raise ValueError
            v[i] += 1
            v[i + 1:] = [0] * (2 - i)
            self.version.delete(0, "end")
            self.version.insert(0, ".".join(map(str, v)))
        except ValueError:
            messagebox.showerror("Versjon", "Bruk X.Y.Z")

    def pick(self):
        p = filedialog.askopenfilename(filetypes=[("Windows EXE", "*.exe")])
        if p:
            self.path.delete(0, "end")
            self.path.insert(0, p)

    def start(self):
        if self.checking or self.publishing or not self.access.allowed:
            return
        ident = self.ids[self.choice.get()]["id"]
        v, p = self.version.get(), self.path.get()
        user = self.access.username
        if not messagebox.askyesno(
            "Publiser", f"Publiser {ident} {v} offentlig som {user}?\n"
            f"Bekreft at AppVersion i installasjonsfilen er {v}."
        ):
            return
        self.publishing = True
        self.update_buttons()

        def work():
            success = False
            try:
                publish(ident, v, p, lambda s: self.q.put(("log", s)), expected_user=user)
                success = True
            except Exception as e:
                self.q.put(("log", f'FEIL: {e}\n{getattr(e, "output", "")}'))
            finally:
                self.q.put(("done", success))
        threading.Thread(target=work, daemon=True).start()

    def poll(self):
        while not self.q.empty():
            event, value = self.q.get()
            if event == "access":
                self.checking = False
                self.access = value
                self.account.configure(text=f"Konto: {value.username or 'Ikke bekreftet'}")
                color = ("#18753B", "#70D99B") if value.allowed else ("#B3261E", "#FF8B8B")
                label = "Godkjent" if value.allowed else "Publisering sperret"
                self.status.configure(text=f"{label} – {value.message}", text_color=color)
                self.update_buttons()
            elif event == "done":
                self.publishing = False
                if value:
                    try:
                        self.programs = json.loads((ROOT / "programs.json").read_text(
                            encoding="utf-8"))["programs"]
                        self.ids = {p["name"]: p for p in self.programs}
                        self.choice.configure(values=list(self.ids))
                        if self.choice.get() in self.ids:
                            self.select(self.choice.get())
                    except (OSError, ValueError, KeyError):
                        self.output.insert("end", "Katalogen kunne ikke oppdateres i vinduet. Start på nytt.\n")
                self.refresh_access()
            elif event == "log":
                self.output.insert("end", value + "\n")
                self.output.see("end")
        self.after(100, self.poll)

    def close(self):
        if self.publishing:
            messagebox.showinfo("Publisering pågår", "Vent til publiseringen er ferdig før du lukker.")
            return
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
