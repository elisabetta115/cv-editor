; The Windows installer (Inno Setup): packaging/build.py fills in Version, AppDir, Icon and OutDir.
; It installs for the person only (no administrator needed), in the Start menu and, if they like, on the desktop.
; The CVs are in Documents\CV Editor: uninstalling the app does not touch them.

[Setup]
AppId={{7D3B8E4A-2C61-4F0B-9A55-3E8C1D6F4B20}
AppName=CV Editor
AppVersion={#Version}
AppVerName=CV Editor {#Version}
AppPublisher=Elisabetta Russo
AppPublisherURL=https://github.com/elisabetta115/cv-editor
AppSupportURL=https://github.com/elisabetta115/cv-editor/issues
DefaultDirName={autopf}\CV Editor
DefaultGroupName=CV Editor
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutDir}
OutputBaseFilename=CV-Editor-Windows-Setup
SetupIconFile={#Icon}
UninstallDisplayIcon={app}\CV Editor.exe
UninstallDisplayName=CV Editor
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=force

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "it"; MessagesFile: "compiler:Languages\Italian.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "pt"; MessagesFile: "compiler:Languages\Portuguese.isl"
Name: "nl"; MessagesFile: "compiler:Languages\Dutch.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#AppDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\CV Editor"; Filename: "{app}\CV Editor.exe"
Name: "{autodesktop}\CV Editor"; Filename: "{app}\CV Editor.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\CV Editor.exe"; Description: "{cm:LaunchProgram,CV Editor}"; Flags: nowait postinstall skipifsilent
