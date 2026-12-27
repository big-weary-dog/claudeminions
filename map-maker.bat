@echo off
setlocal
title Map Maker
cd /d "%~dp0"

rem MAP_MAKER_PYTHON lets you point at your own Python.
if defined MAP_MAKER_PYTHON goto run
set "MAP_MAKER_PYTHON=%~dp0.venv\Scripts\python.exe"
if exist "%MAP_MAKER_PYTHON%" goto run
set "MAP_MAKER_PYTHON=%USERPROFILE%\.claudeminions\venv\Scripts\python.exe"
if exist "%MAP_MAKER_PYTHON%" goto run

echo First run: setting up.
set "MAP_MAKER_NOPAUSE=1"
call "%~dp0setup.bat"
set "MAP_MAKER_NOPAUSE="
if errorlevel 1 goto stop
set "MAP_MAKER_PYTHON=%~dp0.venv\Scripts\python.exe"
if not exist "%MAP_MAKER_PYTHON%" set "MAP_MAKER_PYTHON=%USERPROFILE%\.claudeminions\venv\Scripts\python.exe"

:run
"%MAP_MAKER_PYTHON%" -m claudeminions %*
if errorlevel 1 goto stop
exit /b 0

:stop
if "%~1"=="" pause
exit /b 1
