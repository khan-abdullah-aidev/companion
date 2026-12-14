@echo off
cd /d "%~dp0"
if not exist .venv (
  echo First-time setup: creating environment and installing packages. This takes a few minutes...
  py -3.12 -m venv .venv || py -3.11 -m venv .venv || python -m venv .venv
  .venv\Scripts\python -m pip install --upgrade pip
  .venv\Scripts\pip install -r requirements.txt
)
if not exist .env (
  copy .env.example .env >nul
  echo.
  echo  Opening .env - paste your free API key into LLM_API_KEY, save, then run start.bat again.
  notepad .env
  exit /b
)
start "" http://localhost:8000
.venv\Scripts\python server.py
pause
