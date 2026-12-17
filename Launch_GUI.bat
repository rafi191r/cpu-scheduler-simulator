@echo off
cd /d "%~dp0"

rem 1. Python launcher (installed by the python.org installer, even without PATH)
where pyw >nul 2>nul
if not errorlevel 1 (
    start "" pyw -3 gui.py
    exit /b
)

rem 2. pythonw on PATH
where pythonw >nul 2>nul
if not errorlevel 1 (
    start "" pythonw gui.py
    exit /b
)

rem 3. Default per-user python.org install location
set "PYW="
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
    if exist "%%D\pythonw.exe" set "PYW=%%D\pythonw.exe"
)
if defined PYW (
    start "" "%PYW%" gui.py
    exit /b
)

echo Python was not found on this computer.
echo.
echo Please install Python 3.10 or newer from https://www.python.org/downloads/
echo During setup, keep "tcl/tk and IDLE" checked (this installs Tkinter)
echo and tick "Add python.exe to PATH". Then run Launch_GUI.bat again.
echo.
pause
