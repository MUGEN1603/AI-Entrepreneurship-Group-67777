@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3 -m venv .venv
  if errorlevel 1 goto failed
)
.venv\Scripts\python.exe -m pip install -r requirements-mcp.txt
if errorlevel 1 goto failed
.venv\Scripts\python.exe -m claimmate_e mcp
goto end
:failed
echo The Fleet server needs Python 3.10 or later and access to the listed Python packages.
:end
pause

