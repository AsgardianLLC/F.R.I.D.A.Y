@echo off
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 setup_friday.py
) else (
  python setup_friday.py
)
echo.
pause
