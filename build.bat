@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
    if errorlevel 1 goto fail
)
set "PY=.venv\Scripts\python.exe"
"%PY%" -m pip install -r requirements-build.txt
if errorlevel 1 goto fail
"%PY%" -m unittest discover -s tests -v
if errorlevel 1 goto fail
"%PY%" -m PyInstaller ^
    --clean ^
    --noconfirm ^
    --onedir ^
    --windowed ^
    --name "Elektra Launcher" ^
    --collect-all customtkinter ^
    --add-data "programs.example.json:." ^
    --version-file version.txt ^
    main.py

if errorlevel 1 goto fail
set "ISCC="
for %%D in ("%ProgramFiles(x86)%" "%ProgramFiles%" "%LOCALAPPDATA%\Programs") do for %%V in (7 6) do if exist "%%~D\Inno Setup %%V\ISCC.exe" set "ISCC=%%~D\Inno Setup %%V\ISCC.exe"
if not defined ISCC for /f "delims=" %%I in ('where ISCC.exe 2^>nul') do set "ISCC=%%I"
if not defined ISCC (
    echo Inno Setup ikke funnet. Programmet er bygget i dist.
    goto fail
)
"%ISCC%" installer.iss
if errorlevel 1 goto fail
echo Ferdig. Se output\Elektra_Launcher_Setup.exe
pause
exit /b 0
:fail
echo Bygging mislyktes. Se feilmeldingen ovenfor.
pause
exit /b 1
