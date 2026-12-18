; Inno Setup — trình cài đặt Xiaozhi cho Windows
; Biên dịch (cần Inno Setup 6):  ISCC.exe packaging\windows\installer.iss
; Kết quả: dist/XiaozhiSetup.exe

#define MyAppName "Xiaozhi"
#define MyAppVersion "0.1.0"
#define MyAppPublisher "Xiaozhi Assistant"
#define MyAppExeName "Xiaozhi.exe"

[Setup]
AppId={{8F3C2A19-5B7E-4D2C-9A61-XIAOZHI000001}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
UninstallDisplayIcon={app}\{#MyAppExeName}
OutputBaseFilename=XiaozhiSetup
OutputDir=..\..\dist
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; \
    GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\..\dist\Xiaozhi\*"; DestDir: "{app}"; \
    Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; \
    Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{#MyAppName}"; \
    Flags: nowait postinstall skipifsilent
