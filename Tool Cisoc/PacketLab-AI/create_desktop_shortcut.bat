@echo off
setlocal
cd /d "%~dp0"

set "APP_DIR=%CD%"

if not exist ".venv\Scripts\pythonw.exe" (
    echo Virtual environment not found. Running setup.bat first...
    call setup.bat
    if errorlevel 1 exit /b 1
) else (
    ".venv\Scripts\python.exe" -V >nul 2>nul
    if errorlevel 1 (
        echo Virtual environment invalid for this PC. Running setup.bat first...
        call setup.bat
        if errorlevel 1 exit /b 1
    )
)

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$appDir = $env:APP_DIR;" ^
  "$target = Join-Path $appDir '.venv\Scripts\pythonw.exe';" ^
  "$script = Join-Path $appDir 'app\main.py';" ^
  "$icon = Join-Path $appDir 'app\assets\packetlab.ico';" ^
  "$ws = New-Object -ComObject WScript.Shell;" ^
  "$q = [char]34;" ^
  "$locations = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'));" ^
  "foreach ($dir in $locations) {" ^
  "  if ([string]::IsNullOrWhiteSpace($dir)) { continue };" ^
  "  $lnk = Join-Path $dir 'PacketLab AI.lnk';" ^
  "  $sc = $ws.CreateShortcut($lnk);" ^
  "  $sc.TargetPath = $target;" ^
  "  $sc.Arguments = $q + $script + $q;" ^
  "  $sc.WorkingDirectory = $appDir;" ^
  "  $sc.WindowStyle = 1;" ^
  "  $sc.Description = 'PacketLab AI - Cisco Packet Tracer Exercise to PKT Converter';" ^
  "  if (Test-Path $icon) { $sc.IconLocation = $icon + ',0' };" ^
  "  $sc.Save();" ^
  "  Write-Host ('[OK] Created shortcut: ' + $lnk)" ^
  "}"

if errorlevel 1 (
    echo [ERROR] Failed to create shortcut.
    exit /b 1
)

echo.
echo [OK] PacketLab AI shortcut added to Desktop and Start Menu.
endlocal
