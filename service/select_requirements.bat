@echo off
set "REQ_FILE=%APP_DIR%requre.txt"

"%PYTHON_CMD%" -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 8) else 1)"
if not errorlevel 1 (
    set "REQ_FILE=%APP_DIR%requre_py38_win7.txt"
)

exit /b 0
