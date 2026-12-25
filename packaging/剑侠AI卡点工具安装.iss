#define AppName "剑侠AI卡点工具"
#define AppVersion "1.00"
#define AppExe "剑侠AI卡点工具.exe"
#define Stage "..\packaging\stage"

[Setup]
AppId={{9B4E2C71-6A18-4D5F-8C30-1F7A9E24B6D2}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=剑侠君
AppPublisherURL=https://jianxiaym.com
AppSupportURL=https://jianxiaym.com
DefaultDirName=D:\剑侠AI卡点工具
DefaultGroupName=剑侠AI卡点工具
DisableProgramGroupPage=yes
DisableDirPage=no
UsePreviousAppDir=yes
OutputDir=dist
OutputBaseFilename=剑侠AI卡点工具-v1.00-setup
Compression=lzma2/normal
SolidCompression=yes
DiskSpanning=no
WizardStyle=modern
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupLogging=yes
SetupIconFile=jianxia-mark.ico
UninstallDisplayIcon={app}\res\jianxia-mark.ico
VersionInfoVersion=1.0.0.0
VersionInfoCompany=剑侠君
VersionInfoDescription=剑侠AI卡点工具安装程序
VersionInfoProductName={#AppName}
CloseApplications=yes

[Languages]
Name: "chinesesimp"; MessagesFile: "C:\Program Files\Inno Setup 7\Languages\ChineseSimplified.isl"

[Files]
Source: "{#Stage}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "data\*;updates\*"
Source: "jianxia-mark.ico"; DestDir: "{app}\res"; Flags: ignoreversion

[Dirs]
Name: "{app}\data"; Flags: uninsneveruninstall
Name: "{app}\data\library"; Flags: uninsneveruninstall
Name: "{app}\data\outputs"; Flags: uninsneveruninstall
Name: "{app}\data\jobs"; Flags: uninsneveruninstall
Name: "{app}\data\templates"; Flags: uninsneveruninstall
Name: "{app}\data\logs"; Flags: uninsneveruninstall

[UninstallDelete]
Type: filesandordirs; Name: "{app}\updates"
Type: filesandordirs; Name: "{app}\resources"
Type: filesandordirs; Name: "{app}\res"
Type: filesandordirs; Name: "{app}\locales"

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueName: "JianxiaAIBeatSync"; Flags: uninsdeletevalue dontcreatekey

[Icons]
Name: "{autodesktop}\剑侠AI卡点工具"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; IconFilename: "{app}\res\jianxia-mark.ico"; Comment: "剑侠AI卡点工具"
Name: "{autoprograms}\剑侠AI卡点工具"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; IconFilename: "{app}\res\jianxia-mark.ico"
Name: "{autoprograms}\卸载剑侠AI卡点工具"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\{#AppExe}"; Description: "立即启动剑侠AI卡点工具"; Flags: nowait postinstall skipifsilent unchecked
