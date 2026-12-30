@echo off
setlocal EnableExtensions
cd /d "%~dp0"
chcp 65001 >nul 2>&1
set "PYTHONUTF8=1"
title Discord Games

set "PYTHON_CMD=.venv\Scripts\python.exe"
if not exist "%PYTHON_CMD%" call :create_venv || goto :failed

"%PYTHON_CMD%" "discord_games.py"
set "EXIT_CODE=%ERRORLEVEL%"
pause
endlocal & exit /b %EXIT_CODE%

:create_venv
set "BOOTSTRAP_PY="
where py >nul 2>&1
if not errorlevel 1 set "BOOTSTRAP_PY=py -3"
if not defined BOOTSTRAP_PY (
    where python >nul 2>&1
    if not errorlevel 1 set "BOOTSTRAP_PY=python"
)
if not defined BOOTSTRAP_PY (
    echo [ERROR] Python 3 was not found.
    exit /b 1
)
echo [SETUP] Creating local .venv...
call %BOOTSTRAP_PY% -m venv .venv
exit /b %ERRORLEVEL%

:failed
echo [ERROR] Could not create .venv.
pause
exit /b 1
