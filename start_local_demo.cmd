@echo off
echo Starting CURisk local integrated demo...
echo Open http://127.0.0.1:8000/?integration=1 after READY appears.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Missing .venv. Run: py -3.14 -m venv .venv
  echo Then install dependencies.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -X utf8 start_local_demo.py
pause
