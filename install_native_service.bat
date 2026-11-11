@echo off
setlocal EnableExtensions
cd /d "%~dp0"
net session >nul 2>&1
if errorlevel 1 (
    echo Run this installer as Administrator.
    exit /b 1
)
if not exist "main.py" (
    echo Extract the package into your existing export folder, next to main.py.
    exit /b 1
)
"StandartExportService.exe" --self-test
if errorlevel 1 (
    echo Enable .NET Framework 3.5.1 in Windows Features, then try again.
    exit /b 1
)
set "EXPORT_PYTHON=%~1"
if not defined EXPORT_PYTHON (
    for /f "delims=" %%P in ('python -c "import sys; print(sys.executable)" 2^>nul') do set "EXPORT_PYTHON=%%P"
)
if not defined EXPORT_PYTHON (
    echo Python was not found in PATH. Run: install_native_service.bat "C:\path\python.exe"
    exit /b 1
)
"%EXPORT_PYTHON%" -c "import sys; assert sys.version_info[:2] == (3,8), 'This package uses your existing Python 3.8'; print(sys.version)"
if errorlevel 1 exit /b 1
"StandartExportService.exe" --set-python "%EXPORT_PYTHON%"
if errorlevel 1 exit /b 1
"StandartExportService.exe" --check
if errorlevel 1 exit /b 1
sc query StandartExportScript >nul 2>&1
if errorlevel 1 goto create
sc stop StandartExportScript >nul 2>&1
for /l %%N in (1,1,60) do (
    sc query StandartExportScript | find "STOPPED" >nul
    if not errorlevel 1 goto update
    ping 127.0.0.1 -n 2 >nul
)
echo Existing service did not stop. Registration was not changed.
exit /b 1
:update
sc config StandartExportScript binPath= "\"%~dp0StandartExportService.exe\"" start= auto
if errorlevel 1 exit /b 1
goto start
:create
sc create StandartExportScript binPath= "\"%~dp0StandartExportService.exe\"" start= auto DisplayName= "Standart Export Script"
if errorlevel 1 exit /b 1
:start
sc description StandartExportScript "Export scheduler for legacy Windows; native .NET 3.5 service."
sc failure StandartExportScript reset= 86400 actions= restart/60000/restart/60000/restart/60000
sc start StandartExportScript
exit /b %errorlevel%
