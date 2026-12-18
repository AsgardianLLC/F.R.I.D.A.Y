@echo off
title F.R.I.D.A.Y. update
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 upgrade_friday.py
) else (
  python upgrade_friday.py
)
echo.
pause
