import sys
import json
import threading
import queue
import time
import os
from pathlib import Path
from types import SimpleNamespace
from tkinter import messagebox, TclError
import customtkinter as ctk
from packaging.version import Version
import theme as t
from config import VERSION, DATA, RESOURCE, REPO
from catalog import parse_catalog, refresh_catalog, local_catalog, write_json
import manager
import windows
from program_icons import executable_icon
import ctypes

if sys.platform == "win32":
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
        "Elektra.Launcher"
    )

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme(t.CTK_THEME)

class Launcher(ctk.CTk):
    def __init__(self, demo=False):
        super().__init__()
        self.demo = demo
        self.title("Elektra Launcher" + (" – DEMO" if demo else ""))
        icon_path = RESOURCE / "Launcher.ico"
        if sys.platform == "win32":
            try:
                if icon_path.is_file():
                    self.iconbitmap(str(icon_path))
                else:
                    print(f"Finner ikke Launcher-ikonet: {icon_path}")
            except TclError as exc:
                print(f"Kunne ikke laste Launcher-ikonet: {exc}")
        self.geometry("1120x760")
        self.minsize(850, 580)
        self.configure(fg_color=t.BG)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.events = queue.Queue()
        self.busy = False
        self.online = False
        self.page = "Hjem"
        self.program_filter = "Alle"
        self.icon_cache = {}
        self.running = {}
        self.history = []
        self.demo_versions = {"elc":"1.2.0", "eks":"2.0.0"}
        raw = json.loads((RESOURCE / "programs.example.json").read_text(encoding="utf-8"))
        if demo:
            for p in raw["programs"]:
                p.update(enabled=True, sha256="0"*64, size=100)
        self.programs = parse_catalog(raw)
        if not demo:
            try:
                self.programs = local_catalog()
            except (OSError, ValueError, KeyError, TypeError):
                pass
        self.settings = {"auto":True, "profiles":{"Kontor":["eks","elc"], "Fest":["eks","elc"], "Utvikling":["elc","simulator"]}}
        if not demo:
            try:
                settings = json.loads((DATA / "settings.json").read_text(encoding="utf-8"))
                if isinstance(settings.get("auto"), bool):
                    self.settings["auto"] = settings["auto"]
                if isinstance(settings.get("profiles"), dict):
                    self.settings["profiles"] = {n: v for n,v in settings["profiles"].items()
                       if isinstance(n,str) and isinstance(v,list) and all(isinstance(i,str) for i in v)}
            except (OSError, ValueError, TypeError, AttributeError):
                pass
        self.status = "Demomodus · ingen endringer på PC-en" if demo else "Frakoblet · sjekker katalog …"
        self.last_progress = ""
        self.make_shell()
        self.render()
        self.after(100, self.poll)
        if not demo:
            self.after(300, self.refresh)
            self.after(300000, self.auto_check)

    def label(self, parent, text, size=14, color=t.TEXT, bold=False, **kwargs):
        return ctk.CTkLabel(parent, text=text, font=(t.FONT,size,"bold" if bold else "normal"), text_color=color, **kwargs)

    def button(self, parent, text, command, secondary=False, **kwargs):
        return ctk.CTkButton(parent, text=text, command=command, font=(t.FONT,13,"bold"),
            fg_color=t.CARD if secondary else t.ACCENT, hover_color=t.ACTIVE if secondary else t.ACCENT_HOVER,
            text_color=t.TEXT, text_color_disabled=t.DISABLED, corner_radius=7, height=36, **kwargs)

    def make_shell(self):
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        side = ctk.CTkFrame(self, width=210, corner_radius=0, fg_color=t.SIDEBAR)
        side.grid(row=0,column=0,sticky="ns")
        side.grid_propagate(False)
        brand = ctk.CTkFrame(side, fg_color="transparent")
        brand.pack(fill="x", padx=18, pady=(28,25))
        self.label(brand,"E+",30,t.TEXT,True).pack(side="left", padx=(0,12))
        b=ctk.CTkFrame(brand,fg_color="transparent"); b.pack(side="left")
        self.label(b,"ELEKTRA",17,bold=True).pack(anchor="w")
        self.label(b,"LAUNCHER",11,t.MUTED).pack(anchor="w")
        self.nav={}
        for name in ("Hjem","Programmer","Nedlastinger","Profiler","Innstillinger"):
            btn=self.button(side,name,lambda n=name:self.navigate(n), secondary=True, anchor="w", width=174)
            btn.pack(padx=18,pady=4)
            self.nav[name]=btn
        self.label(side,f"Versjon {VERSION}" + (" · DEMO" if self.demo else ""),12,t.MUTED).pack(side="bottom",pady=22)
        center=ctk.CTkFrame(self,fg_color=t.BG,corner_radius=0)
        center.grid(row=0,column=1,sticky="nsew")
        self.content=ctk.CTkScrollableFrame(center,fg_color=t.BG,corner_radius=0,
            scrollbar_fg_color=t.SCROLL_TRACK, scrollbar_button_color=t.SCROLL_THUMB,
            scrollbar_button_hover_color=t.SCROLL_HOVER)
        self.content.pack(fill="both",expand=True,padx=20,pady=(14,0))
        self.footer=ctk.CTkFrame(center,fg_color=t.SIDEBAR,corner_radius=0)
        self.footer.pack(fill="x",side="bottom")
        self.progress_label=self.label(self.footer,"",12,t.MUTED,anchor="w",wraplength=680)
        self.progress_label.pack(fill="x",padx=16,pady=(9,2))
        self.bar=ctk.CTkProgressBar(self.footer,fg_color=t.PROGRESS_TRACK,progress_color=t.ACCENT, height=6)
        self.bar.pack(fill="x",padx=16,pady=(0,7)); self.bar.set(0)
        self.status_label=self.label(self.footer,self.status,12,t.MUTED,anchor="w")
        self.status_label.pack(fill="x",padx=16,pady=(0,8))

    def navigate(self,name):
        self.page=name
        self.render()

    def installed(self,p):
        if self.demo:
            version=self.demo_versions.get(p.id)
            return SimpleNamespace(version=version, executable=None, uninstaller=True) if version else None
        return windows.discover(p)

    def is_running(self,p):
        proc=self.running.get(p.id)
        return bool(proc) if self.demo else proc is not None and proc.poll() is None

    def launchable(self, installed):
        return bool(installed and (self.demo or installed.executable.is_file()))

    def app_icon(self, parent, p, installed, size=64):
        image=None
        if installed and not self.demo and self.launchable(installed):
            try:
                exe=installed.executable
                stat=exe.stat()
                key=(str(exe),stat.st_mtime_ns,stat.st_size,size)
                if key not in self.icon_cache:
                    if len(self.icon_cache)>=128:
                        self.icon_cache.clear()
                    raw=executable_icon(exe,t.BANNER,size)
                    self.icon_cache[key]=ctk.CTkImage(light_image=raw,dark_image=raw,size=(size,size)) if raw else None
                image=self.icon_cache[key]
            except (OSError,ValueError,RuntimeError):
                pass
        badge=ctk.CTkFrame(parent,fg_color=t.BANNER,corner_radius=12,width=size+22,height=size+22)
        badge.pack_propagate(False)
        if image:
            ctk.CTkLabel(badge,text="",image=image,text_color=t.TEXT).pack(expand=True)
        else:
            self.label(badge,p.short,22,t.ACCENT_LIGHT,True).pack(expand=True)
        return badge

    def render(self):
        for w in self.content.winfo_children(): w.destroy()
        for name, btn in self.nav.items():
            btn.configure(fg_color=t.ACTIVE if self.page==name else t.SIDEBAR)
        self.label(self.content,self.page,28,bold=True).pack(anchor="w",pady=(5,12))
        getattr(self, {"Hjem":"home","Programmer":"library","Nedlastinger":"downloads",
            "Profiler":"profiles","Innstillinger":"preferences"}[self.page])()
        self.status_label.configure(text=self.status)

    def home(self):
        entries=[(p,self.installed(p)) for p in self.programs]
        entries=[(p,info) for p,info in entries if info]
        self.label(self.content,f"{len(entries)} installerte programmer",13,t.MUTED).pack(anchor="w",pady=(0,14))
        if not entries:
            empty=ctk.CTkFrame(self.content,fg_color=t.CARD,corner_radius=12)
            empty.pack(fill="x",pady=6)
            self.label(empty,"Ingen programmer installert",18,bold=True).pack(pady=(30,8))
            self.label(empty,"Finn og installer programmer under Programmer.",13,t.MUTED).pack(pady=(0,30))
            return
        grid=ctk.CTkFrame(self.content,fg_color="transparent")
        grid.pack(fill="x")
        grid.grid_columnconfigure((0,1),weight=1,uniform="home")
        for i,(p,installed) in enumerate(entries):
            card=ctk.CTkFrame(grid,fg_color=t.CARD,border_width=1,border_color=t.BORDER,corner_radius=12)
            card.grid(row=i//2,column=i%2,padx=6,pady=6,sticky="nsew")
            header=ctk.CTkFrame(card,fg_color="transparent")
            header.pack(fill="x",padx=14,pady=14)
            self.app_icon(header,p,installed).pack(side="left",padx=(0,12))
            info=ctk.CTkFrame(header,fg_color="transparent")
            info.pack(side="left",fill="both",expand=True)
            self.label(info,p.name,16,bold=True,wraplength=145,justify="left").pack(anchor="w",pady=(8,4))
            running=self.is_running(p)
            valid=self.launchable(installed)
            status="Kjører" if running else ("Klar" if valid else "Programfil mangler")
            self.label(info,status,12,t.GREEN if running else t.MUTED if valid else t.RED).pack(anchor="w")
            self.button(card,"Kjører" if running else "Start",lambda p=p:self.start(p),
                state="normal" if valid and not running and not self.busy else "disabled").pack(fill="x",padx=14,pady=(0,14))

    def updates(self):
        return [p for p in self.programs if p.enabled and manager.newer(p,self.installed(p))]

    def set_program_filter(self,value):
        self.program_filter=value
        self.render()

    def library(self):
        entries=[(p,self.installed(p)) for p in self.programs]
        entries=[(p,info) for p,info in entries if p.enabled or info]
        toolbar=ctk.CTkFrame(self.content,fg_color="transparent")
        toolbar.pack(fill="x",pady=(0,12))
        self.label(toolbar,f"{len(entries)} programmer",13,t.MUTED).pack(side="left")
        self.button(toolbar,"Sjekk katalog",self.refresh,secondary=True,state="disabled" if self.busy else "normal").pack(side="right",padx=(8,0))
        ups=self.updates()
        self.button(toolbar,"Oppdater alle",lambda:self.batch(ups),state="normal" if ups and not self.busy and (self.online or self.demo) else "disabled").pack(side="right")
        filters=ctk.CTkSegmentedButton(self.content,values=["Alle","Installert","Ikke installert"],
            command=self.set_program_filter,fg_color=t.CARD,selected_color=t.ACTIVE,
            selected_hover_color=t.ACCENT_HOVER,unselected_color=t.CARD,unselected_hover_color=t.BANNER,
            text_color=t.TEXT,text_color_disabled=t.DISABLED)
        filters.set(self.program_filter)
        filters.pack(anchor="w",pady=(0,12))
        if self.program_filter=="Installert":
            entries=[(p,info) for p,info in entries if info]
        elif self.program_filter=="Ikke installert":
            entries=[(p,info) for p,info in entries if not info]
        if not entries:
            self.label(self.content,"Ingen programmer i denne visningen.",14,t.MUTED).pack(anchor="w",pady=20)
            return
        for p,installed in entries:
            card=ctk.CTkFrame(self.content,fg_color=t.CARD,border_width=1,border_color=t.BORDER,corner_radius=12)
            card.pack(fill="x",pady=5)
            header=ctk.CTkFrame(card,fg_color="transparent")
            header.pack(fill="x",padx=14,pady=(14,8))
            self.app_icon(header,p,installed,48).pack(side="left",padx=(0,13))
            details=ctk.CTkFrame(header,fg_color="transparent")
            details.pack(side="left",fill="both",expand=True)
            self.label(details,p.name,17,bold=True,wraplength=320,justify="left").pack(anchor="w")
            self.label(details,p.description,12,t.MUTED,wraplength=350,justify="left").pack(anchor="w",pady=(3,0))
            running=self.is_running(p)
            update=manager.newer(p,installed)
            available=p.enabled and (self.online or self.demo)
            state="disabled" if self.busy else "normal"
            if installed:
                status=f"Installert · {installed.version or 'ukjent versjon'}"
                if update: status+=f" → {p.version}"
                if running: status+=" · Kjører"
                if not self.launchable(installed): status+=" · Programfil mangler"
                color=t.RED if not self.launchable(installed) else t.YELLOW if update else t.GREEN
            else:
                status=f"Tilgjengelig · v{p.version}"
                color=t.MUTED
            self.label(details,status,12,color,wraplength=350,justify="left").pack(anchor="w",pady=(5,0))
            actions=ctk.CTkFrame(card,fg_color="transparent")
            actions.pack(fill="x",padx=14,pady=(0,14))
            if installed:
                if update:
                    self.button(actions,"Oppdater",lambda p=p:self.batch([p]),state=state if available and not running else "disabled",width=120).pack(side="left")
                elif not self.launchable(installed) and installed.version==p.version:
                    self.button(actions,"Reparer",lambda p=p:self.batch([p]),state=state if available and not running else "disabled",width=120).pack(side="left")
                self.button(actions,"Avinstaller",lambda p=p:self.remove(p),secondary=True,
                    state=state if installed.uninstaller and not running else "disabled",width=120).pack(side="right")
            else:
                self.button(actions,"Installer",lambda p=p:self.batch([p]),state=state if available else "disabled",width=120).pack(side="right")

    def downloads(self):
        self.label(self.content,"Aktivitet i denne økten",13,t.MUTED).pack(anchor="w",pady=(0,12))
        if not self.history:
            self.label(self.content,"Ingen installasjoner eller oppdateringer ennå.",14,t.MUTED).pack(anchor="w",pady=25)
        for name,result,ok in reversed(self.history):
            frame=ctk.CTkFrame(self.content,fg_color=t.CARD); frame.pack(fill="x",pady=5)
            self.label(frame,name,15,bold=True).pack(anchor="w",padx=14,pady=(12,0))
            self.label(frame,result,12,t.GREEN if ok else t.RED,wraplength=620,justify="left").pack(anchor="w",padx=14,pady=(3,12))

    def profiles(self):
        self.label(self.content,"Velg programmene som skal startes sammen.",13,t.MUTED).pack(anchor="w",pady=(0,10))
        for name,ids in list(self.settings["profiles"].items()):
            frame=ctk.CTkFrame(self.content,fg_color=t.CARD); frame.pack(fill="x",pady=6)
            self.label(frame,name,18,bold=True).pack(anchor="w",padx=16,pady=(12,6))
            for p in self.programs:
                v=ctk.BooleanVar(value=p.id in ids)
                ctk.CTkCheckBox(frame,text=p.name,variable=v,fg_color=t.ACCENT,hover_color=t.ACCENT_HOVER,
                    border_color=t.BORDER,checkmark_color=t.CHECKMARK,text_color=t.TEXT,text_color_disabled=t.DISABLED,command=lambda n=name,i=p.id,v=v:self.profile_toggle(n,i,v.get())).pack(anchor="w",padx=16,pady=4)
            row=ctk.CTkFrame(frame,fg_color="transparent"); row.pack(fill="x",padx=16,pady=10)
            self.button(row,"Start profil",lambda n=name:self.run_profile(n),state="disabled" if self.busy else "normal").pack(side="left")
            self.button(row,"Slett",lambda n=name:self.delete_profile(n),secondary=True).pack(side="right")
        row=ctk.CTkFrame(self.content,fg_color="transparent"); row.pack(fill="x",pady=14)
        entry=ctk.CTkEntry(row,placeholder_text="Navn på ny profil",fg_color=t.INPUT,border_color=t.BORDER,text_color=t.TEXT,placeholder_text_color=t.MUTED); entry.pack(side="left",fill="x",expand=True)
        self.button(row,"Legg til",lambda:self.add_profile(entry.get())).pack(side="left",padx=8)

    def profile_toggle(self,name,i,checked):
        ids=self.settings["profiles"][name]
        if checked and i not in ids: ids.append(i)
        if not checked and i in ids: ids.remove(i)
        self.save_settings()

    def delete_profile(self,name):
        if messagebox.askyesno("Slett profil",f"Slette {name}?"):
            self.settings["profiles"].pop(name,None); self.save_settings(); self.render()

    def add_profile(self,name):
        name=name.strip()
        if name and name not in self.settings["profiles"]:
            self.settings["profiles"][name]=[]; self.save_settings(); self.render()

    def run_profile(self,name):
        skipped=[]
        for p in self.programs:
            if p.id in self.settings["profiles"][name]:
                if not self.installed(p): skipped.append(p.short)
                elif not self.is_running(p): self.start(p, redraw=False)
        if skipped: messagebox.showinfo("Oppstartsprofil","Ikke installert: "+", ".join(skipped))
        self.render()

    def preferences(self):
        frame=ctk.CTkFrame(self.content,fg_color=t.CARD); frame.pack(fill="x",pady=5)
        v=ctk.BooleanVar(value=self.settings["auto"])
        ctk.CTkCheckBox(frame,text="Sjekk automatisk etter oppdateringer hvert 5. minutt",variable=v,
            fg_color=t.ACCENT,hover_color=t.ACCENT_HOVER,border_color=t.BORDER,
            checkmark_color=t.CHECKMARK,text_color=t.TEXT,text_color_disabled=t.DISABLED,
            command=lambda:self.set_auto(v.get())).pack(anchor="w",padx=16,pady=18)
        self.label(frame,"Distribusjon",15,bold=True).pack(anchor="w",padx=16)
        self.label(frame,REPO,12,t.MUTED).pack(anchor="w",padx=16,pady=(0,16))
        self.label(frame,"Data, logger og sikkerhetskopier",15,bold=True).pack(anchor="w",padx=16)
        self.label(frame,str(DATA),12,t.MUTED,wraplength=620).pack(anchor="w",padx=16)
        self.button(frame,"Åpne datamappe",self.open_data,secondary=True,state="disabled" if self.demo or os.name!="nt" else "normal").pack(anchor="w",padx=16,pady=14)
        self.label(self.content,"Demomodus kan startes med python main.py --demo.",12,t.MUTED).pack(anchor="w",pady=12)

    def open_data(self):
        DATA.mkdir(parents=True,exist_ok=True); os.startfile(DATA)

    def set_auto(self,value):
        self.settings["auto"]=value; self.save_settings()

    def save_settings(self):
        if not self.demo:
            try: write_json(DATA/"settings.json",self.settings)
            except OSError as e: messagebox.showerror("Lagringsfeil",str(e))

    def start(self,p,redraw=True):
        try:
            installed=self.installed(p)
            if self.busy or self.is_running(p):
                return
            if not self.launchable(installed):
                raise RuntimeError("Fant ikke programfilen. Kontroller installasjonen.")
            if self.demo:
                self.running[p.id]=True
                self.after(2500,lambda key=p.id:self.finish_demo_launch(key))
            else:
                self.running[p.id]=windows.launch(installed)
        except Exception as e: messagebox.showerror("Kunne ikke starte",str(e))
        if redraw: self.render()

    def finish_demo_launch(self,key):
        self.running.pop(key,None)
        self.render()

    def refresh(self):
        if self.busy: return
        if self.demo:
            self.status="Demo · katalog oppdatert"; self.render(); return
        def task():
            try: self.events.put(("catalog",refresh_catalog()))
            except Exception as e: self.events.put(("offline",str(e)))
        self.begin(task,"Henter katalog fra GitHub …")

    def auto_check(self):
        if self.settings["auto"] and not self.busy: self.refresh()
        self.after(300000,self.auto_check)

    def begin(self,task,label):
        self.busy=True; self.progress_label.configure(text=label); self.bar.set(0)
        self.render()
        def guarded():
            try: task()
            except Exception as e: self.events.put(("error",str(e)))
            finally: self.events.put(("done",))
        threading.Thread(target=guarded,daemon=True).start()

    def batch(self,programs):
        if self.busy or not programs: return
        if not self.demo and not self.online: return
        if any(self.is_running(p) for p in programs):
            messagebox.showwarning("Program kjører","Lukk programmene før oppdatering."); return
        if not messagebox.askyesno("Installer / oppdater","Fortsette med "+", ".join(p.short for p in programs)+"?\nLukk programmene først. Sikkerhetskopierer deklarerte brukerdata."):
            return
        def task():
            for p in programs:
                try:
                    if self.demo:
                        for n in range(1,21):
                            time.sleep(.045); self.events.put(("progress",n/20,f"{p.short} · simulerer nedlasting"))
                        self.events.put(("demo-install",p))
                        result="Fullført (demo)"
                    else:
                        result=manager.install(p,lambda f,s:self.events.put(("progress",f,p.short+" · "+s)))
                    self.events.put(("history",p.name,result,True))
                except Exception as e:
                    self.events.put(("history",p.name,str(e),False))
        self.begin(task,"Forbereder …")

    def remove(self,p):
        if self.busy or self.is_running(p): return
        if not messagebox.askyesno("Avinstaller",f"Avinstallere {p.name}?\nLukk programmet først. Deklarerte data sikkerhetskopieres."): return
        def task():
            try:
                if self.demo:
                    time.sleep(.4); self.events.put(("demo-remove",p)); result="Avinstallert (demo)"
                else:
                    result=manager.uninstall(p,lambda f,s:self.events.put(("progress",f,s)))
                self.events.put(("history",p.name,result,True))
            except Exception as e:
                self.events.put(("history",p.name,str(e),False))
        self.begin(task,"Avinstallerer …")

    def poll(self):
        redraw=False
        while True:
            try: event=self.events.get_nowait()
            except queue.Empty: break
            kind,*args=event
            if kind=="progress":
                percent,label=args; self.progress_label.configure(text=label)
                if percent is None:
                    if self.bar.cget("mode")!="indeterminate": self.bar.configure(mode="indeterminate"); self.bar.start()
                else:
                    self.bar.stop(); self.bar.configure(mode="determinate"); self.bar.set(percent)
            elif kind=="catalog":
                self.programs=args[0]; self.online=True; self.status="Tilkoblet · katalog oppdatert"; redraw=True
            elif kind=="offline":
                self.online=False; self.status="Frakoblet · "+args[0][:130]; redraw=True
            elif kind=="demo-install": self.demo_versions[args[0].id]=args[0].version; redraw=True
            elif kind=="demo-remove": self.demo_versions.pop(args[0].id,None); redraw=True
            elif kind=="history":
                self.history.append(tuple(args)); self.last_progress=args[1]; redraw=True
                if not args[2]: messagebox.showerror(args[0],args[1])
            elif kind=="error": messagebox.showerror("Feil",args[0])
            elif kind=="done":
                self.busy=False; self.bar.stop(); self.bar.configure(mode="determinate"); self.bar.set(0)
                self.progress_label.configure(text=self.last_progress or "Klar"); self.last_progress=""; redraw=True
        if not self.demo:
            for k,proc in list(self.running.items()):
                if proc.poll() is not None: self.running.pop(k); redraw=True
        if redraw: self.render()
        self.after(100,self.poll)

    def close(self):
        if self.busy:
            messagebox.showinfo("Operasjon pågår","Vent til installasjonen eller katalogsjekken er ferdig.")
        else: self.destroy()

if __name__ == "__main__":
    Launcher("--demo" in sys.argv).mainloop()
