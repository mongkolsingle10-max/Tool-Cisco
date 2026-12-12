@echo off
setlocal
cd /d "%~dp0"

set "NEED_SETUP=0"
if not exist ".venv\Scripts\python.exe" (
    set "NEED_SETUP=1"
) else (
    ".venv\Scripts\python.exe" -V >nul 2>nul
    if errorlevel 1 set "NEED_SETUP=1"
)

if "%NEED_SETUP%"=="1" (
    echo Virtual environment not found or invalid for this PC. Running setup.bat first...
    call setup.bat
    if errorlevel 1 exit /b 1
)

if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" "app\main.py"
) else (
    ".venv\Scripts\python.exe" "app\main.py"
)
endlocal
