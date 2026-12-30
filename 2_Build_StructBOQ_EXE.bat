@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ==============================================================
echo   สร้างไฟล์โปรแกรมสำเร็จรูป StructBOQ.exe (Standalone Windows)
echo ==============================================================
echo.

REM 1) Detect Python
set "PY_CMD="
where py >nul 2>nul && (py -3 --version >nul 2>nul && set "PY_CMD=py -3")
if not defined PY_CMD (
    where python >nul 2>nul && (python --version >nul 2>nul && set "PY_CMD=python")
)
if not defined PY_CMD (
    echo [ไม่พบ Python ในเครื่อง] กรุณาติดตั้ง Python 3.10+ จาก https://www.python.org/downloads/
    echo ** อย่าลืมติ๊กช่อง "Add python.exe to PATH" **
    pause
    exit /b 1
)

REM 2) Ensure .venv and dependencies (including PyInstaller)
if not exist ".venv\Scripts\python.exe" (
    echo [1/3] กำลังสร้างสภาพแวดล้อม .venv...
    %PY_CMD% -m venv .venv
    if errorlevel 1 (
        echo [ผิดพลาด] ไม่สามารถสร้าง .venv ได้
        pause
        exit /b 1
    )
)

if not exist ".venv\.deps_installed" (
    echo [2/3] กำลังติดตั้งไลบรารีทั้งหมด (รวม PyInstaller)...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ผิดพลาด] ติดตั้งไลบรารีไม่สำเร็จ
        pause
        exit /b 1
    )
    echo installed > ".venv\.deps_installed"
)

echo [3/3] กำลังแพ็คโปรแกรมเป็นไฟล์ StructBOQ.exe (ใช้เวลาประมาณ 1-2 นาที)...
".venv\Scripts\python.exe" scripts\build_exe.py
if errorlevel 1 (
    echo [ผิดพลาด] ไม่สามารถสร้างไฟล์ StructBOQ.exe ได้
    pause
    exit /b 1
)

if exist "dist\StructBOQ.exe" (
    copy /y "dist\StructBOQ.exe" "StructBOQ.exe" >nul
    echo.
    echo ==============================================================
    echo   สร้างเสร็จสมบูรณ์!
    echo   ไฟล์โปรแกรมอยู่ที่: %~dp0StructBOQ.exe
    echo   และในโฟลเดอร์:     %~dp0dist\StructBOQ.exe
    echo   (สามารถคัดลอกไฟล์ StructBOQ.exe ไปเปิดเครื่องอื่นได้ทันที)
    echo ==============================================================
    explorer /select,"%~dp0StructBOQ.exe"
)
pause
endlocal
