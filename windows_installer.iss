; SparkyLauncher Windows installer (Inno Setup 6)
#ifndef MyAppVersion
  #define MyAppVersion "1.0.0-rc14"
#endif
#define MyAppName "Sparky Launcher"
#define MyAppExeName "SparkyLauncher.exe"
[Setup]
AppId={{E7D2BA12-90F3-4E2A-AB52-2D30D5E2D8D6}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=Sparky
DefaultDirName={localappdata}\Programs\SparkyLauncher
DefaultGroupName={#MyAppName}
PrivilegesRequired=lowest
OutputDir=installer
OutputBaseFilename=SparkyLauncher-Setup-{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#MyAppExeName}
SetupIconFile=icon.ico
[Files]
Source: "dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; GroupDescription: "Дополнительные задачи:"
[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Запустить Sparky Launcher"; Flags: nowait postinstall skipifsilent
