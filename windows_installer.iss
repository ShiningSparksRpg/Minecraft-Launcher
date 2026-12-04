; SparkyLauncher Windows installer (Inno Setup 6)
#ifndef MyAppVersion
  #define MyAppVersion "1.0.23"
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

[Code]
var
  RollbackPath: string;
  RollbackCreated: Boolean;
  InstallCompleted: Boolean;

procedure CurStepChanged(CurStep: TSetupStep);
var
  ExistingExe: string;
begin
  ExistingExe := ExpandConstant('{app}\SparkyLauncher.exe');
  RollbackPath := ExpandConstant('{app}\SparkyLauncher.exe.rollback');

  if CurStep = ssInstall then
  begin
    if FileExists(ExistingExe) then
    begin
      if FileExists(RollbackPath) then
        RaiseException('Обнаружена резервная копия предыдущего обновления. Сначала восстановите лаунчер.');
      if not FileCopy(ExistingExe, RollbackPath, False) then
        RaiseException('Не удалось создать резервную копию текущего лаунчера. Установка отменена.');
      RollbackCreated := True;
#ifdef SparkyQAFailInstall
      Log('QA: backup created; simulating interrupted replacement');
      if not SaveStringToFile(ExistingExe, 'SPARKY QA damaged executable', False) then
        RaiseException('QA: unable to simulate replacement');
      Abort;
#endif
    end;
  end;

  if CurStep = ssPostInstall then
  begin
    if FileExists(ExistingExe) then
    begin
      InstallCompleted := True;
      if RollbackCreated then
        DeleteFile(RollbackPath);
    end;
  end;
end;

procedure DeinitializeSetup();
var
  ExistingExe: string;
begin
  if RollbackCreated and not InstallCompleted then
  begin
    ExistingExe := ExpandConstant('{app}\SparkyLauncher.exe');
    if FileExists(RollbackPath) then
    begin
      if FileCopy(RollbackPath, ExistingExe, False) then
        DeleteFile(RollbackPath)
      else
        Log('Sparky rollback failed; backup retained: ' + RollbackPath);
    end;
  end;
end;
