@echo off
title RISE — Rapid Image Similarity Engine
set PYTHONDONTWRITEBYTECODE=1
echo ============================================
echo   RISE - Rapid Image Similarity Engine
echo   http://localhost:6243
echo ============================================

where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python not found. Please install Python 3.10+ from https://python.org
    pause
    exit /b 1
)

python -B -c "import flask, flask_cors, PIL, imagehash, numpy" >nul 2>&1
if errorlevel 1 (
    echo Installing dependencies...
    pip install -r requirements.txt --quiet
)

echo.
echo Starting server...  (Press Ctrl+C to stop)
python -B app.py
pause
