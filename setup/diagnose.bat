@echo off
chcp 65001 >nul
cd /d "%~dp0.."
"%~dp0..\..\env\Scripts\python.exe" -X utf8 -m desk.diag
echo.
pause
