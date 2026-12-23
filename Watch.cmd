@echo off
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (set "PY=python") else (set "PY=py -3")
%PY% -c "import sys; assert sys.version_info >= (3,11)" || goto missing
%PY% -c "from zoneinfo import ZoneInfo; ZoneInfo('Asia/Kolkata')" 2>nul || %PY% -m pip install -r requirements.txt || goto missing
%PY% watch.py
pause
exit /b
:missing
echo Install Python 3.11 or newer from python.org and check internet access for tzdata.
pause
exit /b 1
