@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || exit /b 2
if "%~1"=="" (
  echo Drag a ZIP or folder containing a VQS manifest onto this script.
  pause
  popd
  exit /b 2
)
"vqs-release.exe" check "%~f1"
set "result=%errorlevel%"
echo.
pause
popd
exit /b %result%
