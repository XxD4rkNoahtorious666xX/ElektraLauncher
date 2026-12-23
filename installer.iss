#define MyAppName "Elektra Launcher"
#define MyAppVersion "1.0.0"
#define MyAppExe "Elektra Launcher.exe"

[Setup]
AppId=Elektra.Launcher
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=Elektra
DefaultDirName={localappdata}\Programs\Elektra\Launcher
DefaultGroupName=Elektra
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
OutputDir=output
OutputBaseFilename=Elektra_Launcher_Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
SetupIconFile=Launcher.ico
UninstallDisplayIcon={app}\Launcher.ico

[Languages]
Name: "norwegian"; MessagesFile: "compiler:Languages\Norwegian.isl"

[Tasks]
Name: "desktopicon"; Description: "Opprett skrivebordssnarvei"

[Files]
Source: "dist\Elektra Launcher\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "Launcher.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Elektra Launcher"; Filename: "{app}\Elektra Launcher.exe"; WorkingDir: "{app}"; IconFilename: "{app}\Launcher.ico"; AppUserModelID: "Elektra.Launcher"
Name: "{autodesktop}\Elektra Launcher"; Filename: "{app}\Elektra Launcher.exe"; WorkingDir: "{app}"; IconFilename: "{app}\Launcher.ico"; AppUserModelID: "Elektra.Launcher"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "Start Elektra Launcher"; Flags: nowait postinstall skipifsilent

; Brukerdata i %LOCALAPPDATA%\Elektra\Launcher slettes ikke.
