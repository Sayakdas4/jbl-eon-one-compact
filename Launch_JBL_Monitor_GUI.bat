@echo off
cd /d "%~dp0"
start "" pythonw "%~dp0jbl_controller_gui.py"
if errorlevel 1 (
    python "%~dp0jbl_controller_gui.py"
    pause
)
