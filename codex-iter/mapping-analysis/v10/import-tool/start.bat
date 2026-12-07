@echo off
chcp 65001 >nul
cd /d "%~dp0"
"D:\anaconda\python.exe" server.py
pause
