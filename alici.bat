@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\fantooth.exe" (
    echo Ilk kurulum yapiliyor...
    python -m venv .venv
    .venv\Scripts\pip install -e .
)

echo.
echo === FanTooth Alici ===
set /p KEY=Sifre (bos birakilabilir): 

if "%KEY%"=="" (
    .venv\Scripts\fantooth listen --out-dir received
) else (
    .venv\Scripts\fantooth --key "%KEY%" listen --out-dir received
)

pause
