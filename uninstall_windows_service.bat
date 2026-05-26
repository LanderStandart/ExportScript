@echo off
setlocal
cd /d "%~dp0"

set "APP_DIR=%~dp0"
call "%APP_DIR%service\select_python.bat"

"%PYTHON_CMD%" "%APP_DIR%service\windows_service.py" stop
"%PYTHON_CMD%" "%APP_DIR%service\windows_service.py" remove

endlocal
