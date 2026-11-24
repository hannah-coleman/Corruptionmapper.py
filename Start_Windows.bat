@echo off
cd /d "%~dp0"
echo Starting Signal Ledger (Local Public-Records Investigation Workbench)...
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 run_local.py --open
) else (
    python run_local.py --open
)
pause
