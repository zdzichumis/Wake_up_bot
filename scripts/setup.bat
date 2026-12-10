@echo off
setlocal

cd /d "%~dp0.."

if not exist ".env" (
    if not exist ".env_template" (
        echo ERROR: .env does not exist and .env_template was not found.
        pause
        exit /b 1
    )

    copy /y ".env_template" ".env" >nul
    echo Created .env from .env_template.
    echo Please fill in the newly created .env file, then run this script again.
    pause
    exit /b 0
)

for /f "usebackq tokens=1,* delims==" %%A in (".env") do (
    if /i "%%A"=="PYTHON_LOC" set "PYTHON_LOC=%%B"
)

if not defined PYTHON_LOC (
    echo ERROR: PYTHON_LOC not set in .env file.
    pause
    exit /b 1
)

set "PYTHON_CMD=%PYTHON_LOC%\python.exe"
if not exist "%PYTHON_CMD%" set "PYTHON_CMD=%PYTHON_LOC%\pythonw.exe"

if not exist "%PYTHON_CMD%" (
    echo ERROR: Python not found in %PYTHON_LOC%
    pause
    exit /b 1
)

"%PYTHON_CMD%" -m pip install --upgrade pip
"%PYTHON_CMD%" -m pip install -r requirements.txt

call "%CD%\scripts\setup_ffmpeg.bat"
if errorlevel 1 (
    echo ERROR: FFmpeg setup failed.
    pause
    exit /b 1
)

echo Installation of requirements finished successfully.
pause