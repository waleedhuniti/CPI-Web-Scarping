@echo off
rem Everything Emirates on this PC with the installed Google Chrome: Emirates flights + Emirates Holidays packages.
rem Double-click, or run with other dates:  run_emirates_pc.cmd TICKET_OUT TICKET_BACK CHECKIN CHECKOUT
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
python --version || (echo Python 3.10+ is needed: https://www.python.org/downloads/ & pause & exit /b 1)
python -m pip install --quiet --upgrade playwright openpyxl pillow "scrapling[fetchers]" || goto :err
set TOUT=2026-12-18
set TBACK=2026-12-25
set CI=2026-12-18
set CO=2026-12-22
if not "%~1"=="" set TOUT=%~1
if not "%~2"=="" set TBACK=%~2
if not "%~3"=="" set CI=%~3
if not "%~4"=="" set CO=%~4
python pc_emirates.py %TOUT% %TBACK% %CI% %CO%
echo.
echo Send back the file in the "out" folder (emirates_*.xlsx).
pause
exit /b 0
:err
echo Setup failed - see the messages above.
pause
exit /b 1
