"""Bảo vệ 3 tầng, ghim giữ lại, .tqdcleanerignore, preflight, hardlink & báo cáo dry-run."""

import fnmatch
import json
import os
import time
from typing import Iterable, List, Optional, Set, Tuple

from .common import IS_WIN, disk_bytes, make_open_checker

_APP_DIR = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/Library/Application Support")
SETTINGS_PATH = os.path.join(_APP_DIR, "TQD-Cleaner", "settings.json")
_HOME_NORM = os.path.normcase(os.path.realpath(os.path.expanduser("~")))

RULE_TIERS = {
    "ide_vsix_cache": 1, "ide_workspace_orphans": 1, "ai_orphan_blobs": 1,
    "browser_revisions": 1, "ephemeral_tool_envs": 1, "agent_temp_sandboxes": 1,
    "ai_agent_caches": 1, "app_old_versions": 1, "app_updaters": 1,
    "capcut_junk": 1, "browser_cache": 1, "user_temp": 1,
    "windows_temp": 1, "crash_dumps": 1, "recycle_bin": 1, "duplicates": 1,
    "ide_runtime_caches": 2, "vibecoding_toolchains": 2, "npm_pip_cache": 2,
    "delivery_opt": 2, "docker_cache": 2,
    "huggingface_cache": 3, "zalo_cache": 3, "zalo_media": 3,
}
_TIER3_GROUPS = {"AI & model", "Tải về & bộ cài", "Video", "Docker / máy ảo", "Game", "Hệ thống"}
_LOCKFILES = ("package-lock.json", "pnpm-lock.yaml", "bun.lock", "bun.lockb", "uv.lock", "yarn.lock")


def classify_rule_tier(rule_id: str) -> int:
    return RULE_TIERS.get(rule_id, 2)


def classify_path_tier(path: str, rule_group: str = "", deletable: bool = False, default_pick: bool = False) -> int:
    base = os.path.basename(path.rstrip("\\/")).lower()
    if not deletable:
        return 3
    if rule_group == "Build code":
        return 2
    if rule_group == "Cache lập trình":
        return 1 if (default_pick or "devicesupport" not in path.lower()) else 2
    if base.startswith((".venv", "venv")) and rule_group == "AI & model":
        return 2
    if rule_group in _TIER3_GROUPS:
        return 3
    return 1 if default_pick else 2


def norm_pin(path: str) -> str:
    return os.path.normcase(os.path.abspath(os.path.expanduser(path.strip()))).rstrip("\\/") or os.path.sep


def load_settings() -> dict:
    try:
        with open(SETTINGS_PATH, encoding="utf-8") as fh:
            data = json.load(fh)
            if isinstance(data, dict):
                return data
    except (OSError, ValueError):
        pass
    return {}


def save_settings(data: dict) -> None:
    os.makedirs(os.path.dirname(SETTINGS_PATH), exist_ok=True)
    with open(SETTINGS_PATH, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)


def load_pins() -> List[str]:
    raw = load_settings().get("pinned_paths")
    if not isinstance(raw, list):
        return []
    out, seen = [], set()
    for p in raw:
        if isinstance(p, str) and p.strip():
            np = norm_pin(p)
            if np not in seen:
                seen.add(np)
                out.append(os.path.abspath(os.path.expanduser(p.strip())))
    return out


def save_pins(paths: List[str]) -> List[str]:
    data = load_settings()
    seen, clean = set(), []
    for p in paths:
        if isinstance(p, str) and p.strip():
            ab = os.path.abspath(os.path.expanduser(p.strip()))
            np = norm_pin(ab)
            if np not in seen:
                seen.add(np)
                clean.append(ab)
    data["pinned_paths"] = clean
    save_settings(data)
    return clean


def is_pinned(path: str, pinned: Iterable[str]) -> bool:
    if not path or not pinned:
        return False
    np = norm_pin(path)
    for q in pinned:
        nq = norm_pin(q)
        if np == nq or np.startswith(nq + os.sep) or nq.startswith(np + os.sep):
            return True
    return False


def load_ignore_patterns(dir_path: str) -> List[str]:
    cfg = os.path.join(dir_path, ".tqdcleanerignore")
    if not os.path.isfile(cfg):
        return []
    patterns: List[str] = []
    try:
        with open(cfg, encoding="utf-8") as fh:
            for line in fh:
                s = line.strip()
                if s and not s.startswith("#"):
                    patterns.append(s.rstrip("/\\"))
    except OSError:
        return []
    return patterns


