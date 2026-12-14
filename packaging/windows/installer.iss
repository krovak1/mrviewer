; Inno Setup skript (https://jrsoftware.org/isinfo.php) - spustit po build_windows.bat
[Setup]
AppName=MR Viewer
AppVersion=1.2.0
DefaultDirName={autopf}\MR Viewer
DefaultGroupName=MR Viewer
OutputDir=..\..\dist
OutputBaseFilename=MRViewer-1.2.0-setup
SetupIconFile=icon.ico
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible

[Files]
Source: "..\..\dist\MRViewer\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\MR Viewer"; Filename: "{app}\MRViewer.exe"
Name: "{autodesktop}\MR Viewer"; Filename: "{app}\MRViewer.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Ikona na plose"
