@echo off
cd /d "%~dp0"
set PYV=-3.12
py %PYV% --version >nul 2>&1 || set PYV=-3.13
py %PYV% --version >nul 2>&1 || set PYV=
py %PYV% app.py
if errorlevel 1 pause
