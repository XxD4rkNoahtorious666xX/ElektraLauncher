# Elektra Download

Distribusjonsrepository for Elektra Launcher. Her ligger programkatalogen (`programs.json`) og installasjonsfiler under GitHub Releases.

## Mappestruktur

```text
Elektra Download/
├── .git/
├── README.md
└── programs.json
```

EXE-filer skal lastes opp som **release assets**, ikke committes til `main`. De kan ligge i hvert programprosjekts egen `output`-mappe lokalt.

## Publisere en ny versjon

### 1. Klargjør programmet

- Oppdater versjonsnummeret i `installer.iss`, `version.txt` og eventuell `config.py`.
- Behold samme `AppId` i Inno Setup.
- Kjør programmets `build.bat` og test den ferdige installasjonsfilen.
- Kontroller at installasjonen bevarer eksisterende brukerdata.

### 2. Opprett en GitHub Release

1. Åpne [Releases](https://github.com/XxD4rkNoahtorious666xX/Elektra-Download/releases).
2. Velg **Draft a new release**.
3. Opprett en ny tag, for eksempel `elc-v1.3.0`.
4. Velg `main` som target og skriv tittel og endringslogg.
5. Last opp den ferdige Inno Setup-installasjonsfilen som vedlegg.
6. Trykk **Publish release**.

Bruk en ny tag for hver versjon. Ikke erstatt en tidligere publisert EXE med en annen fil under samme versjon.

### 3. Oppdater programs.json

Åpne PowerShell. Kommandoene nedenfor bruker de tidligere oppgitte lokale mappene. Endre dem dersom prosjektene er flyttet.

```powershell
$launcher = "$env:USERPROFILE\OneDrive\Skrivebord\ElektraLauncher"
$repo = "$env:USERPROFILE\OneDrive\Skrivebord\Elektra Download"
Set-Location $launcher

# Velg nøyaktig samme EXE som ble lastet opp til GitHub.
$installer = (Read-Host "Full filbane til installasjonsfilen").Trim('"')
$id = Read-Host "Program-ID"
$version = Read-Host "Versjonsnummer"
$tag = "$id-v$version"

.\.venv\Scripts\python.exe publish.py $id $version $tag $installer --manifest "$repo\programs.json"
```

Hvis release-taggen avviker fra standarden, sett `$tag` til den faktiske taggen før du kjører scriptet. Hvis `.venv` mangler, opprett den fra launcher-mappen med `python -m venv .venv` og installer avhengigheter med `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.

`publish.py` oppdaterer versjon, tag, filnavn, SHA-256, filstørrelse og `enabled`. Scriptet validerer hele katalogen, men laster ikke opp filer eller kjører Git-kommandoer.

### 4. Push katalogen

Fortsett bare dersom `publish.py` fullførte uten feil.

```powershell
Set-Location $repo
git diff -- programs.json
git add programs.json
git commit -m "Publish $id $version"
git push
```

### 5. Test i Elektra Launcher

Åpne launcheren og trykk **Sjekk katalog**. Kontroller at riktig versjon vises, og test installasjon, oppdatering og oppstart. Lukk målprogrammet før oppdatering.

Launcheren trenger ikke bygges på nytt ved ordinær publisering.

## Legge til et helt nytt program

Før du kjører oppskriften ovenfor, legg til en ny oppføring i `programs`-listen i `programs.json`. Dette er et fiktivt eksempel; erstatt verdiene med de faktiske verdiene fra programmet ditt.

```json
{
  "id": "audio-analyzer",
  "name": "Elektra Audio Analyzer",
  "short": "EAA",
  "description": "Analyse av lyd.",
  "version": "1.0.0",
  "app_id": "Elektra.AudioAnalyzer",
  "executable": "Elektra Audio Analyzer.exe",
  "tag": "audio-analyzer-v1.0.0",
  "asset": "Elektra_Audio_Analyzer_Setup.exe",
  "sha256": "",
  "size": 0,
  "enabled": false,
  "data_dirs": ["Elektra/Audio Analyzer"],
  "legacy_paths": []
}
```

Husk komma mellom oppføringene. Behold `schema: 1` i den ytre JSON-strukturen. Kjør deretter den vanlige publiseringsoppskriften med ID-en til det nye programmet. `publish.py` fyller inn kontrollsum og størrelse og aktiverer oppføringen.

### Katalogfelter

| Felt | Betydning |
| --- | --- |
| `id` | Unik, permanent program-ID. Små bokstaver, tall, bindestrek og understrek. |
| `name`, `short`, `description` | Tekst som vises i launcheren. |
| `version` | Må samsvare med installert DisplayVersion fra Inno Setup. |
| `app_id` | Eksakt AppId fra Inno Setup, uten registerets `_is1`-suffiks. |
| `executable` | Relativ bane til EXE-filen fra installasjonsmappen. |
| `tag` | Eksakt GitHub Release-tag. |
| `asset` | Eksakt navn på installasjonsfilen. Bruk bokstaver, tall, punktum, bindestrek og understrek, uten mellomrom. |
| `sha256`, `size` | Beregnes av publish.py. |
| `enabled` | Aktiverer nedlasting. Ikke sett true manuelt før hash og størrelse er gyldige. |
| `data_dirs` | Relative datamapper under Elektra i LOCALAPPDATA eller APPDATA. |
| `legacy_paths` | Eldre datafiler og mapper relativt til installasjonsmappen. |
| `extra_launchers` | Valgfrie ekstra EXE-filer i samme installasjon. |

For eksempel kan et program med server og klient ha `"extra_launchers": {"client": "Client/Kontoret Client.exe"}` dersom dette er den faktiske relative banen.

## Navnestandard

| Program | ID | Eksempel på release-tag |
| --- | --- | --- |
| Elektra Light Controller | `elc` | `elc-v1.3.0` |
| Elektra Kontoret System | `eks` | `eks-v2.2.0` |
| Elektra Movinghead Simulator | `simulator` | `simulator-v1.1.0` |

Versjonene i tabellen er eksempler, ikke bekreftede publiserte versjoner.

## Feilsøking

| Problem | Løsning |
| --- | --- |
| HTTP 404 ved katalogsjekk | Kontroller at repoet er offentlig og at programs.json ligger på main. |
| HTTP 404 ved nedlasting | Kontroller release-tag og asset-navn. |
| Ugyldig katalogverdi: '' | Kontroller om en aktivert oppføring mangler SHA-256. |
| Ugyldig størrelse | Kjør publish.py med korrekt installer. |
| Ukjent program-ID | Opprett katalogoppføringen først. |
| FileNotFoundError | Kontroller lokal filbane. |
| SHA-256 eller størrelse stemmer ikke | Bruk nøyaktig samme EXE lokalt og på GitHub. |
| Start-knappen er deaktivert | Kontroller relativ executable-bane. |
| Programmet gjenkjennes ikke | Kontroller AppId og installasjonsregistrering. |
| Installasjon kunne ikke bekreftes | Kontroller AppId, EXE-bane og DisplayVersion. |
| test_manifest feiler | Kontroller launcherens programs.example.json; ikke aktiver eksempeloppføringer uten gyldig hash og størrelse. |

## Viktig

- `programs.example.json` i launcher-prosjektet er en separat eksempelkatalog. Den skal ikke erstattes med distribusjonskatalogen.
- Brukerdata bør ligge utenfor installasjonsmappen. Launcheren sikkerhetskopierer kun deklarerte data; gjenoppretting er manuell.
- Installasjonsfiler må støtte Inno Setup-argumentene som launcheren bruker, inkludert `/SILENT` og `/NORESTART`.
- Automatisk selvoppdatering av launcheren er ikke implementert i versjon 1.0.0.
- Beskytt GitHub-kontoen med tofaktorautentisering. SHA-256 sikrer filintegritet mot katalogen, men er ikke en uavhengig digital signatur.

## Sjekkliste

- [ ] Versjon og AppId kontrollert
- [ ] Installer bygget og testet
- [ ] Ny release opprettet og EXE lastet opp
- [ ] Katalogoppføring opprettet dersom programmet er nytt
- [ ] publish.py fullført uten feil
- [ ] programs.json committet og pushet
- [ ] Katalog oppdatert og installasjon testet i launcheren
