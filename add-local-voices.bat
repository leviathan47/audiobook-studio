@echo off
cd /d "%~dp0"
title Add local voices to Sonora
if not exist "venv\Scripts\python.exe" (
  echo Run start.bat once first, then run this again.
  pause
  exit /b 1
)
echo Adding voices that work without internet. The download is about 350 MB.
"venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements-local-voices.txt || goto :failed
"venv\Scripts\python.exe" -m sonora.tts.kokoro || goto :failed
pause
exit /b 0

:failed
echo.
echo Something went wrong. The message above says what.
pause
exit /b 1
