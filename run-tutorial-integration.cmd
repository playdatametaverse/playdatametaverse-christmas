@echo off
setlocal
cd /d "%~dp0"
if not defined CAMPUS_PYTHON_PATH set "CAMPUS_PYTHON_PATH=%~dp0.venv\Scripts\python.exe"
"%CAMPUS_PYTHON_PATH%" run-split.py --tutorial integration --frontend-port 15229 --backend-port 15230 %*
if errorlevel 1 pause
