@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\fantooth.exe" (
    echo Ilk kurulum yapiliyor...
    python -m venv .venv
    .venv\Scripts\pip install -e .
)

echo.
echo === FanTooth Gonderici ===
set /p KEY=Sifre (bos birakilabilir): 

:menu
echo.
echo [1] Mesaj gonder
echo [2] Dosya gonder
echo [3] Frekans kalibrasyonu
echo [4] Cikis
set /p CHOICE=Secim: 

if "%CHOICE%"=="1" goto send_msg
if "%CHOICE%"=="2" goto send_file
if "%CHOICE%"=="3" goto calibrate
if "%CHOICE%"=="4" exit /b 0
goto menu

:send_msg
set /p MSG=Mesaj: 
if "%KEY%"=="" (
    .venv\Scripts\fantooth send "%MSG%"
) else (
    .venv\Scripts\fantooth --key "%KEY%" send "%MSG%"
)
goto menu

:send_file
set /p FILEPATH=Dosya yolu (surukleyip birakabilirsin): 
set FILEPATH=%FILEPATH:"=%
if "%KEY%"=="" (
    .venv\Scripts\fantooth send-file "%FILEPATH%"
) else (
    .venv\Scripts\fantooth --key "%KEY%" send-file "%FILEPATH%"
)
goto menu

:calibrate
.venv\Scripts\fantooth calibrate
goto menu
