@echo off
setlocal

cd /d "%~dp0.."

set "DISCORD_LOC="
set "PYTHON_LOC="

if not exist ".env" (
        echo ERROR: .env does not exist. Run the script setup.bat first.
        pause
        exit /b 1
)

for /f "usebackq tokens=1,* delims==" %%A in (".env") do (
    if /i "%%A"=="DISCORD_LOC" set "DISCORD_LOC=%%B"
    if /i "%%A"=="PYTHON_LOC" set "PYTHON_LOC=%%B"
)

if defined DISCORD_LOC (
    start "" "%DISCORD_LOC%" --processStart Discord.exe
)

if not defined PYTHON_LOC (
    echo ERROR: PYTHON_LOC not set in .env
    pause
    exit /b 1
)

set "PYTHON_CMD=%PYTHON_LOC%\pythonw.exe"
REM set "PYTHON_CMD=%PYTHON_LOC%\python.exe"

if not exist "%PYTHON_CMD%" (
    echo ERROR: Python not found in %PYTHON_LOC%
    pause
    exit /b 1
)

set "BOT_LOC=%CD%\libs\Wake_up_bot.pyw"
start "" "%PYTHON_CMD%" "%BOT_LOC%"
REM "%PYTHON_CMD%" "%BOT_LOC%"

REM pause