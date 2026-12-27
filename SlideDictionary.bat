@echo off
set PYTHONIOENCODING=utf-8
set QTWEBENGINE_DISABLE_SANDBOX=1
cd /d "%~dp0"
if exist "%~dp0.venv\Scripts\python.exe" (
    "%~dp0.venv\Scripts\python.exe" "%~dp0app.py" %*
) else if exist "%~dp0translation_engine\.venv\Scripts\python.exe" (
    "%~dp0translation_engine\.venv\Scripts\python.exe" "%~dp0app.py" %*
) else (
    where python >nul 2>nul
    if errorlevel 1 (
        py "%~dp0app.py" %*
    ) else (
        python "%~dp0app.py" %*
    )
)
if errorlevel 1 pause
