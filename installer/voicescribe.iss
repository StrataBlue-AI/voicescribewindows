; Inno Setup script for VoiceScribe. Built by build.ps1:
;   ISCC.exe /DAppVersion=1.1.0 "/DAppTitle=VoiceScribe" "/DAppPublisherName=Sam VanMeter" installer\voicescribe.iss
;
; Per-user install: no admin prompt, installs to %LOCALAPPDATA%\Programs.
;
; AppTitle and AppPublisherName come from editions\<id>.json. Every edition
; shares the AppId, install folder, exe name and data folder, so installing
; one edition replaces the other and keeps its settings and models.

#ifndef AppVersion
  #define AppVersion "1.1.0"
#endif
#ifndef AppTitle
  #define AppTitle "VoiceScribe"
#endif
#ifndef AppPublisherName
  #define AppPublisherName "Sam VanMeter"
#endif

[Setup]
AppId={{8C1B7E2A-4B5D-4F7A-9E3C-6A1D2F0B9C11}
AppName={#AppTitle}
AppVersion={#AppVersion}
AppVerName={#AppTitle} {#AppVersion}
AppPublisher={#AppPublisherName}
DefaultDirName={localappdata}\Programs\VoiceScribe
DefaultGroupName={#AppTitle}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist
OutputBaseFilename=VoiceScribe-Setup-{#AppVersion}
SetupIconFile=..\build\voicescribe.ico
UninstallDisplayIcon={app}\VoiceScribe.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Same name as winsys.MUTEX_NAME: setup asks the user to close a running copy.
AppMutex=VoiceScribe.SingleInstance
CloseApplications=yes

[Tasks]
Name: "startup"; Description: "Start {#AppTitle} when I sign in to Windows"; GroupDescription: "Options:"
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Options:"; Flags: unchecked

[Files]
Source: "..\dist\VoiceScribe\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; Shortcuts are named after the edition; remove ones another edition left.
Type: files; Name: "{autoprograms}\VoiceScribe*.lnk"
Type: files; Name: "{autodesktop}\VoiceScribe*.lnk"

[Icons]
Name: "{autoprograms}\{#AppTitle}"; Filename: "{app}\VoiceScribe.exe"
Name: "{autodesktop}\{#AppTitle}"; Filename: "{app}\VoiceScribe.exe"; Tasks: desktopicon

[Registry]
; Same value the in-app "Start with Windows" setting reads and writes.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; \
  ValueName: "VoiceScribe"; ValueData: """{app}\VoiceScribe.exe"""; Tasks: startup; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueName: "VoiceScribe"; \
  Flags: dontcreatekey uninsdeletevalue

[Run]
Filename: "{app}\VoiceScribe.exe"; Description: "Start {#AppTitle} now"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    DataDir := ExpandConstant('{userappdata}\VoiceScribe');
    if DirExists(DataDir) then
      if MsgBox('Also delete downloaded speech models and settings?' #13#10 + DataDir,
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(DataDir, True, True, True);
  end;
end;
