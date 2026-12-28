@echo off
setlocal

set "PROJECT_ROOT=%~dp0"
set "AGENT_A_DIR=%PROJECT_ROOT%agent1,2"
set "AGENT_B_DIR=%PROJECT_ROOT%agent 3,4"
set "PYTHON=%AGENT_A_DIR%\.venv\Scripts\python.exe"

if not exist "%PYTHON%" set "PYTHON=%USERPROFILE%\AppData\Local\Python\pythoncore-3.14-64\python.exe"
if not exist "%PYTHON%" set "PYTHON=%LOCALAPPDATA%\Python\pythoncore-3.14-64\python.exe"

if not exist "%PYTHON%" (
  echo Python was not found. Create agent1,2\.venv or install Python 3.14.
  pause
  exit /b 1
)

"%PYTHON%" -c "import fastapi, uvicorn, dotenv" >nul 2>&1
if errorlevel 1 (
  echo FastAPI, Uvicorn, or python-dotenv is missing from:
  echo %PYTHON%
  echo Install the requirements in agent1,2\requirements.txt and agent 3,4\requirements.txt
  pause
  exit /b 1
)

start "Agent 1 API - 8101" cmd /k "cd /d ""%AGENT_A_DIR%"" && ""%PYTHON%"" -m uvicorn member_a.api.agent1:app --host 127.0.0.1 --port 8101"
start "Agent 2 API - 8102" cmd /k "cd /d ""%AGENT_A_DIR%"" && ""%PYTHON%"" -m uvicorn member_a.api.agent2:app --host 127.0.0.1 --port 8102"
start "Agents 3 and 4 API - 8130" cmd /k "cd /d ""%AGENT_B_DIR%"" && ""%PYTHON%"" -m uvicorn member_b.api:app --host 127.0.0.1 --port 8130"

echo Started Agent 1 on port 8101, Agent 2 on port 8102, and Agents 3/4 on port 8130.
