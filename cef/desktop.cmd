@echo off
setlocal
cd /d "%~dp0.."
set "PYTHON=..\..\package6\python\Scripts\python.exe"
if defined FINCH_PYTHON set "PYTHON=%FINCH_PYTHON%"
"%PYTHON%" cef_desktop.py
exit /b %errorlevel%
