; Inno Setup script for the Markwise installer. tools\build_installer.py compiles it after PyInstaller has built
; dist\Markwise, and passes the version: iscc /DAppVersion=0.1.0 packaging\markwise.iss
;
; The installer needs no administrator rights: it installs for the current user into
; %LOCALAPPDATA%\Programs\Markwise and adds a Start menu entry. Settings and the API key stay where Markwise keeps
; them (%APPDATA%\Markwise and the Windows credential store); uninstalling leaves them, and never touches pools,
; modules or exams.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6C1E6B9E-4F43-4B8E-9D0B-6A8F3B2E5D71}
AppName=Markwise
AppVersion={#AppVersion}
AppVerName=Markwise {#AppVersion}
AppPublisher=Hochschule Osnabrück
AppPublisherURL=https://github.com/winf-hsos/markwise
DefaultDirName={localappdata}\Programs\Markwise
DefaultGroupName=Markwise
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=Markwise-Setup-{#AppVersion}
SetupIconFile=..\src\markwise\app\markwise.ico
UninstallDisplayIcon={app}\Markwise.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763

[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\Markwise\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\Markwise"; Filename: "{app}\Markwise.exe"; Comment: "Markwise: Papierklausuren"
Name: "{userdesktop}\Markwise"; Filename: "{app}\Markwise.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Markwise.exe"; Description: "{cm:LaunchProgram,Markwise}"; Flags: nowait postinstall skipifsilent

[InstallDelete]
; the libraries of an earlier version, so that an update leaves no stale files behind
Type: filesandordirs; Name: "{app}\_internal"
