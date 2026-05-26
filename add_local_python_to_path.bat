@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "LOCAL_PYTHON_DIR=%~dp0python"
set "LOCAL_PYTHON_SCRIPTS=%~dp0python\Scripts"

if not exist "%LOCAL_PYTHON_DIR%" (
    echo Local Python folder not found: "%LOCAL_PYTHON_DIR%"
    echo Run prepare_local_python.bat first, or put portable Python into .\python.
    endlocal
    exit /b 1
)

setx PATH "%PATH%;%LOCAL_PYTHON_DIR%;%LOCAL_PYTHON_SCRIPTS%" /M
if errorlevel 1 goto error

echo Local Python paths were added to system PATH.
echo Restart command prompts to see the updated PATH.
endlocal
exit /b 0

:error
echo.
echo Failed to update system PATH. Run this file as Administrator.
endlocal
exit /b 1
