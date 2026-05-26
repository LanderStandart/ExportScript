@echo off
set "PYTHON_CMD="

if exist "%APP_DIR%python\python.exe" (
    set "PYTHON_CMD=%APP_DIR%python\python.exe"
    exit /b 0
)

if exist "%APP_DIR%python\Scripts\python.exe" (
    set "PYTHON_CMD=%APP_DIR%python\Scripts\python.exe"
    exit /b 0
)

if exist "%APP_DIR%venv\Scripts\python.exe" (
    set "PYTHON_CMD=%APP_DIR%venv\Scripts\python.exe"
    exit /b 0
)

set "PYTHON_CMD=python"
exit /b 0
