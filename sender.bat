@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\whisperlink.exe" (
    echo Setting up virtual environment...
    python -m venv .venv
    .venv\Scripts\pip install -e .
)

echo.
echo === WhisperLink Sender ===
set /p KEY=Passphrase (leave blank for none): 

:menu
echo.
echo [1] Send message
echo [2] Send file
echo [3] Run calibration
echo [4] Exit
set /p CHOICE=Select: 

if "%CHOICE%"=="1" goto send_msg
if "%CHOICE%"=="2" goto send_file
if "%CHOICE%"=="3" goto calibrate
if "%CHOICE%"=="4" exit /b 0
goto menu

:send_msg
set /p MSG=Message: 
if "%KEY%"=="" (
    .venv\Scripts\whisperlink send "%MSG%"
) else (
    .venv\Scripts\whisperlink --key "%KEY%" send "%MSG%"
)
goto menu

:send_file
set /p FILEPATH=File path (drag and drop supported): 
set FILEPATH=%FILEPATH:"=%
if "%KEY%"=="" (
    .venv\Scripts\whisperlink send-file "%FILEPATH%"
) else (
    .venv\Scripts\whisperlink --key "%KEY%" send-file "%FILEPATH%"
)
goto menu

:calibrate
.venv\Scripts\whisperlink calibrate
goto menu
