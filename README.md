# Elektra Launcher 1.0.0

Et Windows-program for å administrere Elektra-programmer. Norsk CustomTkinter-grensesnitt med bibliotek, startside, nedlastingsaktivitet og redigerbare oppstartsprofiler. All nettverks- og installasjonsjobb går i bakgrunnstråd.

## 1. Prøv demoen

Pakk ut ZIP-filen. På Windows, dobbeltklikk `run_demo.bat`. Den oppretter et Python-miljø og installerer bibliotekene. Krever Python 3.10 eller nyere (3.12 anbefalt).

Alternativt i PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py --demo
```

Demoen simulerer nedlasting, installasjon, oppdatering, avinstallasjon og start/stopp. Den bruker fiktive versjonsnumre og endrer ikke registeret eller installerer programmer. Profilene kan redigeres i demoøkten, men lagres ikke til disk.

## 2. Kjør den faktiske launcheren

```powershell
.\.venv\Scripts\python.exe main.py
```

Programmet henter `programs.json` fra:

    https://raw.githubusercontent.com/XxD4rkNoahtorious666xX/Elektra-Download/main/programs.json

Katalogen må være offentlig tilgjengelig. Hvis den ikke finnes ennå vises eksempelprogrammene eller sist gyldige katalog. Ved frakobling kan installerte programmer startes, men nye installasjoner og oppdateringer er deaktivert. Oppdateringskontroll foregår ved oppstart, ved manuell sjekk og hvert femte minutt hvis aktivert.

## 3. Gjør GitHub-repositoriet klart

1. Kopier `programs.example.json` til `programs.json` i Elektra-Download-repositoriet.
2. Kontroller **AppId**, EXE-filnavn og datamapper for hvert program mot de faktiske Inno Setup-filene og programmene dine. De fleste verdiene i malen er forslag, ikke verifisert.
3. Bruk samme AppId permanent for hver installasjon. Inno Setup registrerer programmet med AppId + `_is1`. Launcheren leser 32- og 64-bits registervisninger for både aktuell bruker og maskin.
4. Bygg hvert program som tidligere. Lag en GitHub Release i Elektra-Download og bruk et fast tag-navn per versjon, f.eks. `elc-v1.2.0`. Last opp den ferdige EXE-installasjonsfilen som release asset.
5. Bruk publiseringsverktøyet (se neste punkt) for å legge inn SHA-256, størrelse og releaseinformasjon. Commit og push katalogen til main.

Eksempelstruktur:

```
Elektra-Download/
    programs.json
    README.md
    GitHub Releases (via GitHub-grensesnittet)
        elc-v1.2.0 / ELC_Setup.exe
        eks-v2.1.0 / EKS_Setup.exe
        simulator-v1.0.0 / Simulator_Setup.exe
