@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ==============================================================
echo   StructBOQ - โปรแกรมถอดแบบโครงสร้างและประมาณราคา BOQ (Windows)
echo ==============================================================
echo.

REM 1) Detect Python 3.10+
set "PY_CMD="
where py >nul 2>nul && (py -3 --version >nul 2>nul && set "PY_CMD=py -3")
if not defined PY_CMD (
    where python >nul 2>nul && (python --version >nul 2>nul && set "PY_CMD=python")
)
if not defined PY_CMD (
    echo [ไม่พบ Python ในเครื่อง]
    echo กรุณาติดตั้ง Python 3.10 หรือใหม่กว่า จาก:
    echo   https://www.python.org/downloads/
    echo ** สำคัญ: ตอนติดตั้งให้ติ๊กช่อง "Add python.exe to PATH" ด้วย **
    echo.
    set /p OPEN_URL="กด Y แล้ว Enter เพื่อเปิดหน้าดาวน์โหลด Python (หรือกด Enter เพื่อปิด): "
    if /i "%OPEN_URL%"=="Y" start "" "https://www.python.org/downloads/"
    pause
    exit /b 1
)

REM 2) Create virtual environment if missing
if not exist ".venv\Scripts\python.exe" (
    echo [1/2] กำลังสร้างสภาพแวดล้อม .venv (ทำเฉพาะครั้งแรก)...
    %PY_CMD% -m venv .venv
    if errorlevel 1 (
        echo [ผิดพลาด] ไม่สามารถสร้าง .venv ได้
        pause
        exit /b 1
    )
)

REM 3) Install dependencies once
if not exist ".venv\.deps_installed" (
    echo [2/2] กำลังติดตั้งไลบรารีที่จำเป็น (PySide6, PyMuPDF, ezdxf, openpyxl)...
    echo       โปรดรอสักครู่ (ใช้เวลาประมาณ 1-3 นาทีในครั้งแรก)
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ผิดพลาด] ติดตั้งไลบรารีไม่สำเร็จ กรุณาตรวจสอบการเชื่อมต่ออินเทอร์เน็ตแล้วลองใหม่
        pause
        exit /b 1
    )
    echo installed > ".venv\.deps_installed"
)

echo.
echo กำลังเปิดโปรแกรม StructBOQ...
".venv\Scripts\python.exe" run.py
if errorlevel 1 (
    echo.
    echo [แจ้งเตือน] โปรแกรมปิดตัวพร้อมข้อผิดพลาด กรุณาดูข้อความด้านบน
    pause
)
endlocal
