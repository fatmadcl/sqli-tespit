@echo off
REM Arka uc servisini ve web arayuzunu baslatir: http://127.0.0.1:8000
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
    echo Once kurulum.bat calistirin.
    exit /b 1
)
if not exist models\metrics.json (
    echo Modeller bulunamadi, veri indirilip modeller egitiliyor...
    .venv\Scripts\python scripts\download_data.py || exit /b 1
    .venv\Scripts\python scripts\prepare_data.py || exit /b 1
    .venv\Scripts\python scripts\train_models.py || exit /b 1
)
echo Tarayicida acin: http://127.0.0.1:8000   (durdurmak icin Ctrl+C)
start "" http://127.0.0.1:8000
.venv\Scripts\python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
