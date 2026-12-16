; OWO DROP for PC: Windows installer (Inno Setup 6). Built by .github/workflows/windows.yml from the PyInstaller folder.
; The updater runs this with /SILENT: it closes the running copy, installs, then opens OWO DROP again.
#ifndef AppVersion
  #define AppVersion "0.0"
#endif

[Setup]
AppId={{6F0D0E4B-7C1A-4C55-9E3B-0D20C0A0D7A1}
AppName=OWO DROP
AppVersion={#AppVersion}
AppVerName=OWO DROP {#AppVersion}
AppPublisher=StarScientist
AppPublisherURL=https://starscientist7.github.io/owo/drop-pc/
AppSupportURL=https://starscientist7.github.io/owo/contact/
DefaultDirName={autopf}\OWO DROP
DefaultGroupName=OWO DROP
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=owo-drop-pc-setup
SetupIconFile=owo-drop-pc.ico
UninstallDisplayIcon={app}\OWO DROP.exe
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
CloseApplications=force
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "Put OWO DROP on the desktop"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\dist\OWO DROP\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\OWO DROP"; Filename: "{app}\OWO DROP.exe"
Name: "{autodesktop}\OWO DROP"; Filename: "{app}\OWO DROP.exe"; Tasks: desktopicon

[Run]
; let phones on this Wi-Fi or hotspot reach OWO DROP (hotspots usually count as Public networks), local network only
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""OWO DROP"""; Flags: runhidden; StatusMsg: "Letting phones on your Wi-Fi reach OWO DROP..."
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""OWO DROP"" dir=in action=allow program=""{app}\OWO DROP.exe"" enable=yes profile=any remoteip=localsubnet"; Flags: runhidden
Filename: "{app}\OWO DROP.exe"; Description: "Open OWO DROP"; Flags: nowait postinstall

[UninstallRun]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""OWO DROP"""; Flags: runhidden; RunOnceId: "fw"
