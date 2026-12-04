@echo off
cd /d "%~dp0"
call Build_APK.bat < nul
if errorlevel 1 exit /b 1
call Build_PC.bat < nul
if errorlevel 1 exit /b 1
python sign_release.py
if errorlevel 1 exit /b 1
python build_installer.py
if errorlevel 1 exit /b 1
python write_release_checksums.py
exit /b %errorlevel%