def is_ignored_by_file(path: str) -> bool:
    if not path:
        return False
    ab = os.path.abspath(path)
    cur = ab if os.path.isdir(ab) else os.path.dirname(ab)
    for _ in range(10):
        pats = load_ignore_patterns(cur)
        if pats:
            rel = os.path.relpath(ab, cur).replace("\\", "/")
            name = os.path.basename(ab)
            for pat in pats:
                p = pat.replace("\\", "/")
                if fnmatch.fnmatch(name, p) or fnmatch.fnmatch(rel, p) or (rel == "." and p in (".", name)):
                    return True
        norm_cur = os.path.normcase(os.path.realpath(cur))
        if norm_cur == _HOME_NORM or os.path.exists(os.path.join(cur, ".git")):
            break
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return False


def is_user_protected(path: str, pinned: Optional[Iterable[str]] = None) -> Tuple[bool, str]:
    if path and os.path.basename(path.rstrip("\\/")) == ".tqdcleanerignore":
        return True, "Tệp cấu hình loại trừ (.tqdcleanerignore)"
    pins = load_pins() if pinned is None else pinned
    if is_pinned(path, pins):
        return True, "Đã ghim giữ lại"
    if is_ignored_by_file(path):
        return True, "Bỏ qua bởi .tqdcleanerignore"
    return False, ""


def _enclosing_repo(path: str) -> str:
    cur = os.path.abspath(path)
    if not os.path.isdir(cur):
        cur = os.path.dirname(cur)
    for _ in range(10):
        if os.path.exists(os.path.join(cur, ".git")):
            return cur
        if os.path.normcase(os.path.realpath(cur)) == _HOME_NORM:
            break
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return ""


def preflight_guard(path: str, opened: Optional[Set[str]] = None,
                    pinned: Optional[Iterable[str]] = None) -> Tuple[bool, List[str]]:
    reasons: List[str] = []
    prot, why = is_user_protected(path, pinned)
    if prot:
        reasons.append(why)
    if opened:
        if os.path.isdir(path) and not os.path.islink(path):
            rp = os.path.realpath(path)
            pref = rp + os.sep
            if any(op == rp or op.startswith(pref) for op in opened):
                reasons.append("Thư mục đang có tệp được mở")
        elif make_open_checker(opened)(path):
            reasons.append("Tệp đang được tiến trình mở")
    if IS_WIN and os.path.isfile(path):
        try:
            with open(path, "r+b"):
                pass
        except OSError:
            reasons.append("Tệp đang bị khoá bởi Windows")
    repo_root = _enclosing_repo(path)
    if repo_root:
        if os.path.exists(os.path.join(repo_root, ".git", "index.lock")):
            reasons.append("Git đang thao tác (.git/index.lock)")
        now = time.time()
        for lf in _LOCKFILES:
            lp = os.path.join(repo_root, lf)
            try:
                if os.path.isfile(lp) and now - os.stat(lp).st_mtime < 120:
                    reasons.append(f"Đang có cài đặt gói gần đây ({lf})")
                    break
            except OSError:
                pass
    return (len(reasons) == 0, reasons)


def dedup_dir_size(path: str) -> Tuple[int, int]:
    """Trả (dung lượng vật lý khử hardlink, dung lượng logic) bằng byte."""
    if not path or not os.path.exists(path):
        return 0, 0
    if os.path.isfile(path) and not os.path.islink(path):
        try:
            st = os.stat(path, follow_symlinks=False)
            return disk_bytes(st), st.st_size
        except OSError:
            return 0, 0
    phys, logi, seen = 0, 0, set()
    stack = [path]
    while stack:
        d = stack.pop()
        try:
            with os.scandir(d) as it:
                for e in it:
                    try:
                        if e.is_symlink():
                            continue
                        if e.is_dir(follow_symlinks=False):
                            stack.append(e.path)
                        elif e.is_file(follow_symlinks=False):
                            st = os.stat(e.path, follow_symlinks=False) if IS_WIN else e.stat(follow_symlinks=False)
                            logi += st.st_size
                            key = (st.st_dev, st.st_ino) if st.st_nlink > 1 and st.st_ino else None
                            if key is None or key not in seen:
                                if key is not None:
                                    seen.add(key)
                                phys += disk_bytes(st)
                    except OSError:
                        continue
        except OSError:
            continue
    return phys, logi
