@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "APP_DIR=%~dp0"
set "PYTHON_VERSION=3.11.9"
set "PYTHON_INSTALLER=python-%PYTHON_VERSION%-amd64.exe"
set "PYTHON_URL=https://www.python.org/ftp/python/%PYTHON_VERSION%/%PYTHON_INSTALLER%"
set "DOWNLOAD_DIR=%APP_DIR%temp"
set "INSTALLER_PATH=%DOWNLOAD_DIR%\%PYTHON_INSTALLER%"
set "TARGET_DIR=%APP_DIR%python"

if not exist "%TARGET_DIR%\python.exe" (
    echo Local Python not found. Installing Python %PYTHON_VERSION% into "%TARGET_DIR%"
    if not exist "%DOWNLOAD_DIR%" mkdir "%DOWNLOAD_DIR%"

    if not exist "%INSTALLER_PATH%" (
        echo Downloading Python %PYTHON_VERSION%...
        powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-WebRequest -Uri '%PYTHON_URL%' -OutFile '%INSTALLER_PATH%'"
        if errorlevel 1 goto error
    )

    "%INSTALLER_PATH%" /quiet InstallAllUsers=0 TargetDir="%TARGET_DIR%" Include_pip=1 Include_launcher=0 PrependPath=0 Shortcuts=0
    if errorlevel 1 goto error
)

call "%APP_DIR%service\select_python.bat"
if errorlevel 1 goto error

echo Service settings are read from "%APP_DIR%config.ini"
echo Using Python: "%PYTHON_CMD%"
echo.

"%PYTHON_CMD%" -c "import sys; print('Python executable:', sys.executable); print('Python version:', sys.version)"
if errorlevel 1 goto error

call "%APP_DIR%service\select_requirements.bat"
if errorlevel 1 goto error

echo Using requirements: %REQ_FILE%
set PYTHONNOUSERSITE=1

"%PYTHON_CMD%" -s -m pip install --upgrade pip
if errorlevel 1 goto error

"%PYTHON_CMD%" -s -m pip install --no-user -r "%REQ_FILE%"
if errorlevel 1 goto error

"%PYTHON_CMD%" -s -c "import fdb, dbf, tqdm, requests, paramiko, pytz, charset_normalizer, dotenv, win32service; print('Dependencies OK')"
if errorlevel 1 goto error

"%PYTHON_CMD%" -s -c "import pathlib, subprocess, sys; p=pathlib.Path(sys.prefix)/'Scripts'/'pywin32_postinstall.py'; subprocess.check_call([sys.executable, str(p), '-install']) if p.exists() else None"

"%PYTHON_CMD%" "%APP_DIR%service\windows_service.py" --startup auto install
if errorlevel 1 goto error

"%PYTHON_CMD%" "%APP_DIR%service\windows_service.py" start
if errorlevel 1 goto error

endlocal
exit /b 0

:error
echo.
echo Service install failed. See messages above.
endlocal
exit /b 1
