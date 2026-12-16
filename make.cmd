@echo off
setlocal
if /I not "%~1"=="check" exit /b 2
pushd "%~dp0" || exit /b 1
call npm.cmd run verify
set "result=%errorlevel%"
popd
exit /b %result%
