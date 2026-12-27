@echo off
setlocal
cd /d "%~dp0"
echo === Building Slide Dictionary Windows EXE ===

where python >nul 2>nul
if errorlevel 1 (
    set PY=py
) else (
    set PY=python
)

if exist "%~dp0.venv\Scripts\python.exe" (
    set PY="%~dp0.venv\Scripts\python.exe"
)

echo [1/3] Checking PyInstaller...
%PY% -m PyInstaller --version >nul 2>nul
if errorlevel 1 (
    echo Installing PyInstaller...
    %PY% -m pip install --upgrade pyinstaller
    if errorlevel 1 goto :fail
)

echo [2/3] Building dist\SlideDictionary\SlideDictionary.exe (with logo.ico)...
%PY% -m PyInstaller --noconfirm --clean SlideDictionary.spec
if errorlevel 1 goto :fail

echo [3/3] Checking Inno Setup for single SlideDictionary-Setup.exe...
set ISCC=
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe

if defined ISCC (
    echo Compiling single installer: dist\SlideDictionary-Setup.exe ...
    "%ISCC%" installer.iss
    if errorlevel 1 goto :fail
    echo.
    echo [DONE] Single installer ready: dist\SlideDictionary-Setup.exe
) else (
    echo.
    echo [DONE] Portable app ready: dist\SlideDictionary\SlideDictionary.exe
    echo Tip: Install free "Inno Setup 6" (jrsoftware.org) and re-run build_exe.bat
    echo to get a single SlideDictionary-Setup.exe installer.
)
pause
exit /b 0

:fail
echo.
echo [ERROR] Build failed. See messages above.
pause
exit /b 1
