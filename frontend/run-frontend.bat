@echo off
title FraudShield Frontend
cd /d "%~dp0"
echo Starting FinSphere AI - FraudShield frontend on http://localhost:5173
call npm.cmd run dev
echo.
echo Frontend stopped.
pause
