@echo off
setlocal
cd /d "%~dp0"
title Add local voices to Sonora
if not exist "venv\installed.txt" (
  echo Open start.bat once first, then open this again.
  goto :hold
)
echo Adding voices that work without internet. The download is about 350 MB.
"tools\uv-0.14.0.exe" pip install --python "venv\Scripts\python.exe" -r requirements-local-voices.txt || goto :failed
"venv\Scripts\python.exe" -m sonora.tts.kokoro || goto :failed
echo Done. Open start.bat, and the new voices are there.
goto :done

:failed
echo.
echo Something went wrong. The message above says what.
:hold
if not defined CI pause
exit /b 1

:done
if not defined CI pause
exit /b 0
