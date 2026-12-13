@echo off
chcp 65001 >nul
title HNS TV - Python Website
cd /d "%~dp0"
echo.
echo  ==============================================
echo    HNS TV Website start ho rahi hai...
echo  ==============================================
echo.

set "PY="
python --version >nul 2>&1 && set "PY=python"
if not defined PY py --version >nul 2>&1 && set "PY=py"
if not defined PY (
  echo  [X] Python nahi mila!
  echo      https://www.python.org/downloads/  se Python install karein.
  echo      Install karte waqt "Add Python to PATH" zaroor tick karein.
  echo.
  pause
  exit /b 1
)

echo  [1/2] Zaroori library (Flask) install ho rahi hai...
%PY% -m pip install -r requirements.txt --disable-pip-version-check -q
echo.
echo  [2/2] Website chal rahi hai. Browser khud khul jayega:
echo        http://127.0.0.1:5000
echo        (Band karne ke liye yeh window band kar dein ya CTRL + C dabayein)
echo.
set HNSTV_OPEN_BROWSER=1
%PY% app.py
pause
