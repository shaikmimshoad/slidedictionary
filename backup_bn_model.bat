@echo off
cd /d "%~dp0"
if exist "%~dp0.venv\Scripts\python.exe" (
    "%~dp0.venv\Scripts\python.exe" "%~dp0backup_bn_model.py"
) else (
    where python >nul 2>nul
    if errorlevel 1 (
        py "%~dp0backup_bn_model.py"
    ) else (
        python "%~dp0backup_bn_model.py"
    )
)
pause
