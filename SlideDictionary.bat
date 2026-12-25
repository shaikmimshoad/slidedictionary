@echo off
set PYTHONIOENCODING=utf-8
set QTWEBENGINE_DISABLE_SANDBOX=1
cd /d "%~dp0"
python "%~dp0app.py" %*
