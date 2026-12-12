@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo   PacketLab AI - Environment Setup
echo ============================================================

set "PY_CMD="
python -c "import sys; assert sys.version_info >= (3, 10)" >nul 2>nul
if %errorlevel%==0 (
    for /f "delims=" %%I in ('python -c "import sys; print(sys.executable)"') do set "PY_CMD=%%I"
)
if not defined PY_CMD if exist "%LOCALAPPDATA%\Python\pythoncore-3.14-64\python.exe" (
    set "PY_CMD=%LOCALAPPDATA%\Python\pythoncore-3.14-64\python.exe"
)
if not defined PY_CMD if exist "%LOCALAPPDATA%\Python\bin\python.exe" (
    set "PY_CMD=%LOCALAPPDATA%\Python\bin\python.exe"
)
if not defined PY_CMD (
    py -3 -c "import sys; assert sys.version_info >= (3, 10)" >nul 2>nul
    if not errorlevel 1 (
        for /f "delims=" %%I in ('py -3 -c "import sys; print(sys.executable)"') do set "PY_CMD=%%I"
    )
)
if not defined PY_CMD (
    echo [ERROR] Python 3.10+ not found on PATH. Please install Python 3.10+.
    exit /b 1
)

set "NEED_VENV=0"
if not exist ".venv\Scripts\python.exe" (
    set "NEED_VENV=1"
) else (
    ".venv\Scripts\python.exe" -V >nul 2>nul
    if errorlevel 1 (
        echo Existing .venv points to a missing Python installation. Recreating .venv ...
        rmdir /s /q ".venv"
        set "NEED_VENV=1"
    )
)

if "%NEED_VENV%"=="1" (
    echo Creating virtual environment in .venv using "%PY_CMD%" ...
    "%PY_CMD%" -m venv .venv
    if errorlevel 1 exit /b 1
)

echo Installing dependencies from requirements.txt ...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 exit /b 1

echo.
echo [OK] Setup complete. Run run.bat to launch PacketLab AI.
endlocal
