@echo off
setlocal
title Pantokrator Forge
cd /d "%~dp0"

rem FORGE_PYTHON lets you point at your own Python.
if defined FORGE_PYTHON goto run
set "FORGE_PYTHON=%~dp0.venv\Scripts\python.exe"
if exist "%FORGE_PYTHON%" goto run
set "FORGE_PYTHON=%USERPROFILE%\.pantokrator-forge\venv\Scripts\python.exe"
if exist "%FORGE_PYTHON%" goto run

echo First run: setting up.
set "FORGE_NOPAUSE=1"
call "%~dp0setup.bat"
set "FORGE_NOPAUSE="
if errorlevel 1 goto stop
set "FORGE_PYTHON=%~dp0.venv\Scripts\python.exe"
if not exist "%FORGE_PYTHON%" set "FORGE_PYTHON=%USERPROFILE%\.pantokrator-forge\venv\Scripts\python.exe"

:run
"%FORGE_PYTHON%" -m pforge %*
if errorlevel 1 goto stop
exit /b 0

:stop
if "%~1"=="" pause
exit /b 1
