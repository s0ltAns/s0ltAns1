@echo off
rem PDF Studio launcher for Windows: sets up a private Python environment on first run, then starts the app.
cd /d "%~dp0"
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
if not exist ".venv\Scripts\python.exe" (
  echo First run: installing PDF Studio ^(this takes a minute^)...
  %PY% -m venv .venv || (echo Python 3.10+ is required. Install it from https://www.python.org/downloads/ & pause & exit /b 1)
  ".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || (pause & exit /b 1)
)
".venv\Scripts\python.exe" -m pdfstudio %*
pause
