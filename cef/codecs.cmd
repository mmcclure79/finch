@echo off
setlocal
set "FINCH_CEF_VARIANT=codecs"
if /i "%~1"=="live" goto live
call "%~dp0trial.cmd" %*
exit /b %errorlevel%
:live
cd /d "%~dp0.."
set "PYTHON=..\..\package6\python\Scripts\python.exe"
if defined FINCH_PYTHON set "PYTHON=%FINCH_PYTHON%"
"%PYTHON%" cef_trial.py live
exit /b %errorlevel%
