"""Xcode DerivedData theo dự án, Docker Compose mồ côi & package stores (pnpm/uv/bun)."""

import json
import os
import plistlib
import shutil
import subprocess
import time
from typing import Dict, List

from .common import IS_MAC, IS_WIN, NO_WINDOW, disk_bytes
from .vibe_guards import dedup_dir_size, is_user_protected, load_pins

_STORE_CACHE = [0.0, None]
_STORE_TTL = 120.0


def scan_xcode_derived_data() -> List[dict]:
    if not IS_MAC:
        return []
    base = os.path.join(os.path.expanduser("~"), "Library", "Developer", "Xcode", "DerivedData")
    if not os.path.isdir(base):
        return []
    pins, now, out = load_pins(), time.time(), []
    try:
        entries = list(os.scandir(base))
    except OSError:
        return []
    for e in entries:
        if e.is_symlink() or not e.is_dir(follow_symlinks=False) or e.name == "ModuleCache.noindex":
            continue
        ws_path = ""
        plist_p = os.path.join(e.path, "info.plist")
        if os.path.isfile(plist_p):
            try:
                with open(plist_p, "rb") as fh:
                    ws_path = str(plistlib.load(fh).get("WorkspacePath") or "")
            except Exception:
                pass
        missing = bool(ws_path) and not os.path.exists(ws_path)
        try:
            age_days = max(0, int((now - e.stat(follow_symlinks=False).st_mtime) / 86400))
        except OSError:
            age_days = 0
        pinned, _ = is_user_protected(e.path, pins)
        tier = 1 if missing else (2 if age_days >= 30 else 3)
        sz, _ = dedup_dir_size(e.path)
        out.append({"path": e.path, "name": e.name, "workspace": ws_path, "missing_workspace": missing,
                    "age_days": age_days, "size": sz, "tier": tier, "pinned": pinned})
    return sorted(out, key=lambda x: -x["size"])


def scan_docker_compose_orphans() -> dict:
    if not shutil.which("docker"):
        return {"available": False, "containers": [], "volumes": []}
    try:
        ps = subprocess.run(["docker", "ps", "-a", "--format", "{{json .}}"],
                            capture_output=True, text=True, timeout=8, **NO_WINDOW)
        if ps.returncode != 0:
            return {"available": False, "containers": [], "volumes": []}
        containers = []
        for ln in ps.stdout.splitlines():
            if not ln.strip():
                continue
            d = json.loads(ln)
            labels = dict(item.split("=", 1) for item in (d.get("Labels") or "").split(",") if "=" in item)
            wdir = labels.get("com.docker.compose.project.working_dir", "")
            proj = labels.get("com.docker.compose.project", "")
            state = (d.get("State") or "").lower()
            if wdir and state != "running" and not os.path.exists(wdir):
                containers.append({"id": d.get("ID", ""), "name": d.get("Names", ""), "image": d.get("Image", ""),
                                   "project": proj, "working_dir": wdir, "status": d.get("Status", ""), "tier": 2})
        vols = []
        vr = subprocess.run(["docker", "volume", "ls", "--format", "{{json .}}"],
                            capture_output=True, text=True, timeout=8, **NO_WINDOW)
        if vr.returncode == 0:
            for ln in vr.stdout.splitlines():
                if not ln.strip():
                    continue
                v = json.loads(ln)
                vols.append({"name": v.get("Name", ""), "driver": v.get("Driver", "local"), "tier": 3})
        return {"available": True, "containers": containers, "volumes": vols}
    except (OSError, subprocess.SubprocessError, ValueError):
        return {"available": False, "containers": [], "volumes": []}


