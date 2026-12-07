@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\whisperlink.exe" (
    echo Setting up virtual environment...
    python -m venv .venv
    .venv\Scripts\pip install -e .
)

echo.
echo === WhisperLink Receiver ===
set /p KEY=Passphrase (leave blank for none): 

if "%KEY%"=="" (
    .venv\Scripts\whisperlink listen --out-dir received
) else (
    .venv\Scripts\whisperlink --key "%KEY%" listen --out-dir received
)

pause
