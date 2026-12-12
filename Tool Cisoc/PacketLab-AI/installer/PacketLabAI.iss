; Inno Setup Script for PacketLab AI (used automatically by build.bat if ISCC is installed)
[Setup]
AppName=PacketLab AI
AppVersion=1.0.0
AppPublisher=PacketLab AI
DefaultDirName={autopf}\PacketLab AI
DefaultGroupName=PacketLab AI
OutputDir=..\dist
OutputBaseFilename=PacketLab-AI-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest

[Files]
Source: "..\dist\PacketLab-AI-Portable\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\PacketLab AI"; Filename: "{app}\PacketLab-AI.exe"
Name: "{autodesktop}\PacketLab AI"; Filename: "{app}\PacketLab-AI.exe"

[Run]
Filename: "{app}\PacketLab-AI.exe"; Description: "Launch PacketLab AI"; Flags: nowait postinstall skipifsilent
