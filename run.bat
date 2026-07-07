@echo off
chcp 65001 >nul
cd /d "%~dp0"

set "VENV_PYTHON=.venv\Scripts\python.exe"

if exist "%VENV_PYTHON%" (
  "%VENV_PYTHON%" "scripts\start_web.py"
  goto finish
)

where py >nul 2>nul
if %errorlevel%==0 (
  py -3 "scripts\start_web.py"
  goto finish
)

where python >nul 2>nul
if %errorlevel%==0 (
  python "scripts\start_web.py"
  goto finish
)

echo Python was not found. Please install Python 3.9+ first.
pause
exit /b 1

:finish
if errorlevel 1 pause
