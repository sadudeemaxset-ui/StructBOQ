"""Convenience launcher: run `python run.py` from the project root."""

from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from structboq.main import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
