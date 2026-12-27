@echo off
REM Sanal ortami kurar ve bagimliliklari yukler.
cd /d "%~dp0"
if not exist .venv (
    python -m venv .venv || goto :hata
)
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -r requirements.txt || goto :hata
echo.
echo Kurulum tamamlandi. Sunucuyu baslatmak icin: calistir.bat
goto :eof
:hata
echo Kurulum basarisiz oldu. Python 3 kurulu ve PATH icinde mi?
exit /b 1
