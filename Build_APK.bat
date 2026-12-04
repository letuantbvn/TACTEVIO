@echo off
cd /d "%~dp0"
python build_apk.py
if errorlevel 1 (
  echo Android APK build or signature verification failed.
  pause
  exit /b 1
)
if not exist "dist\TACTEVIO_v4.0.2.apk" (
  echo Versioned V4.0.2 APK was not created.
  pause
  exit /b 1
)
echo Created dist\TACTEVIO_v4.0.2.apk
