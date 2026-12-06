@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if not errorlevel 1 (
    set "PYTHON_CMD=py -3"
) else (
    where python >nul 2>nul
    if errorlevel 1 goto :python_missing
    set "PYTHON_CMD=python"
)

if not exist ".venv\Scripts\python.exe" (
    %PYTHON_CMD% -m venv .venv
    if errorlevel 1 goto :venv_failed
)

".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :install_failed

".venv\Scripts\python.exe" app.py
exit /b %errorlevel%

:python_missing
echo Python was not found. Install Python and enable the Python launcher or add Python to PATH.
pause
exit /b 1

:venv_failed
echo Failed to create the virtual environment.
pause
exit /b 1

:install_failed
echo Failed to install dependencies. Check your internet connection and try again.
pause
exit /b 1
