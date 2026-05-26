@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "APP_DIR=%~dp0"
set "SOURCE_PYTHON=%~1"

if exist "%APP_DIR%python\python.exe" (
    echo Local portable Python already exists: "%APP_DIR%python\python.exe"
    endlocal
    exit /b 0
)

if exist "%APP_DIR%python\Scripts\python.exe" (
    echo Local venv Python already exists: "%APP_DIR%python\Scripts\python.exe"
    endlocal
    exit /b 0
)

if "%SOURCE_PYTHON%"=="" (
    set "SOURCE_PYTHON=python"
)

echo Creating local Python environment in "%APP_DIR%python"
echo Source Python: %SOURCE_PYTHON%

"%SOURCE_PYTHON%" -m venv "%APP_DIR%python"
if errorlevel 1 goto error

call "%APP_DIR%service\select_python.bat"
if errorlevel 1 goto error

call "%APP_DIR%service\select_requirements.bat"
if errorlevel 1 goto error

echo Using requirements: %REQ_FILE%
"%PYTHON_CMD%" -m pip install --upgrade pip
if errorlevel 1 goto error

"%PYTHON_CMD%" -m pip install -r "%REQ_FILE%"
if errorlevel 1 goto error

echo Local Python is ready: "%PYTHON_CMD%"
endlocal
exit /b 0

:error
echo.
echo Local Python preparation failed. See messages above.
endlocal
exit /b 1
