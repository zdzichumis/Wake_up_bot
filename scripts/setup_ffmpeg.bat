@echo off
setlocal

cd /d "%~dp0.."

set "FFMPEG_DIR=%CD%\tools\ffmpeg\bin"
set "FFMPEG_EXE=%FFMPEG_DIR%\ffmpeg.exe"

if exist "%FFMPEG_EXE%" (
    echo Requirement already satisfied: FFmpeg in "%FFMPEG_DIR%"
    exit /b 0
)

echo Installing FFmpeg...

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ErrorActionPreference='Stop';" ^
  "$url='https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip';" ^
  "$zip=$env:TEMP+'\ffmpeg.zip';" ^
  "$tmp=$env:TEMP+'\ffmpeg_tmp';" ^
  "Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue;" ^
  "New-Item -ItemType Directory -Force -Path $tmp | Out-Null;" ^
  "Invoke-WebRequest -Uri $url -OutFile $zip;" ^
  "Expand-Archive -Path $zip -DestinationPath $tmp -Force;" ^
  "$ff = Get-ChildItem -Path $tmp -Recurse -Filter ffmpeg.exe | Select-Object -First 1;" ^
  "if(-not $ff){ throw 'ffmpeg.exe not found after extraction.' }" ^
  "$bin = Split-Path -Path $ff.FullName -Parent;" ^
  "New-Item -ItemType Directory -Force -Path '%FFMPEG_DIR%' | Out-Null;" ^
  "Copy-Item -Path (Join-Path $bin '*') -Destination '%FFMPEG_DIR%' -Recurse -Force"

if not exist "%FFMPEG_EXE%" (
    echo ERROR: FFmpeg installation failed.
    pause
    exit /b 1
)

echo FFmpeg installed to location %FFMPEG_DIR%