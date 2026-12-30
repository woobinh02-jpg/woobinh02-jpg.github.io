@echo off
cd /d "%~dp0.."
start "" "%~dp0..\..\env\Scripts\pythonw.exe" -m desk.app
