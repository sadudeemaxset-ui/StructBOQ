"""Build a standalone Windows .exe (or macOS/Linux executable) using PyInstaller.

Usage:
    pip install -r requirements.txt
    python scripts/build_exe.py
"""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    entry = root / "run.py"

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--onefile",
        "--name",
        "StructBOQ",
        "--paths",
        str(root / "src"),
        "--collect-submodules",
        "structboq",
        "--hidden-import",
        "PySide6.QtPrintSupport",
        "--hidden-import",
        "ezdxf",
        "--hidden-import",
        "openpyxl",
        "--hidden-import",
        "fitz",
        str(entry),
    ]
    print("Running:", " ".join(cmd))
    code = subprocess.call(cmd, cwd=str(root))
    if code == 0:
        out_exe = root / "dist" / ("StructBOQ.exe" if sys.platform == "win32" else "StructBOQ")
        print(f"\n[OK] Build complete: {out_exe}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
