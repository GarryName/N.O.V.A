@echo off
cd /d "%~dp0"
echo Installing backend dependencies (if needed)...
cd backend
python -m pip install -r requirements.txt >nul 2>&1
echo Starting NOVA backend on http://127.0.0.1:8765 ...
echo Open http://127.0.0.1:8765 in your browser.
python run.py
pause
