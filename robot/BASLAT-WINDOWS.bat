@echo off
chcp 65001 >nul
rem Global AI Trading - bilgisayarda yerel baslatma (Docker gerekmez)
rem Telefondan da acmak icin: BASLAT-WINDOWS.bat telefon
cd /d "%~dp0backend"
set PYCMD=python
where python >nul 2>nul || set PYCMD=py -3
%PYCMD% --version >nul 2>nul || (echo Python 3.10+ bulunamadi. https://www.python.org/downloads adresinden kurun, kurarken "Add Python to PATH" kutusunu isaretleyin. & pause & exit /b 1)
if not exist .venv (echo Ilk kurulum: sanal ortam olusturuluyor... & %PYCMD% -m venv .venv)
call .venv\Scripts\activate.bat
if not exist .venv\kurulu4.txt (echo Paketler kuruluyor, bir kez... & pip install -q -r requirements-local.txt && echo ok> .venv\kurulu4.txt)
if not defined DATA_MODE set DATA_MODE=auto
if not defined PORT set PORT=8000
set HOST=127.0.0.1
if /i "%1"=="telefon" (
  set HOST=0.0.0.0
  echo Telefondan acmak icin bilgisayarin IPv4 adresini bulun ^(ipconfig^) ve telefonda http://IP:%PORT%/app/ acin.
  echo Windows guvenlik duvari sorarsa "Ozel aglara izin ver" deyin.
)
echo Bu bilgisayarda: http://localhost:%PORT%/app/   ^(durdurmak icin Ctrl+C^)
start "" /b cmd /c "timeout /t 3 >nul & start http://localhost:%PORT%/app/"
python dev_server.py
pause
