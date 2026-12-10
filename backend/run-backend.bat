@echo off
title FraudShield Backend
cd /d "%~dp0"
echo Starting FinSphere AI - FraudShield backend on http://127.0.0.1:8000
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
echo.
echo Backend stopped.
pause
