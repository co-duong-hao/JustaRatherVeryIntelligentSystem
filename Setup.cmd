@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
where uv >nul 2>nul || goto missing
where git >nul 2>nul || goto missing
where ollama >nul 2>nul || goto missing
if not exist "upstream\src\openjarvis\engine\ollama.py" (
  git submodule update --init --depth 1 upstream || goto failed
)
if not exist ".venv\Scripts\python.exe" (
  uv venv --python 3.12 || goto failed
)
uv pip install --python ".venv\Scripts\python.exe" -r requirements.txt || goto failed
".venv\Scripts\python.exe" -X utf8 download.py || goto failed
ollama pull qwen3:4b-instruct || goto failed
call JARVIS.cmd
exit /b
:missing
echo Please install Git, uv and Ollama first. See README.md.
:failed
echo Setup failed. Run Setup.cmd again to resume.
pause
exit /b 1
