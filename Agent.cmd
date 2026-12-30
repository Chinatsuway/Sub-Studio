@echo off
setlocal DisableDelayedExpansion
if exist "%~dp0app\agent.py" (
    "%~dp0app\runtime\python.exe" -E -s -B -X utf8 "%~dp0app\agent.py" %*
    exit /b
)
set "UV_PROJECT_ENVIRONMENT=%LOCALAPPDATA%\SubStudio\runtime"
uv run --frozen --project "%~dp0." python -E -s -B -X utf8 "%~dp0agent.py" %*
exit /b %errorlevel%
