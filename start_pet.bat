@echo off
rem Starts Agent Pet without a console window.
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" -m agentpet
