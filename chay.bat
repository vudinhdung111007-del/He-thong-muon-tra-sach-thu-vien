@echo off
rem Bam dup de chay website. Lan dau can Internet de cai thu vien, cac lan sau thi khong.
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set VENV=.venv\Scripts\python.exe

if not exist requirements.txt goto not_extracted
if not exist .venv\da-cai.txt goto install
fc /b requirements.txt .venv\da-cai.txt >nul
if %errorlevel% equ 0 goto run

:install
set PY=py -3
%PY% -c "" >nul 2>&1
if %errorlevel% neq 0 set PY=python
%PY% -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1
if %errorlevel% neq 0 goto no_python

echo Dang cai thu vien, chi lam mot lan, khoang mot phut...
%PY% -m venv .venv
if %errorlevel% neq 0 goto failed
%VENV% -m pip install --disable-pip-version-check --quiet -r requirements.txt
if %errorlevel% neq 0 goto failed
copy /y requirements.txt .venv\da-cai.txt >nul

:run
%VENV% -m app --open
echo.
pause
exit /b

:not_extracted
echo Hay giai nen ca thu muc ra truoc, roi bam dup chay.bat trong thu muc vua giai nen.
pause
exit /b 1

:no_python
echo Can Python 3.11 tro len: https://www.python.org/downloads/
echo Luc cai nho danh dau o "Add python.exe to PATH", xong thi bam dup lai file nay.
pause
exit /b 1

:failed
echo Cai thu vien chua xong. Kiem tra Internet roi bam dup lai file nay.
pause
exit /b 1
