@echo off
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "EXE=.venv\Scripts\python.exe"
if not exist "%EXE%" set "EXE=..\..\..\..\_work\ocr\Scripts\python.exe"
if not exist "%EXE%" (
 echo Install requirements per README.md
 pause
 exit /b 1
)
"%EXE%" src\launch.py %*
if errorlevel 1 pause
