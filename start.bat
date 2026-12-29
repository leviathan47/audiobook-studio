@echo off
setlocal
cd /d "%~dp0"
title Sonora

where py >nul 2>nul && (set "PY=py -3") || (set "PY=python")
%PY% -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul
if errorlevel 1 (
  echo Sonora needs Python 3.10 or newer. Get it from https://www.python.org/downloads/
  echo In the installer, tick "Add python.exe to PATH".
  pause
  exit /b 1
)

if not exist "venv\Scripts\python.exe" (
  echo Setting up Sonora for the first time. This takes a few minutes.
  %PY% -m venv venv || goto :failed
)
fc /b requirements.txt "venv\installed.txt" >nul 2>nul
if errorlevel 1 (
  echo Installing what Sonora needs...
  "venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -r requirements.txt || goto :failed
  copy /y requirements.txt "venv\installed.txt" >nul
)

where npm >nul 2>nul
if errorlevel 1 (
  if not exist "frontend\dist\index.html" (
    echo Sonora needs Node.js to build its interface. Get it from https://nodejs.org/
    pause
    exit /b 1
  )
) else (
  echo Preparing the interface...
  pushd frontend
  fc /b package-lock.json "node_modules\installed.txt" >nul 2>nul
  if errorlevel 1 (
    call npm ci --no-fund --no-audit || (popd & goto :failed)
    copy /y package-lock.json "node_modules\installed.txt" >nul
  )
  call npm run build --silent || (popd & goto :failed)
  popd
)

where ffmpeg >nul 2>nul
if errorlevel 1 echo Note: if Sonora says FFmpeg is missing, run this once: winget install Gyan.FFmpeg

"venv\Scripts\python.exe" -m sonora
if errorlevel 1 goto :failed
exit /b 0

:failed
echo.
echo Something went wrong. The message above says what.
pause
exit /b 1
