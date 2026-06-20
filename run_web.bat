@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
echo Starting Telugu Voice Web App...
echo Open: http://127.0.0.1:5000
python web_app.py
