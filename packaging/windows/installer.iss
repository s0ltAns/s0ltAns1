; Inno Setup script for PDF Studio. Built by .github/workflows/windows.yml:
;   iscc /DAppVersion=1.0.0 packaging\windows\installer.iss
; Installs per user (no administrator rights needed), with Start menu and optional desktop shortcuts.

#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{6F1C3E52-8B7A-4C1D-9E2F-5A0B7D3C4E21}
AppName=PDF Studio
AppVersion={#AppVersion}
AppPublisher=PDF Studio
DefaultDirName={localappdata}\Programs\PDF Studio
DefaultGroupName=PDF Studio
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\..\dist
OutputBaseFilename=PDFStudio-Setup
SetupIconFile=pdfstudio.ico
UninstallDisplayIcon={app}\PDFStudio.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\..\dist\PDFStudio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\PDF Studio"; Filename: "{app}\PDFStudio.exe"
Name: "{group}\Uninstall PDF Studio"; Filename: "{uninstallexe}"
Name: "{autodesktop}\PDF Studio"; Filename: "{app}\PDFStudio.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\PDFStudio.exe"; Description: "Open PDF Studio now"; Flags: nowait postinstall skipifsilent
