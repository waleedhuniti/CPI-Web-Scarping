@echo off
rem dnata holiday packages on this PC with the installed Google Chrome (visible window). Double-click, or run with other dates:
rem   run_packages_pc.cmd 2026-12-18 2026-12-22 3
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
python --version || (echo Python 3.10+ is needed: https://www.python.org/downloads/ & pause & exit /b 1)
python -m pip install --quiet --upgrade playwright openpyxl pillow || goto :err
set CI=2026-12-18
set CO=2026-12-22
set WEEK=3
if not "%~1"=="" set CI=%~1
if not "%~2"=="" set CO=%~2
if not "%~3"=="" set WEEK=%~3
python pc_packages.py %CI% %CO% %WEEK%
echo.
echo Files are in the "out" folder next to this file.
pause
exit /b 0
:err
echo Setup failed - see the messages above.
pause
exit /b 1
