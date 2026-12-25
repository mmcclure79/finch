@echo off
setlocal
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" || exit /b 1
cd /d "%~dp0.."
set "PATH=%CD%\..\..\Dependencies\tools\Scripts;%PATH%"
set "SDK=%CD%\..\cef158"
set "OUT=build"
if defined FINCH_CEF_SDK (
    set "SDK=%FINCH_CEF_SDK%"
    set "OUT=build\codecs"
)
cmake -S cef -B "%OUT%" -G Ninja -DCEF_ROOT:PATH="%SDK%" -DUSE_SANDBOX=ON -DCMAKE_BUILD_TYPE=Release || exit /b 1
cmake --build "%OUT%" --parallel 8 %*
