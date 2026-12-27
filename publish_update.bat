@echo off
setlocal
cd /d "%~dp0"
set /p MSG="Describe this update (or press Enter): "
if "%MSG%"=="" set MSG=Slide Dictionary update
where python >nul 2>nul
if errorlevel 1 (
    py "%~dp0publish_update.py" "%MSG%"
) else (
    python "%~dp0publish_update.py" "%MSG%"
)
pause
