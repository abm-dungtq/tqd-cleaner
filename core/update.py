"""Release updater via GitHub Releases with architecture-aware asset matching."""

import atexit
import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
from typing import Any, Dict, List, Optional

VERSION = "1.0.0"
REPO = os.environ.get("TQD_CLEANER_UPDATE_REPO", "abm-dungtq/tqd-cleaner")
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
CURL = ["curl", "-fsSL", "-A", "TQD-Cleaner"]


def _ver(s: str) -> tuple:
    return tuple(int(x) for x in s.lstrip("v").split(".") if x.isdigit())


def _pick_asset(
    assets: List[Dict[str, Any]],
    plat: str = sys.platform,
    machine: str = platform.machine(),
) -> Optional[Dict[str, Any]]:
    """Select the matching Windows installer or macOS DMG for the host CPU arch."""
    if plat == "win32":
        return next((a for a in assets if str(a.get("name", "")).lower().endswith(".exe")), None)
    dmgs = [a for a in assets if str(a.get("name", "")).lower().endswith(".dmg")]
    if not dmgs:
        return None
    arch_raw = (machine or "").lower()
    arch_tag = "arm64" if ("arm" in arch_raw or "aarch64" in arch_raw) else "x64"
    preferred = next((a for a in dmgs if arch_tag in str(a.get("name", "")).lower()), None)
    return preferred or dmgs[0]


def latest(current: str = VERSION) -> Optional[dict]:
    if not REPO:
        return None
    try:
        r = json.loads(subprocess.run(
            CURL + [f"https://api.github.com/repos/{REPO}/releases/latest"],
            capture_output=True, check=True, timeout=20, creationflags=NO_WINDOW,
        ).stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    asset = _pick_asset(r.get("assets", []))
    if not asset or _ver(r.get("tag_name", "")) <= _ver(current):
        return None
    return {
        "version": r["tag_name"].lstrip("v"),
        "name": asset["name"],
        "url": asset["browser_download_url"],
        "size": asset["size"],
        "digest": asset.get("digest") or "",
    }


def download(u: dict, progress=lambda r: None) -> str:
    name = os.path.basename(u["name"])
    if not name:
        raise OSError("Tên file tải về không hợp lệ.")
    dest = os.path.join(tempfile.gettempdir(), name)
    p = subprocess.Popen(CURL + ["-o", dest, u["url"]], creationflags=NO_WINDOW)
    while p.poll() is None:
        time.sleep(0.3)
        if os.path.exists(dest):
            progress(min(os.path.getsize(dest) / u["size"], 1))
    if p.returncode or not os.path.exists(dest) or os.path.getsize(dest) != u["size"]:
        raise OSError("Tải bản mới bị lỗi, thử lại sau.")
    if u["digest"].startswith("sha256:"):
        with open(dest, "rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != u["digest"][7:]:
                raise OSError("File tải về không khớp mã kiểm tra.")
    return dest


def install_on_exit(path: str):
    if sys.platform == "win32":
        atexit.register(lambda: (time.sleep(1.5), os.startfile(path, arguments="/SILENT /SUPPRESSMSGBOXES /NORESTART /SP-")))
    else:
        atexit.register(subprocess.Popen, ["open", path])


if __name__ == "__main__":
    assert _ver("v2.10.0") > _ver("2.9.9") > _ver("2.0") and _ver("v2.1.0") == (2, 1, 0)
    sample = [
        {"name": "TQD-Cleaner-Setup.exe"},
        {"name": "TQD-Cleaner-macOS-arm64.dmg"},
        {"name": "TQD-Cleaner-macOS-x64.dmg"},
    ]
    assert _pick_asset(sample, "darwin", "arm64")["name"] == "TQD-Cleaner-macOS-arm64.dmg"
    assert _pick_asset(sample, "darwin", "x86_64")["name"] == "TQD-Cleaner-macOS-x64.dmg"
    assert _pick_asset(sample, "win32", "AMD64")["name"] == "TQD-Cleaner-Setup.exe"
    u = latest("0.0.1")
    print("selfcheck update: ok", u and u["version"])
