@echo off
setlocal
cd /d "%~dp0"
title Sonora

if not exist "sonora\__main__.py" (
  echo Sonora can't start from inside the zip file.
  echo Close this window, right-click the zip file, choose "Extract All", and open start.bat in the new folder.
  goto :hold
)

set "UV_VERSION=0.14.0"
set "UV=tools\uv-%UV_VERSION%.exe"
set "UV_URL=https://files.pythonhosted.org/packages/bf/58/06a44d31faa6c149eb8ff52b5f8788a1a7ab49a99600d648c49c96d0f53d/uv-0.14.0-py3-none-win_amd64.whl"
set "UV_SHA256=bf2aa77b0798ddc74520593c4a89f37deca603761eec08a792587a934f42ecb3"
set "UV_PYTHON_PREFERENCE=only-managed"
set "UV_LINK_MODE=copy"

fc /b requirements.txt "venv\installed.txt" >nul 2>nul
if not errorlevel 1 goto :start

echo.
echo   Setting up Sonora. This happens once and takes a few minutes.
echo   It downloads about 200 MB. Nothing else has to be installed.
echo.
if not exist "%UV%" (
  if not exist tools mkdir tools
  powershell -NoProfile -ExecutionPolicy Bypass -File "tools\get-uv.ps1" "%UV_URL%" "%UV_SHA256%" "%UV%" || goto :failed
)
if not exist "venv\Scripts\python.exe" (
  "%UV%" venv --python 3.12 venv || goto :failed
)
"%UV%" pip install --python "venv\Scripts\python.exe" -r requirements.txt || goto :failed
copy /y requirements.txt "venv\installed.txt" >nul

:start
"venv\Scripts\python.exe" -m sonora %*
if errorlevel 1 goto :failed
exit /b 0

:failed
echo.
echo Something went wrong. The message above says what.
echo Check the internet connection and open start.bat again. It carries on where it stopped.
:hold
if not defined CI pause
exit /b 1
