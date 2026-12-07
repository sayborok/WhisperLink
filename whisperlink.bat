@echo off
cd /d "%~dp0"

if not exist ".venv\Scripts\pythonw.exe" (
    echo Setting up WhisperLink virtual environment...
    python -m venv .venv
    .venv\Scripts\pip install -e .
)

start "" ".venv\Scripts\pythonw.exe" -m fantooth.gui
