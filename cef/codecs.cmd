@echo off
setlocal
set "FINCH_CEF_VARIANT=codecs"
call "%~dp0trial.cmd" %*
exit /b %errorlevel%
