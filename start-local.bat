@echo off
title FraudShield Local Launcher
echo ============================================
echo   FinSphere AI - FraudShield  ^|  Local Dev
echo ============================================
echo.
start "FraudShield Backend" "%~dp0backend\run-backend.bat"
start "FraudShield Frontend" "%~dp0frontend\run-frontend.bat"
echo Waiting for servers to start...
timeout /t 8 /nobreak >nul
start "" "http://localhost:5173/"
echo.
echo App:  http://localhost:5173
echo API:  http://127.0.0.1:8000/docs
echo.
echo Keep the two server windows open while using the app.
pause
