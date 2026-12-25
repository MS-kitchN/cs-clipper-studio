@echo off
cd /d "%~dp0"
set PYV=-3.12
py %PYV% --version >nul 2>&1 || set PYV=-3.13
py %PYV% --version >nul 2>&1 || (echo Python 3.12 or 3.13 is needed. Install it from python.org, tick "Add to PATH". & pause & exit /b 1)
py %PYV% -m pip install -r requirements.txt
echo.
echo Done. Start the app with run_studio.bat
pause
