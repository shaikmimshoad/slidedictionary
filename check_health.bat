@echo off
cd /d "%~dp0"
if exist "%~dp0.venv\Scripts\python.exe" (
    "%~dp0.venv\Scripts\python.exe" "%~dp0verify_setup.py"
) else (
    where python >nul 2>nul
    if errorlevel 1 (
        py "%~dp0verify_setup.py"
    ) else (
        python "%~dp0verify_setup.py"
    )
)
pause
