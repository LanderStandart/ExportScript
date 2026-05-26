@echo off
setlocal
cd /d "%~dp0"

set "APP_DIR=%~dp0"
call "%APP_DIR%service\select_python.bat"

"%PYTHON_CMD%" "%APP_DIR%service\windows_service.py" restart
if errorlevel 1 goto error

endlocal
exit /b 0

:error
echo.
echo Service restart failed. See messages above.
endlocal
exit /b 1
