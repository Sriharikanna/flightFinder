@echo off
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (set "PY=python") else (set "PY=py -3")
%PY% -c "import sys; assert sys.version_info >= (3,11)" || goto missing
%PY% watch.py
pause
exit /b
:missing
echo Install Python 3.11 or newer from python.org.
pause
exit /b 1
