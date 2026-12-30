"""In-app Auto-Updater for StructBOQ (Windows .exe in-place self-update without reinstalling).

Supports:
1. GitHub Releases API (`https://api.github.com/repos/<owner>/<repo>/releases/latest`)
   - Works automatically with zero login on Public repositories.
   - Also supports an optional Personal Access Token for Private repositories.
2. Direct custom JSON manifest URL (`{"version": "1.1.0", "download_url": "...", "notes": "..."}`).
3. Safe Windows `.exe` self-replacement:
   - Downloads the new executable to a temporary file and verifies its Windows PE header (`MZ`).
   - Writes a transient `.bat` helper script that waits for the current PID to close, backs up
     the old `.exe`, moves the new `.exe` into place, relaunches the updated app, and cleans up.
   - Preserves all `.stq` project files and user settings untouched.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from typing import Callable, Optional, Tuple
import urllib.error
import urllib.request

from .. import __version__

DEFAULT_GITHUB_REPO = "sadudeemaxset-ui/StructBOQ"
DEFAULT_ASSET_NAME = "StructBOQ.exe"


@dataclass
class UpdaterConfig:
    """Persistent updater settings stored outside the executable so updates never wipe them."""

    github_repo: str = DEFAULT_GITHUB_REPO
    custom_manifest_url: str = ""
    github_token: str = ""
    auto_check_on_startup: bool = True


@dataclass
class UpdateInfo:
    """Parsed version and download metadata returned by check_for_update()."""

    current_version: str
    latest_version: str
    has_update: bool
    download_url: str = ""
    asset_name: str = DEFAULT_ASSET_NAME
    asset_size_bytes: int = 0
    release_notes: str = ""
    html_url: str = ""
    published_at: str = ""


def get_config_path() -> Path:
    """Return path to updater config JSON in the user's home directory."""
    cfg_dir = Path.home() / ".structboq"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    return cfg_dir / "updater_config.json"


def load_updater_config(path: Optional[Path] = None) -> UpdaterConfig:
    cfg_path = path or get_config_path()
    if not cfg_path.exists():
        return UpdaterConfig()
    try:
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
        return UpdaterConfig(
            github_repo=str(raw.get("github_repo", DEFAULT_GITHUB_REPO)).strip() or DEFAULT_GITHUB_REPO,
            custom_manifest_url=str(raw.get("custom_manifest_url", "")).strip(),
            github_token=str(raw.get("github_token", "")).strip(),
            auto_check_on_startup=bool(raw.get("auto_check_on_startup", True)),
        )
    except Exception:
        return UpdaterConfig()


