"""Publiser ferdige installasjonsfiler til Launcher-repositoriet."""
import json, subprocess, threading, queue, tempfile, hashlib, re
from pathlib import Path
import customtkinter as ctk
from tkinter import filedialog, messagebox
from packaging.version import Version
from catalog import parse_catalog, write_json
from config import REPO
ROOT=Path(__file__).resolve().parent

def run(*args):
    return subprocess.check_output(args,cwd=ROOT,text=True,stderr=subprocess.STDOUT).strip()

def publish(ident, version, installer, log):
    if not re.fullmatch(r'\d+\.\d+\.\d+',version): raise ValueError('Bruk X.Y.Z')
    installer=Path(installer).resolve()
    raw=json.loads((ROOT/'programs.json').read_text(encoding='utf-8'))
    p=next(x for x in raw['programs'] if x['id']==ident)
    if p['enabled'] and Version(version)<=Version(p['version']): raise ValueError('Ny versjon må være høyere enn publisert versjon')
    tag=f'{ident}-v{version}'
    if run('git','branch','--show-current')!='main': raise ValueError('Bytt til main først')
    if run('git','status','--porcelain'): raise ValueError('Commit lokale endringer først')
    remote=run('git','remote','get-url','origin').rstrip('/')
    if remote not in (f'https://github.com/{REPO}.git',f'https://github.com/{REPO}',f'git@github.com:{REPO}.git'): raise ValueError('origin peker ikke til Launcher-repoet')
    run('gh','auth','status'); run('git','pull','--ff-only','origin','main')
    raw=json.loads((ROOT/'programs.json').read_text(encoding='utf-8')); p=next(x for x in raw['programs'] if x['id']==ident)
    if p['enabled'] and Version(version)<=Version(p['version']): raise ValueError('Versjonen er allerede publisert')
    with tempfile.TemporaryDirectory() as tmp:
        import shutil
        asset=Path(tmp)/f'{ident}_Setup.exe'; shutil.copyfile(installer,asset)
        with asset.open('rb') as f:
            if f.read(2)!=b'MZ': raise ValueError('Ikke en EXE')
            f.seek(0); sha=hashlib.file_digest(f,'sha256').hexdigest()
        p.update(version=version,tag=tag,asset=asset.name,sha256=sha,size=asset.stat().st_size,enabled=True)
        parse_catalog(raw)
        log('Oppretter release og laster opp EXE …')
        run('gh','release','create',tag,str(asset),'--repo',REPO,'--target',run('git','rev-parse','HEAD'),'--title',f'{p["name"]} {version}','--notes',f'Versjon {version}')
        log('Oppdaterer katalog …'); write_json(ROOT/'programs.json',raw)
        run('git','add','--','programs.json'); run('git','commit','-m',f'Publish {ident} {version}'); run('git','push','origin','main')
    log('Publisert!')

class App(ctk.CTk):
    def __init__(self):
        super().__init__(); self.title('Elektra Publisher'); self.geometry('660x480'); self.q=queue.Queue()
        self.programs=json.loads((ROOT/'programs.json').read_text(encoding='utf-8'))['programs']
        self.ids={p['name']:p for p in self.programs}
        ctk.CTkLabel(self,text='Elektra Publisher',font=('Arial',25,'bold')).pack(pady=18)
        self.choice=ctk.CTkOptionMenu(self,values=list(self.ids),command=self.select); self.choice.pack(fill='x',padx=25)
        self.version=ctk.CTkEntry(self); self.version.pack(fill='x',padx=25,pady=8)
        row=ctk.CTkFrame(self); row.pack(fill='x',padx=25)
        for i,name in enumerate(('Major','Minor','Patch')): ctk.CTkButton(row,text=name,command=lambda i=i:self.bump(i)).pack(side='left',expand=True,padx=3,pady=4)
        self.path=ctk.CTkEntry(self,placeholder_text='Installasjonsfil'); self.path.pack(fill='x',padx=25,pady=8)
        ctk.CTkButton(self,text='Velg ferdig EXE',command=self.pick).pack()
        self.go=ctk.CTkButton(self,text='Publiser',command=self.start); self.go.pack(pady=10)
        self.output=ctk.CTkTextbox(self); self.output.pack(fill='both',expand=True,padx=25,pady=10)
        self.select(self.choice.get()); self.after(100,self.poll)
    def select(self,name):
        self.version.delete(0,'end'); self.version.insert(0,self.ids[name]['version'])
    def bump(self,i):
        try: v=list(map(int,self.version.get().split('.'))); assert len(v)==3; v[i]+=1; v[i+1:]=[0]*(2-i); self.version.delete(0,'end'); self.version.insert(0,'.'.join(map(str,v)))
        except Exception: messagebox.showerror('Versjon','Bruk X.Y.Z')
    def pick(self):
        p=filedialog.askopenfilename(filetypes=[('Windows EXE','*.exe')]);
        if p: self.path.delete(0,'end'); self.path.insert(0,p)
    def start(self):
        ident=self.ids[self.choice.get()]['id']; v=self.version.get(); p=self.path.get()
        if not messagebox.askyesno('Publiser',f'Publiser {ident} {v} offentlig?\nBekreft at AppVersion i installasjonsfilen er {v}.'): return
        self.go.configure(state='disabled')
        def work():
            try: publish(ident,v,p,lambda s:self.q.put(s))
            except Exception as e: self.q.put(f'FEIL: {e}\n{getattr(e,"output","")}')
            finally: self.q.put(None)
        threading.Thread(target=work,daemon=True).start()
    def poll(self):
        while not self.q.empty():
            s=self.q.get()
            if s is None: self.go.configure(state='normal')
            else: self.output.insert('end',s+'\n'); self.output.see('end')
        self.after(100,self.poll)
if __name__=='__main__': App().mainloop()
