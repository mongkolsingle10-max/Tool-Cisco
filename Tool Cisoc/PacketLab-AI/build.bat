@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo   PacketLab AI - Windows Portable ^& Installer Build Script
echo ============================================================

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] .venv not found. Run setup.bat first.
    exit /b 1
)

set "PY=.venv\Scripts\python.exe"
set "DIST=dist"
set "PORTABLE=%DIST%\PacketLab-AI-Portable"

if exist "build" rmdir /s /q "build"
if exist "%PORTABLE%" rmdir /s /q "%PORTABLE%"
if exist "%DIST%\PacketLab-AI-Portable.zip" del /f /q "%DIST%\PacketLab-AI-Portable.zip"
if exist "%DIST%\PacketLab-AI-Setup.exe" del /f /q "%DIST%\PacketLab-AI-Setup.exe"

echo [1/3] Building Portable Windows Application via PyInstaller...
"%PY%" -m PyInstaller --noconfirm --clean --windowed --onedir ^
    --name "PacketLab-AI" ^
    --icon "app/assets/packetlab.ico" ^
    --distpath "%DIST%" ^
    --collect-data pkt_core ^
    --collect-submodules pkt_core ^
    --collect-submodules keyring.backends ^
    --hidden-import openpyxl ^
    --hidden-import reportlab ^
    --hidden-import docx ^
    --hidden-import pymupdf ^
    --hidden-import pywinauto ^
    --exclude-module PySide6.QtWebEngineCore ^
    --exclude-module PySide6.QtWebEngineWidgets ^
    --exclude-module PySide6.Qt3DCore ^
    --exclude-module PySide6.QtQuick ^
    --exclude-module PySide6.QtQml ^
    --add-data "templates;templates" ^
    --add-data "app/assets;app/assets" ^
    --add-data "app/themes;app/themes" ^
    --add-data "app/translations;app/translations" ^
    "app/main.py"
if errorlevel 1 exit /b 1

move "%DIST%\PacketLab-AI" "%PORTABLE%" >nul
if not exist "%PORTABLE%\exports" mkdir "%PORTABLE%\exports"
xcopy /E /I /Y "exports\samples" "%PORTABLE%\exports\samples" >nul 2>nul

echo [2/3] Archiving Portable Windows Package (PacketLab-AI-Portable.zip)...
"%PY%" -c "import shutil; shutil.make_archive(r'%DIST%\PacketLab-AI-Portable', 'zip', r'%PORTABLE%')"
if errorlevel 1 exit /b 1

echo [3/3] Building Windows Installer Executable (PacketLab-AI-Setup.exe)...
where iscc >nul 2>nul
if %errorlevel%==0 (
    echo Using Inno Setup Compiler...
    iscc "installer\PacketLabAI.iss"
) else (
    echo Building self-contained Windows Setup Wizard executable via PyInstaller...
    "%PY%" -m PyInstaller --noconfirm --clean --windowed --onefile ^
        --name "PacketLab-AI-Setup" ^
        --distpath "%DIST%" ^
        --add-data "%DIST%\PacketLab-AI-Portable.zip;." ^
        "installer\setup_wizard.py"
)
if errorlevel 1 exit /b 1

echo.
echo [OK] Build complete!
echo   Portable App : %PORTABLE%\PacketLab-AI.exe
echo   Portable Zip : %DIST%\PacketLab-AI-Portable.zip
echo   Installer    : %DIST%\PacketLab-AI-Setup.exe
endlocal
