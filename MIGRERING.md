# Elektra Launcher – migrering

Dette er en første migreringspakke basert på opplastet Launcher-kode. Ta sikkerhetskopi og kopier filene inn i eksisterende Launcher-repo (ikke erstatt .git). Behold eventuelle tests og ikoner som allerede finnes.

1. Kontroller at GitHub-repoet heter `XxD4rkNoahtorious666xX/Elektra-Launcher`. Hvis ikke, endre REPO i config.py. Repoet må være offentlig for eksisterende nedlastingsmekanisme.
2. Kontroller AppId og relative EXE-baner i programs.json mot de faktiske installer.iss-filene. De opplastede katalogverdiene er ikke bekreftet. Alle oppføringer er deaktivert fordi kildekatalogen manglet hash/størrelse.
3. Installer GitHub CLI (`winget install --id GitHub.cli`) og kjør `gh auth login`. Kontroller `git remote -v`.
4. Commit og push filene til main. Publisher krever ren arbeidsmappe og korrekt origin.
5. Kjør publisher.bat. Velg program, versjon og ferdig bygget EXE. Bekreft AppVersion. Publisher oppretter release, beregner hash, oppdaterer katalog og pusher. Den nekter å overskrive eksisterende release. Ved feil etter release-opprettelse: kontroller GitHub og lokal git-status; ikke slett release blindt. Bruk eksisterende publish.py for å reparere katalogen fra nøyaktig samme EXE og tag, og commit/push manuelt.
6. Bygg Launcher med build.bat (behold eksisterende tests). Installer og test. Ikke arkiver gammelt Download-repo før eldre klienter er migrert. Gammel cache kan peke til feil release etter overgang; oppdater katalogen på nett før installasjon.

## Avgrensning
Publisher bygger ikke kildeprosjektene og endrer ikke deres versjonsfiler ennå. Disse filene må undersøkes separat for trygg integrasjon. Selvoppdatering av Launcher er heller ikke implementert. Ingen GitHub-endringer er utført fra denne pakken. Python-syntaks og katalogvalidering er testet, ikke Windows-GUI, Inno Setup eller ekte publisering.
