@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || exit /b 2
"vqs-release.exe" check examples/bundle
set "result=%errorlevel%"
echo.
pause
popd
exit /b %result%
