@echo off
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "EXE=.venv\Scripts\python.exe"
if not exist "%EXE%" set "EXE=..\..\..\..\_work\ocr\Scripts\python.exe"
"%EXE%" src\evaluate.py replay B0
if not "%1"=="--quiet" pause
