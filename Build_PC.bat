@echo off
cd /d "%~dp0"
python -m PyInstaller --noconfirm --onefile --windowed --name TACTEVIO_PC_v4.0.2 --icon "%~dp0assets\app.ico" --version-file "%~dp0assets\version_info.txt" --add-data "%~dp0assets;assets" --workpath build\pc_v402 --specpath build --distpath dist --hidden-import pycaw.pycaw --collect-submodules comtypes --collect-submodules obsws_python --collect-submodules paho.mqtt --collect-submodules zeroconf --collect-submodules websockets studio_qt.py
set "build_rc=%errorlevel%"
exit /b %build_rc%
