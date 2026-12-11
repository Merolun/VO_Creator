@echo off
rem Double-click launcher: installs the dependency on first run, then starts the window without a console.
cd /d "%~dp0"
python -c "import openpyxl" 2>nul || python -m pip install -r requirements.txt
start "" pythonw -m vo_creator
