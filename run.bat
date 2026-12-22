@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe call build.bat
.venv\Scripts\python.exe src\main.py
