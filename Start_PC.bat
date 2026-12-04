@echo off
cd /d "%~dp0"
if not exist "dist\TACTEVIO_PC_v4.0.2.exe" (
  echo V4.0.2 EXE not found. Run Build_Release.bat.
  pause
  exit /b 1
)
start "" "dist\TACTEVIO_PC_v4.0.2.exe"
