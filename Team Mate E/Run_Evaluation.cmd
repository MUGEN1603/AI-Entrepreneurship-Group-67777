@echo off
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel% equ 0 (
  py -3 -m claimmate_e evaluate --output evaluation\latest
) else (
  python -m claimmate_e evaluate --output evaluation\latest
)
pause

