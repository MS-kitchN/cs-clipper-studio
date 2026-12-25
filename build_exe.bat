@echo off
cd /d "%~dp0"
set PYV=-3.12
py %PYV% --version >nul 2>&1 || set PYV=-3.13
py %PYV% --version >nul 2>&1 || set PYV=
py %PYV% -m pip install -r requirements.txt pyinstaller
py %PYV% tools\build_exe.py
echo.
echo The app is in dist\cs-clipper-studio  (zip that folder to share it).
pause