def _store_dirs() -> Dict[str, tuple[str, bool, str]]:
    home = os.path.expanduser("~")
    if IS_WIN:
        lc = os.environ.get("LOCALAPPDATA", "")
        return {
            "pnpm": (os.path.join(lc, "pnpm", "store") if lc else os.path.join(home, ".pnpm-store"), True, "pnpm store prune"),
            "uv": (os.path.join(lc, "uv", "cache") if lc else os.path.join(home, ".cache", "uv"), True, "uv cache prune --ci"),
            "bun": (os.path.join(home, ".bun", "install", "cache"), False, "Chỉ xem dung lượng thực"),
        }
    caches = os.path.join(home, "Library", "Caches")
    pnpm_dir = os.path.join(home, "Library", "pnpm", "store") if IS_MAC else os.path.join(home, ".pnpm-store")
    if not os.path.exists(pnpm_dir):
        pnpm_dir = os.path.join(home, ".pnpm-store")
    return {
        "pnpm": (pnpm_dir, True, "pnpm store prune"),
        "uv": (os.path.join(caches if IS_MAC and os.path.exists(os.path.join(caches, "uv")) else os.path.join(home, ".cache"), "uv"),
               True, "uv cache prune --ci"),
        "bun": (os.path.join(home, ".bun", "install", "cache"), False, "Chỉ xem dung lượng thực"),
    }


def _measure_store(path: str) -> tuple[int, int]:
    phys, logi, seen, count, stack = 0, 0, set(), 0, [path]
    while stack:
        d = stack.pop()
        try:
            with os.scandir(d) as it:
                for e in it:
                    if e.is_symlink():
                        continue
                    if e.is_dir(follow_symlinks=False):
                        stack.append(e.path)
                    elif e.is_file(follow_symlinks=False):
                        count += 1
                        if count > 3000 and not IS_WIN:
                            try:
                                p = subprocess.run(["du", "-sk", os.path.realpath(path)], capture_output=True, text=True, timeout=15)
                                if p.returncode == 0:
                                    kb = int((p.stdout or "").split()[0])
                                    return kb * 1024, kb * 1024
                            except (OSError, subprocess.SubprocessError, ValueError, IndexError):
                                pass
                            return dedup_dir_size(path)
                        st = os.stat(e.path, follow_symlinks=False) if IS_WIN else e.stat(follow_symlinks=False)
                        logi += st.st_size
                        key = (st.st_dev, st.st_ino) if st.st_nlink > 1 and st.st_ino else None
                        if key is None or key not in seen:
                            if key is not None:
                                seen.add(key)
                            phys += disk_bytes(st)
        except OSError:
            continue
    return phys, logi


def scan_package_stores(force: bool = False) -> List[dict]:
    now = time.monotonic()
    if not force and _STORE_CACHE[1] is not None and now - _STORE_CACHE[0] < _STORE_TTL:
        return list(_STORE_CACHE[1])
    out = []
    for tool, (path, can_prune, cmd_label) in _store_dirs().items():
        if not os.path.isdir(path):
            continue
        phys, logi = _measure_store(path)
        out.append({"tool": tool, "path": path, "physical_bytes": phys, "logical_bytes": logi,
                    "installed": bool(shutil.which(tool)), "can_prune": can_prune and bool(shutil.which(tool)),
                    "cmd": cmd_label})
    _STORE_CACHE[0] = time.monotonic()
    _STORE_CACHE[1] = list(out)
    return out


def prune_package_store(tool: str) -> dict:
    cmds = {"pnpm": ["pnpm", "store", "prune"], "uv": ["uv", "cache", "prune", "--ci"]}
    if tool not in cmds:
        return {"ok": False, "msg": f"Công cụ không hỗ trợ dọn store: {tool}", "freed_bytes": 0}
    if not shutil.which(tool):
        return {"ok": False, "msg": f"Chưa cài {tool} trong PATH.", "freed_bytes": 0}
    path = _store_dirs()[tool][0]
    before = _measure_store(path)[0] if os.path.isdir(path) else 0
    try:
        proc = subprocess.run(cmds[tool], capture_output=True, text=True, timeout=60, **NO_WINDOW)
    except (OSError, subprocess.SubprocessError) as e:
        return {"ok": False, "msg": str(e), "freed_bytes": 0}
    if proc.returncode != 0:
        return {"ok": False, "msg": (proc.stderr or proc.stdout or f"Lỗi mã {proc.returncode}").strip(), "freed_bytes": 0}
    _STORE_CACHE[0] = 0.0
    _STORE_CACHE[1] = None
    after = _measure_store(path)[0] if os.path.isdir(path) else 0
    freed = max(0, before - after)
    return {"ok": True, "freed_bytes": freed, "before": before, "after": after,
            "msg": f"Đã dọn store {tool} ({'tiết kiệm ' + str(round(freed / 1048576, 1)) + ' MB' if freed else 'đã tối ưu'})."}
