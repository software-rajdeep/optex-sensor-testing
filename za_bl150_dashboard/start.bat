@echo off
cd /d "%~dp0"
start "" http://127.0.0.1:8795/
python -u app.py
