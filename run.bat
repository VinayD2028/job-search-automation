@echo off
title Job Search Automation
color 0A
echo ============================================
echo   Job Search Automation - Starting...
echo ============================================
echo.

:: Activate virtual environment
if exist "venv\Scripts\activate.bat" (
    call venv\Scripts\activate.bat
) else (
    echo WARNING: venv not found. Run setup.bat first.
    echo Trying system Python...
)

:: Start Ollama in the background (if installed and not already running)
ollama --version >nul 2>&1
if %errorlevel% equ 0 (
    echo Starting Ollama server...
    start /min "Ollama Server" ollama serve
    timeout /t 3 /nobreak >nul
    echo [OK] Ollama server started
)

:: Launch Streamlit
echo.
echo Launching Job Search App...
echo App will open at: http://localhost:8501
echo.
echo Press Ctrl+C in this window to stop the app.
echo.
streamlit run app.py --server.port 8501 --server.headless false --browser.gatherUsageStats false

pause
