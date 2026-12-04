@echo off
setlocal
cd /d "%~dp0"
if exist "%USERPROFILE%\miniconda3\pythonw.exe" (
  start "" "%USERPROFILE%\miniconda3\pythonw.exe" "%~dp0distributor_gui.py"
  exit /b
)
where pythonw.exe >nul 2>nul
if not errorlevel 1 (
  start "" pythonw.exe "%~dp0distributor_gui.py"
  exit /b
)
echo Please install Python 3 with Tkinter and Paramiko, then run distributor_gui.py.
pause