```

Release-filer legges under Releases, ikke som vanlige kildefiler i Git.

## 4. Publisering av en ny versjon

Fra launcher-prosjektmappen:

```powershell
.\.venv\Scripts\python.exe publish.py elc 1.2.0 elc-v1.2.0 "C:\sti\ELC_Setup.exe" --manifest "C:\Users\noah\OneDrive\Skrivebord\Elektra Download\programs.json"
```

Scriptet oppdaterer katalogen lokalt og setter enabled=true for det aktuelle programmet.
Det laster ikke opp filer. Last opp den **samme** EXE-filen til releasen og push deretter programs.json.
Endrer du EXE-filen etterpå må SHA-256 og størrelse beregnes på nytt. Ikke erstatt en publisert release med annet innhold under samme versjon.

Katalogfelter:

| Felt | Betydning |
|---|---|
| id | Stabil ID brukt i profiler og sikkerhetskopier |
| name, short, description | Tekst i grensesnittet |
| version | Versjonsnummer som matcher DisplayVersion |
| app_id | Inno Setup AppId (uten _is1) |
| executable | EXE relativt til installasjonsmappen |
| extra_launchers | Valgfrie ekstra EXE-er i samme installasjon |
| tag, asset | GitHub release-tag og eksakt filnavn |
| sha256, size | SHA-256-heksadesimal og filstørrelse i byte |
| enabled | true når programmet er publisert |
| data_dirs | Relative mapper under Elektra i LOCALAPPDATA eller APPDATA |
| legacy_paths | Mapper/filer relativt til eksisterende installasjonsmappe som skal sikkerhetskopieres |

EKS er lagt inn som én installasjon fordi Server og Client tidligere har brukt felles AppId. Server startes fra hovedknappen, klienten fra egen knapp hvis EXE-en er installert. Profiler kan også velge klienten separat. Dersom du skiller dem i to ulike installasjonsprogrammer, opprett to katalogoppføringer med ulike AppId-er.

## 5. Sikkerhet, brukerdata og oppdateringskontrakt

- HTTPS med vanlig sertifikatvalidering. Nedlastingsadresser bygges fra den faste GitHub-repoen i config.py. Videresendinger tillates kun til eksplisitt godkjente GitHub-verter.
- SHA-256 og eksakt filstørrelse må stemme. Filer med feil verifisering kjøres aldri, og midlertidige filer slettes når jobben er over.
- Ingen kommandoer eller installasjonsargumenter kan leveres fra katalogen. Installeren og avinstallereren kjøres uten shell, med faste Inno Setup-argumenter. Installeringen starter etter brukerbekreftelse, og Windows kan vise UAC dersom installasjonsprogrammet krever det.
- Register og EXE sjekkes etter normal installasjon. Ukjente versjoner og nedgraderinger blokkeres. Det er ingen automatisk restart.
- SHA-256 bekrefter integritet mot katalogen, men er ikke en uavhengig signatur fra Elektra. En kompromittert GitHub-konto kan endre både fil og hash. Beskytt kontoen med 2FA og begrens hvem som kan publisere. Bruk Authenticode-signering ved produksjonsdistribusjon.
- Før installer eller avinstaller kjøres, kopierer launcheren alle eksisterende, deklarerte datamapper og eldre datafiler til en unik backup-mappe. Feil i backup blokkerer operasjonen. Launcher sletter aldri de opprinnelige dataene selv.
- Lukk målprogrammene før oppdatering, spesielt ved databasefiler. Launcheren registrerer prosesser den selv starter, men kan ikke garantere at programmer startet utenfor launcheren er lukket.
- Launcheren kan ikke kontrollere hva et eksternt installasjonsprogram gjør. De faktiske Elektra-installerne må bevare brukerdata. Backup gjenopprettes manuelt ved behov, og omfatter kun deklarerte mapper/filer. Ikke oppgi hele Elektra-mappen eller Launcher-mappen som brukerdata.
- Programdata bør ligge separat fra installasjonen, for eksempel:

```
%LOCALAPPDATA%\Programs\Elektra\Light Controller   (programfiler)
%LOCALAPPDATA%\Elektra\Light Controller             (innstillinger og prosjekter)
%LOCALAPPDATA%\Elektra\Launcher\backups             (backup)
%LOCALAPPDATA%\Elektra\Launcher\logs                (installasjonslogger)
```

For Inno Setup: behold samme AppId, unngå [InstallDelete] og [UninstallDelete] på datamapper, og sørg for at distribuerte standardkonfigurasjoner ikke overskriver eksisterende brukerinnstillinger. Eksempel ved første installasjon:

```ini
[Files]
Source: "config.default.json"; DestDir: "{localappdata}\Elektra\Light Controller"; DestName: "config.json"; Flags: onlyifdoesntexist uninsneveruninstall
```

Sjekk faktiske paths for ELC, simulator og EKS, inkludert lydfiler og SQLite. Det er ikke nok at malens filnavn ligner. Gamle data i installasjonsmappen bør migreres til separat datamappe i programmets egen kode.

### Gjenoppretting

I Innstillinger velg Åpne datamappe. Finn backups/<program-id>/backup-… og riktig tidspunkt. Lukk programmet, behold en kopi av nåværende data, deretter kopier relevante filer tilbake til opprinnelig mappe. Ikke overskriv nyere data uten å kontrollere dem først.

## 6. Bygg Windows EXE og installasjonsprogram

Installer Python og Inno Setup 6 eller 7, og kjør `build.bat`. Scriptet oppretter venv, installerer avhengigheter, kjører tester, bygger med PyInstaller og kompilerer installer.iss.

- `dist/Elektra Launcher/Elektra Launcher.exe` – kjørbar versjon (behold hele dist-mappen).
- `output/Elektra_Launcher_Setup.exe` – ferdig installer.
- AppId for launcheren: Elektra.Launcher.
- Data i LOCALAPPDATA/Elektra/Launcher beholdes ved reinstallasjon og avinstallasjon.

Versjonsnummeret endres i config.py, installer.iss og version.txt. Launcheren oppdateres foreløpig ved å kjøre sin egen nye installer manuelt. Automatisk selvoppdatering er ikke implementert. Ikke legg launcheren selv inn i programs.json før en separat selvoppdaterer er laget.

## 7. Kodeoversikt

- main.py – GUI, navigasjon, demo, kø, profiler, aktivitet
- theme.py – fargepalett
- config.py – versjon, GitHub-repo og mapper
- catalog.py – validering, kataloghenting og cache
- windows.py – deteksjon, register og prosessoppstart
- manager.py – verifisert nedlasting, backup, installasjon og avinstallasjon
- publish.py – publiseringshjelper
- tests – enhetstester

Kjør testene med `python -m unittest discover -s tests -v`.

Referanser: https://jrsoftware.org/inno-setup/documentation/topic_setupcmdline.htm , https://jrsoftware.org/inno-setup/documentation/topic_uninstcmdline.htm , https://jrsoftware.org/inno-setup/documentation/topic_setup_appid.htm og https://docs.github.com/en/repositories/releasing-projects-on-github/linking-to-releases .