def save_updater_config(config: UpdaterConfig, path: Optional[Path] = None) -> Path:
    cfg_path = path or get_config_path()
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(
        json.dumps(asdict(config), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return cfg_path


def parse_version(version_str: str) -> Tuple[int, ...]:
    """Parse semantic version strings like 'v1.2.3', '1.2.3-beta', or '2.0' into integer tuples."""
    cleaned = (version_str or "").strip().lstrip("vV")
    nums = re.findall(r"\d+", cleaned.split("-")[0])
    if not nums:
        return (0,)
    return tuple(int(n) for n in nums)


def is_newer_version(latest: str, current: str) -> bool:
    """Return True if `latest` is strictly greater than `current`."""
    a = parse_version(latest)
    b = parse_version(current)
    max_len = max(len(a), len(b))
    a_pad = a + (0,) * (max_len - len(a))
    b_pad = b + (0,) * (max_len - len(b))
    return a_pad > b_pad


def parse_github_release_payload(
    data: dict,
    current_version: str = __version__,
    preferred_asset: str = DEFAULT_ASSET_NAME,
) -> UpdateInfo:
    """Convert GitHub Releases API JSON response into UpdateInfo."""
    tag = str(data.get("tag_name") or data.get("name") or "").strip()
    latest = tag.lstrip("vV") or current_version
    notes = str(data.get("body") or "").strip()
    html_url = str(data.get("html_url") or "").strip()
    published_at = str(data.get("published_at") or "").strip()

    download_url = ""
    asset_name = preferred_asset
    asset_size = 0
    assets = data.get("assets") or []
    # Prefer exact match (StructBOQ.exe), otherwise any .exe asset
    for a in assets:
        name = str(a.get("name") or "")
        if name.lower() == preferred_asset.lower():
            download_url = str(a.get("browser_download_url") or "")
            asset_name = name
            asset_size = int(a.get("size") or 0)
            break
    if not download_url:
        for a in assets:
            name = str(a.get("name") or "")
            if name.lower().endswith(".exe"):
                download_url = str(a.get("browser_download_url") or "")
                asset_name = name
                asset_size = int(a.get("size") or 0)
                break

    return UpdateInfo(
        current_version=current_version,
        latest_version=latest,
        has_update=is_newer_version(latest, current_version),
        download_url=download_url,
        asset_name=asset_name,
        asset_size_bytes=asset_size,
        release_notes=notes,
        html_url=html_url,
        published_at=published_at,
    )


def parse_manifest_payload(data: dict, current_version: str = __version__) -> UpdateInfo:
    """Convert a direct JSON manifest response into UpdateInfo."""
    latest = str(data.get("version") or current_version).strip().lstrip("vV")
    return UpdateInfo(
        current_version=current_version,
        latest_version=latest,
        has_update=is_newer_version(latest, current_version),
        download_url=str(data.get("download_url") or "").strip(),
        asset_name=str(data.get("asset_name") or DEFAULT_ASSET_NAME).strip(),
        asset_size_bytes=int(data.get("size_bytes") or 0),
        release_notes=str(data.get("notes") or data.get("release_notes") or "").strip(),
        html_url=str(data.get("html_url") or data.get("download_url") or "").strip(),
        published_at=str(data.get("published_at") or "").strip(),
    )


def check_for_update(
    current_version: str = __version__,
    config: Optional[UpdaterConfig] = None,
    timeout: float = 10.0,
) -> UpdateInfo:
    """Query GitHub Releases (or custom manifest URL) for the latest StructBOQ version."""
    cfg = config or load_updater_config()
    headers = {
        "User-Agent": f"StructBOQ/{current_version}",
        "Accept": "application/vnd.github+json",
    }
    if cfg.github_token:
        headers["Authorization"] = f"Bearer {cfg.github_token}"

    if cfg.custom_manifest_url:
        req = urllib.request.Request(cfg.custom_manifest_url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        return parse_manifest_payload(payload, current_version=current_version)

    repo = cfg.github_repo.strip().strip("/")
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise RuntimeError(
                f"ไม่พบ Release ของ {repo} (หากเป็น Repository ส่วนตัว กรุณาใส่ GitHub Token หรือตั้งเป็น Public)"
            ) from exc
        raise RuntimeError(f"ไม่สามารถตรวจสอบอัปเดตได้ (HTTP {exc.code})") from exc
    return parse_github_release_payload(payload, current_version=current_version)


def download_update_file(
    url: str,
    dest_path: Path,
    progress_cb: Optional[Callable[[int, int], None]] = None,
    token: str = "",
    verify_pe_exe: bool = True,
    timeout: float = 60.0,
) -> Path:
    """Download the updated executable with progress callback and basic PE header validation."""
    if not url:
        raise ValueError("ไม่มีลิงก์สำหรับดาวน์โหลดไฟล์อัปเดต")
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    headers = {"User-Agent": f"StructBOQ/{__version__}"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(url, headers=headers)
    tmp_part = dest_path.with_suffix(dest_path.suffix + ".part")
    downloaded = 0

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            with open(tmp_part, "wb") as fp:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    fp.write(chunk)
                    downloaded += len(chunk)
                    if progress_cb:
                        progress_cb(downloaded, total)

        if downloaded < 1024:
            raise RuntimeError("ไฟล์อัปเดตที่ดาวน์โหลดมีขนาดเล็กผิดปกติ ยกเลิกการติดตั้งเพื่อความปลอดภัย")

        if verify_pe_exe and dest_path.suffix.lower() == ".exe":
            with open(tmp_part, "rb") as fp:
                magic = fp.read(2)
            if magic != b"MZ":
                raise RuntimeError("ไฟล์ที่ดาวน์โหลดไม่ใช่ไฟล์โปรแกรม Windows (.exe) ที่ถูกต้อง")

        tmp_part.replace(dest_path)
        return dest_path
    except Exception:
        if tmp_part.exists():
            try:
                tmp_part.unlink()
            except OSError:
                pass
        raise


def is_frozen_windows_exe() -> bool:
    """Return True when running as a PyInstaller-packaged Windows .exe."""
    return bool(getattr(sys, "frozen", False)) and sys.platform == "win32"


def create_windows_swap_script(
    current_exe: Path,
    new_exe: Path,
    pid: int,
    script_dir: Optional[Path] = None,
) -> Path:
    """Generate a transient Windows .bat helper that swaps the running .exe and relaunches it."""
    target_dir = script_dir or Path(tempfile.gettempdir())
    target_dir.mkdir(parents=True, exist_ok=True)
    script_path = target_dir / "structboq_apply_update.bat"

    cur = str(current_exe)
    new = str(new_exe)
    bak = f"{cur}.bak"

    lines = [
        "@echo off",
        "setlocal",
        f'set "PID={pid}"',
        f'set "CUR_EXE={cur}"',
        f'set "NEW_EXE={new}"',
        f'set "BAK_EXE={bak}"',
        "",
        "REM Wait up to 20 seconds for current StructBOQ.exe process to exit",
        "set /a TRIES=0",
        ":wait_loop",
        'tasklist /FI "PID eq %PID%" 2>nul | find /I "%PID%" >nul',
        "if errorlevel 1 goto do_swap",
        "set /a TRIES+=1",
        "if %TRIES% GEQ 20 goto do_swap",
        "timeout /t 1 /nobreak >nul",
        "goto wait_loop",
        "",
        ":do_swap",
        "timeout /t 1 /nobreak >nul",
        'if exist "%BAK_EXE%" del /f /q "%BAK_EXE%" >nul 2>nul',
        'move /y "%CUR_EXE%" "%BAK_EXE%" >nul 2>nul',
        'move /y "%NEW_EXE%" "%CUR_EXE%" >nul 2>nul',
        'if not exist "%CUR_EXE%" (',
        '  if exist "%BAK_EXE%" move /y "%BAK_EXE%" "%CUR_EXE%" >nul 2>nul',
        ")",
        'start "" "%CUR_EXE%"',
        'del /f /q "%~f0" >nul 2>nul',
        "endlocal",
    ]
    script_path.write_bytes(("\r\n".join(lines) + "\r\n").encode("utf-8"))
    return script_path


def launch_windows_self_update(new_exe: Path) -> Path:
    """Launch the background swap helper so the caller can immediately exit QApplication."""
    current_exe = Path(sys.executable).resolve()
    script = create_windows_swap_script(current_exe, new_exe.resolve(), os.getpid())
    creationflags = 0
    if sys.platform == "win32":
        creationflags = (
            getattr(subprocess, "CREATE_NO_WINDOW", 0)
            | getattr(subprocess, "DETACHED_PROCESS", 0)
        )
    subprocess.Popen(
        ["cmd.exe", "/c", str(script)],
        close_fds=True,
        creationflags=creationflags,
    )
    return script
