@echo off
REM MessageMate local autotype agent launcher.
REM Keep this window open while using the dashboard "Type into chat" button.
setlocal
cd /d "%~dp0.."

if not exist .venv\Scripts\python.exe goto :novenv

set CHATFLOW_API_URL=REPLACE_WITH_YOUR_CLOUD_URL
set CHATFLOW_API_KEY=REPLACE_WITH_YOUR_CLOUD_API_KEY

.venv\Scripts\python.exe -m local_agent.app
exit /b

:novenv
echo Virtual environment not found. Run:  python -m pip install -r local_agent\requirements-agent.txt
exit /b 1