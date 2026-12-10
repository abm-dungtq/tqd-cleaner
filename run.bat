@echo off
title TQD-Cleaner - Trinh Don Rac Vibecoding An Toan
cd /d "%~dp0"

echo Dang khoi dong TQD-Cleaner...
if not exist webui\dist\index.html (pushd webui & call npm ci & call npm run build & popd)
python main.py

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [LOI] Khong the chay TQD-Cleaner truc tiep.
    echo Dang thu cai dat thu vien phu thuoc...
    python -m pip install -r requirements.txt
    python main.py
)
pause

