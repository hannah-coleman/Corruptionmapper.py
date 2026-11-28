@echo off
cd /d "%~dp0"
echo ================================================================
echo   Signal Ledger v0.1.0-beta (Local-First Public Records Tool)
echo ================================================================
set PYCMD=
where py >nul 2>nul
if %errorlevel%==0 (
    set PYCMD=py -3
) else (
    where python >nul 2>nul
    if %errorlevel%==0 (
        set PYCMD=python
    )
)
if "%PYCMD%"=="" (
    echo.
    echo Python 3 is required to run Signal Ledger.
    echo Download Python 3 for Windows at: https://www.python.org/downloads/
    echo IMPORTANT: Check "Add Python to PATH" during installation.
    pause
    exit /b 1
)
%PYCMD% -c "import pypdf" >nul 2>nul
if errorlevel 1 (
    echo Installing PDF reader dependency ^(pypdf^) for first-time setup...
    %PYCMD% -m pip install --user --quiet "pypdf>=4"
)
echo Starting local server on http://127.0.0.1:8000/start.html ...
echo Everything stays on your computer. Close this window to stop.
%PYCMD% run_local.py --open
pause
