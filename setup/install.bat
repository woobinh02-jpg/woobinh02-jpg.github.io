@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Market Screener 설치
where py >nul 2>nul && (py -3 "%~dp0install.py" %* & goto end)
where python >nul 2>nul && (python "%~dp0install.py" %* & goto end)
echo 파이썬을 찾지 못했습니다. https://www.python.org/downloads/ 에서 설치한 뒤 다시 실행하세요.
echo 설치 첫 화면에서 "Add python.exe to PATH"를 체크하세요.
:end
echo.
pause
