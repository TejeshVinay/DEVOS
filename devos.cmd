@echo off
setlocal
set "PYTHONPATH=%~dp0;%PYTHONPATH%"
"%~dp0.venv\Scripts\python.exe" -B -m devos %*
exit /b %errorlevel%
