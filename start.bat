@echo off
title MyTutor
rem start.bat = this computer only.  start.bat phone = also a phone on the same Wi-Fi (https).
cd /d "%~dp0"
echo Starting MyTutor...
set PYTHONUTF8=1
if /i "%1"=="phone" (
  set MYTUTOR__SERVER__HOST=0.0.0.0
  set MYTUTOR__SERVER__HTTPS=true
)
.venv\Scripts\python -m mytutor.main
if errorlevel 1 (
  echo.
  echo MyTutor stopped. The reason is shown above.
  pause
)
