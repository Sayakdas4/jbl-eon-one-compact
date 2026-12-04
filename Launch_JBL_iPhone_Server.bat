@echo off
cd /d "%~dp0"
echo Starting JBL Universal Monitor ^& iPhone Bridge Server...
python "%~dp0jbl_web_server.py"
pause
