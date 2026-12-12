@echo off
rem The whole PC check of the old editor (see README.md). The result: REPORT.md here.
cd /d "%~dp0.."
if exist "%~dp0..\..\.venv\Scripts\python.exe" (set "PY=%~dp0..\..\.venv\Scripts\python.exe") else (set "PY=python")
"%PY%" -u devtests\run_all.py %*
pause
