@echo off
setlocal
cd /d "%~dp0.."
set "PYTHONIOENCODING=utf-8"
set "PYTHON=..\..\package6\python\Scripts\python.exe"
if defined FINCH_PYTHON set "PYTHON=%FINCH_PYTHON%"
if /i "%~1"=="media" goto media
if /i "%~1"=="twitch" goto twitch
if /i "%~1"=="sandbox" goto sandbox
echo Choose a private Finch CEF test.
echo 1. Local playback
echo 2. Twitch - stop before entering any password or code
echo 3. Renderer integrity during local playback
choice /c 123
if errorlevel 3 goto sandbox
if errorlevel 2 goto twitch
:media
"%PYTHON%" cef_trial.py media
goto done
:twitch
"%PYTHON%" cef_trial.py twitch
goto done
:sandbox
"%PYTHON%" cef\check_sandbox.py
:done
set "result=%errorlevel%"
if "%~1"=="" pause
exit /b %result%
