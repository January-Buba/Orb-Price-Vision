[Setup]
AppId=OrbPriceVision
AppName=Orb Price Vision
AppVersion=2.14.0
DefaultDirName={localappdata}\Programs\OrbPriceVision
PrivilegesRequired=lowest
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
OutputDir=..\dist\Installer
OutputBaseFilename=OrbPriceVision-Setup-win-x64
SetupIconFile=..\assets\vision.ico
UninstallDisplayIcon={app}\OrbPriceVision.exe
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
DisableProgramGroupPage=yes
CloseApplications=no
[Languages]
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"
[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked
[Files]
Source: "..\dist\Portable\*"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{autoprograms}\Orb Price Vision"; Filename: "{app}\OrbPriceVision.exe"
Name: "{autodesktop}\Orb Price Vision"; Filename: "{app}\OrbPriceVision.exe"; Tasks: desktopicon
[Run]
Filename: "{app}\OrbPriceVision.exe"; Description: "{cm:LaunchProgram,Orb Price Vision}"; Flags: nowait postinstall skipifsilent
[Code]
procedure CurUninstallStepChanged(Step: TUninstallStep);
var Cmd: String;
begin
  if (Step = usUninstall) and RegQueryStringValue(HKCU,'Software\Microsoft\Windows\CurrentVersion\Run','OrbPriceVision',Cmd) then
    if Cmd = ExpandConstant('"{app}\OrbPriceVision.exe"') then
      RegDeleteValue(HKCU,'Software\Microsoft\Windows\CurrentVersion\Run','OrbPriceVision');
end;
