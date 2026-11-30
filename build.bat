@echo off
cd /d "%~dp0"
python -m pip install -r requirements.txt pyinstaller
python -m PyInstaller --noconfirm --clean HardwareMonitor.spec
echo.
echo Selesai. File: dist\HardwareMonitor.exe
pause
