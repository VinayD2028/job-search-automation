@echo off
title Job Search Automation - Setup
color 0A
echo ============================================
echo   Job Search Automation - Windows Setup
echo ============================================
echo.

py -3.12 --version >nul 2>&1
if %errorlevel% neq 0 (
    echo ERROR: Python 3.12 not found.
    echo Download from: https://www.python.org/downloads/release/python-31210/
    pause & exit /b 1
)
echo [OK] Python 3.12 found

if exist "venv" rmdir /s /q venv 2>nul
echo Creating virtual environment with Python 3.12...
py -3.12 -m venv venv
call venv\Scripts\activate.bat

echo Installing packages...
pip install --upgrade pip
pip install -r requirements.txt

if not exist "storage\applications" mkdir "storage\applications"
if not exist "storage\job_descriptions" mkdir "storage\job_descriptions"
if not exist "credentials" mkdir "credentials"
if not exist "logs" mkdir "logs"
if not exist "master_resume" mkdir "master_resume"

echo.
echo ============================================
echo   Setup Complete!
echo ============================================
echo.
echo NEXT STEPS:
echo   1. Edit config.py and paste your Apify token:
echo      APIFY_API_TOKEN = "your_token_here"
echo      Get it free at: https://apify.com
echo.
echo   2. Make sure master_resume\master_resume.docx exists
echo.
echo   3. Double-click run.bat to start the app
echo.
pause
