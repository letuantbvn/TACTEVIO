@echo off
cd /d "%~dp0"
python studio_qt.py
if errorlevel 1 pause
