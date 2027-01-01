@echo off
setlocal
cd /d "%~dp0"
py -3 -c "import sys; sys.exit(sys.version_info < (3,9))" >nul 2>&1
if not errorlevel 1 (
    py -3 -B -X utf8 pm3-web\server.py
    goto finish
)
python -c "import sys; sys.exit(sys.version_info < (3,9))" >nul 2>&1
if errorlevel 1 (
    echo Install Python 3.9+ and make py or python available on PATH.
    pause
    exit /b 1
)
python -B -X utf8 pm3-web\server.py
:finish
if errorlevel 1 pause
