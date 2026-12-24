@echo off
setlocal
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" || exit /b 1
cd /d "%~dp0.."
set "PATH=%CD%\..\..\Dependencies\tools\Scripts;%PATH%"
cmake -S cef -B build -G Ninja -DCEF_ROOT:PATH="%CD%\..\cef158" -DUSE_SANDBOX=ON -DCMAKE_BUILD_TYPE=Release || exit /b 1
cmake --build build --parallel 8 %*
