@echo off
setlocal
title Pantokrator Forge setup
cd /d "%~dp0"

rem Windows limits most programs to paths of 260 characters. If this folder is
rem already deep, the libraries go to a short folder in your profile instead.
set "HERE=%~dp0"
set "VENV=%~dp0.venv"
if not "%HERE:~90,1%"=="" (
  set "VENV=%USERPROFILE%\.pantokrator-forge\venv"
  echo This folder's path is long, and Windows has trouble with long paths.
  echo The libraries will go to %USERPROFILE%\.pantokrator-forge instead.
  echo.
)

set "PY="
for %%C in ("py -3" "python") do (
  if not defined PY (
    %%~C -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul && set "PY=%%~C"
  )
)
set "STOCK=%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
if not defined PY if exist "%STOCK%" set PY="%STOCK%"
if not defined PY (
  echo Python 3.11 or newer was not found.
  echo Install it from https://www.python.org/downloads/ and run setup.bat again.
  if not defined FORGE_NOPAUSE pause
  exit /b 1
)

echo Setting up with %PY%. This downloads numpy, scipy and Pillow from pypi.org, about 70 MB.
%PY% -m venv "%VENV%" || goto failed
"%VENV%\Scripts\python.exe" -m pip install --disable-pip-version-check "numpy>=2.0" "scipy>=1.14" "Pillow>=11" || goto failed
"%VENV%\Scripts\python.exe" -c "import numpy, scipy, PIL" || goto failed
echo.
echo Ready. Double-click forge.bat to start.
if not defined FORGE_NOPAUSE pause
exit /b 0

:failed
echo.
echo Setup did not finish. The lines above say why. Check your internet connection and try again.
if not defined FORGE_NOPAUSE pause
exit /b 1
