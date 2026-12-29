@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
if not exist ".venv\Scripts\python.exe" goto setup
if not exist "upstream\src\openjarvis\engine\ollama.py" goto setup
".venv\Scripts\python.exe" -X utf8 launch.py
if errorlevel 1 pause
exit /b
:setup
call Setup.cmd
