"""Workspace inactivity and artifact staleness evaluation for project caches."""

import os
import time
from functools import lru_cache
from typing import Tuple

from .common import open_files

STALE_THRESHOLD_DAYS = 30
STALE_DAYS = STALE_THRESHOLD_DAYS
MAX_WALK_ENTRIES = 3000
MAX_WALK_DEPTH = 3

SKIP_ARTIFACT_DIRS = frozenset({
    "node_modules", "target", "build", "dist", ".next", ".turbo",
    ".parcel-cache", ".dart_tool", ".git", ".venv", "venv",
    "__pycache__", ".gradle",
})

BOUNDARY_DIRS = frozenset({
    "node_modules", ".nvm", ".pyenv", ".rbenv", ".rustup",
    ".cargo", ".npm", ".pnpm-store", "site-packages", "cellar",
    ".oh-my-zsh",
})

_USER_HOME_NORM = os.path.normcase(os.path.abspath(os.path.expanduser("~")))
_OPEN_CACHE = [0.0, set()]


def find_repo_root(path: str) -> str:
    """Walk upward up to 12 levels to locate an enclosing .git directory."""
    cur = os.path.dirname(os.path.abspath(path))
    for _ in range(12):
        if os.path.normcase(cur) == _USER_HOME_NORM:
            break
        if os.path.basename(cur).lower() in BOUNDARY_DIRS:
            break
        if os.path.exists(os.path.join(cur, ".git")):
            return cur
        up = os.path.dirname(cur)
        if up == cur:
            break
        cur = up
    return ""


repo = find_repo_root


def is_in_repo(path: str) -> bool:
    """Return True when path resides inside a bounded Git repository."""
    return bool(find_repo_root(path))


in_repo = is_in_repo


@lru_cache(maxsize=512)
def workspace_idle_days(root: str) -> int:
    """Return whole days since last edit inside repo metadata or shallow source tree."""
    latest_mtime = 0.0
    for git_rel in ("index", "HEAD", os.path.join("logs", "HEAD")):
        try:
            latest_mtime = max(latest_mtime, os.stat(os.path.join(root, ".git", git_rel)).st_mtime)
        except OSError:
            pass

    visited = 0
    queue = [(root, 0)]
    while queue and visited < MAX_WALK_ENTRIES:
        folder, depth = queue.pop()
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    visited += 1
                    if entry.name in SKIP_ARTIFACT_DIRS or entry.is_symlink():
                        continue
                    try:
                        st = entry.stat(follow_symlinks=False)
                        latest_mtime = max(latest_mtime, st.st_mtime)
                        if depth < MAX_WALK_DEPTH and entry.is_dir(follow_symlinks=False):
                            queue.append((entry.path, depth + 1))
                    except OSError:
                        continue
        except OSError:
            continue

    if latest_mtime <= 0.0:
        return 0
    return max(0, int((time.time() - latest_mtime) / 86400))


def _snapshot_open_files() -> set:
    now = time.time()
    if now - _OPEN_CACHE[0] > 10.0:
        _OPEN_CACHE[0] = now
        _OPEN_CACHE[1] = open_files()
    return _OPEN_CACHE[1]


def check_stale_project(path: str) -> Tuple[bool, str]:
    """Return (should_preselect, reason) after checking open handles and repo age."""
    root = find_repo_root(path) or os.path.dirname(path)
    opened = _snapshot_open_files()
    if opened:
        prefix = os.path.realpath(root) + os.sep
        if any(item.startswith(prefix) for item in opened):
            return False, "đang có tiến trình chạy trong dự án, nên giữ"
    days = workspace_idle_days(root)
    if days >= STALE_THRESHOLD_DAYS:
        return True, f"dự án {days} ngày chưa đụng tới"
    return False, "dự án mới làm gần đây, nên giữ"


stale = check_stale_project


def check_stale_venv(path: str) -> Tuple[bool, str]:
    """Detect orphaned virtualenvs whose base Python interpreter is missing."""
    cfg_path = os.path.join(path, "pyvenv.cfg")
    try:
        with open(cfg_path, encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                if line.lower().startswith("home"):
                    _, _, rhs = line.partition("=")
                    base_py = rhs.strip()
                    if base_py and not os.path.exists(base_py):
                        return True, "Python gốc của venv đã bị gỡ, có thể dọn"
                    break
    except OSError:
        pass
    return check_stale_project(path)


stale_venv = check_stale_venv


def _latest_access_or_write(path: str) -> float:
    if not os.path.isdir(path):
        st = os.stat(path)
        return max(st.st_atime, st.st_mtime)
    latest = 0.0
    count = 0
    for dp, _, filenames in os.walk(path):
        for fname in filenames:
            count += 1
            try:
                st = os.stat(os.path.join(dp, fname))
                latest = max(latest, st.st_atime, st.st_mtime)
            except OSError:
                continue
        if count > MAX_WALK_ENTRIES:
            break
    return latest


def check_unused_artifact(path: str) -> Tuple[bool, str]:
    """Classify local model directories/files as unused after STALE_THRESHOLD_DAYS."""
    try:
        latest = _latest_access_or_write(path)
        days = max(0, int((time.time() - latest) / 86400))
    except OSError:
        return False, ""
    if days >= STALE_THRESHOLD_DAYS:
        return True, f"{days} ngày chưa dùng"
    if days == 0:
        return False, "mới dùng hôm nay, nên giữ"
    return False, f"mới dùng {days} ngày trước, nên giữ"


unused = check_unused_artifact


def _run_selfcheck() -> None:
    import shutil
    import sys
    import tempfile

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp(prefix="tqd-age-")
    old_dir = os.path.join(tmp, "old-proj")
    new_dir = os.path.join(tmp, "new-proj")
    try:
        for d in (old_dir, new_dir):
            os.makedirs(os.path.join(d, ".git"))
            os.makedirs(os.path.join(d, "node_modules"))
            with open(os.path.join(d, "package.json"), "w", encoding="utf-8") as fh:
                fh.write("{}")
        aged = time.time() - 90 * 86400
        for dp, dns, fns in os.walk(old_dir):
            for name in dns + fns:
                os.utime(os.path.join(dp, name), (aged, aged))
        os.utime(old_dir, (aged, aged))
        assert check_stale_project(os.path.join(old_dir, "node_modules"))[0]
        assert not check_stale_project(os.path.join(new_dir, "node_modules"))[0]
        assert check_unused_artifact(os.path.join(old_dir, "package.json"))[0]
        assert not check_unused_artifact(os.path.join(new_dir, "package.json"))[0]
        print("selfcheck workspace_age: ok")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    _run_selfcheck()
