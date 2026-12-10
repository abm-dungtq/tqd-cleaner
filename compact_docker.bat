@echo off
setlocal enabledelayedexpansion
title Thu nho file ao Docker (docker_data.vhdx)

:: Kiem tra quyen Administrator. Neu chua co, tu dong mo lai voi quyen Admin.
net session >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [THONG BAO] Dang yeu cau quyen Administrator de thu nho file VHDX...
    powershell -Command "Start-Process '%~f0' -Verb RunAs"
    exit /b
)

cd /d "%~dp0"
echo ==================================================================
echo   THU NHO & COMPACT FILE AO DOCKER (WSL2 VHDX)
echo ==================================================================
echo.

set "VHDX_PATH=%LOCALAPPDATA%\Docker\wsl\disk\docker_data.vhdx"

if not exist "!VHDX_PATH!" (
    echo [LOI] Khong tim thay file: !VHDX_PATH!
    pause
    exit /b
)

:: Lay dung luong truoc khi compact
for %%I in ("!VHDX_PATH!") do set "BEFORE_BYTES=%%~zI"
set /a BEFORE_GB=!BEFORE_BYTES! / 1073741824

echo 1. Dung luong file ao hien tai: !BEFORE_GB! GB
echo.

echo 2. Dang tat hoan toan Docker Desktop de giai phong khoa file vhdx...
taskkill /F /IM "Docker Desktop.exe" >nul 2>&1
taskkill /F /IM "com.docker.backend.exe" >nul 2>&1
taskkill /F /IM "com.docker.build.exe" >nul 2>&1
taskkill /F /IM "docker-agent.exe" >nul 2>&1
wsl --shutdown >nul 2>&1
timeout /t 3 /nobreak >nul

echo 3. Dang thuc hien compact diskpart (Co the mat 1-3 phut tuy dung luong)...
set "DISKPART_SCRIPT=%TEMP%\compact_docker_%RANDOM%.txt"
(
    echo select vdisk file="!VHDX_PATH!"
    echo attach vdisk readonly
    echo compact vdisk
    echo detach vdisk
) > "!DISKPART_SCRIPT!"

diskpart /s "!DISKPART_SCRIPT!"
del /f /q "!DISKPART_SCRIPT!" >nul 2>&1

echo.
echo 4. Dang khoi dong lai Docker Desktop...
if exist "C:\Program Files\Docker\Docker\Docker Desktop.exe" (
    start "" "C:\Program Files\Docker\Docker\Docker Desktop.exe"
)

:: Lay dung luong sau khi compact
for %%I in ("!VHDX_PATH!") do set "AFTER_BYTES=%%~zI"
set /a AFTER_GB=!AFTER_BYTES! / 1073741824
set /a SAVED_GB=!BEFORE_GB! - !AFTER_GB!

echo.
echo ==================================================================
echo [THANH CONG] HOAN TAT THU NHO FILE AO DOCKER!
echo Dung luong truoc khi compact: !BEFORE_GB! GB
echo Dung luong sau khi compact  : !AFTER_GB! GB
echo Dung luong o C vua lay lai  : !SAVED_GB! GB
echo ==================================================================
echo.
pause
