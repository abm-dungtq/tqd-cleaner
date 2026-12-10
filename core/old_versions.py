"""Dò phiên bản cũ của app (CapCut, Chrome, Edge, Zalo, Discord...), luôn giữ bản mới nhất."""

import os
import re
from typing import List, Tuple

from .common import IS_MAC, IS_WIN, CleanItem, dir_size
from .safety import is_safe_target

_VER_DIR_RE = re.compile(r'^(app-|Zalo-)?\d+\.\d+(\.\d+)*', re.IGNORECASE)
_PLAYWRIGHT_VER_RE = re.compile(r'^([a-zA-Z_]+)-(\d+)$')
_SKIP_LOCAL_DIRS = {
    "temp", "packages", "microsoft", "programs", "application data",
    "npm-cache", "pip", "uv", "ms-playwright", "cache", "caches",
}


def _parse_version_tuple(name: str) -> Tuple[int, ...]:
    nums = [int(x) for x in re.findall(r'\d+', name)]
    return tuple(nums)


def scan_old_app_versions() -> Tuple[List[CleanItem], List[str]]:
    """
    Dò tìm các thư mục phiên bản cũ của CapCut, Chrome, Edge, Zalo, Discord, Figma, GitHub Desktop, Playwright...
    Nguyên tắc bất di bất dịch: Luôn giữ lại phiên bản MỚI NHẤT, chỉ xóa các bản CŨ HƠN.
    """
    items: List[CleanItem] = []
    allowed_bases: List[str] = []
    home = os.path.expanduser("~")

    app_containers: List[Tuple[str, str]] = []

    if IS_WIN:
        local = os.environ.get("LOCALAPPDATA", "")
        prog = os.environ.get("ProgramFiles", r"C:\Program Files")
        prog86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")

        app_containers.extend([
            ("CapCut", os.path.join(local, "CapCut", "Apps")),
            ("Google Chrome (User)", os.path.join(local, "Google", "Chrome", "Application")),
            ("Google Chrome", os.path.join(prog, "Google", "Chrome", "Application")),
            ("Google Chrome (x86)", os.path.join(prog86, "Google", "Chrome", "Application")),
            ("Microsoft Edge", os.path.join(prog86, "Microsoft", "Edge", "Application")),
            ("Microsoft Edge (x64)", os.path.join(prog, "Microsoft", "Edge", "Application")),
            ("Google Updater", os.path.join(prog86, "Google", "GoogleUpdater")),
            ("Edge Updater", os.path.join(prog86, "Microsoft", "EdgeUpdate")),
        ])

        for root_dir in [local, os.path.join(local, "Programs")]:
            if not os.path.exists(root_dir):
                continue
            try:
                for entry in os.scandir(root_dir):
                    if entry.is_dir(follow_symlinks=False):
                        low = entry.name.lower()
                        if low in _SKIP_LOCAL_DIRS or low.startswith("."):
                            continue
                        app_containers.append((entry.name, entry.path))
            except OSError:
                pass
    elif IS_MAC:
        app_support = os.path.join(home, "Library", "Application Support")
        app_containers.extend([
            ("CapCut", os.path.join(home, "Movies", "CapCut", "User Data", "Apps")),
            ("CapCut", os.path.join(app_support, "CapCut", "Apps")),
            ("Google Updater", os.path.join(app_support, "Google", "GoogleUpdater")),
            ("Google Software Update", os.path.join(home, "Library", "Google", "GoogleSoftwareUpdate", "TicketStore")),
        ])

    seen_containers = set()
    for app_label, container_path in app_containers:
        if not os.path.exists(container_path):
            continue
        if not is_safe_target(container_path, [container_path]):
            continue
        norm_c = os.path.normcase(os.path.abspath(container_path))
        if norm_c in seen_containers:
            continue
        seen_containers.add(norm_c)

        try:
            ver_dirs = []
            for sub in os.scandir(container_path):
                if sub.is_dir(follow_symlinks=False) and not sub.is_symlink() and _VER_DIR_RE.match(sub.name):
                    vt = _parse_version_tuple(sub.name)
                    if vt:
                        try:
                            mtime = sub.stat(follow_symlinks=False).st_mtime
                        except OSError:
                            mtime = 0.0
                        ver_dirs.append((vt, mtime, sub.path, sub.name))
                elif sub.is_file(follow_symlinks=False) and sub.name.lower() in ("old_chrome.exe", "old_msedge.exe"):
                    try:
                        sz = sub.stat(follow_symlinks=False).st_size
                    except OSError:
                        sz = 0
                    items.append(CleanItem(
                        path=sub.path,
                        size=sz,
                        category_id="app_old_versions",
                        is_dir=False,
                        display_name=f"{app_label} — Tệp bản cũ {sub.name}"
                    ))
                    allowed_bases.append(sub.path)

            if len(ver_dirs) > 1:
                ver_dirs.sort(key=lambda x: (x[0], x[1]))
                newest_name = ver_dirs[-1][3]
                older_list = ver_dirs[:-1]
                for _, _, old_path, old_name in older_list:
                    sz = dir_size(old_path)
                    items.append(CleanItem(
                        path=old_path,
                        size=sz,
                        category_id="app_old_versions",
                        is_dir=True,
                        display_name=f"{app_label} — Bản cũ {old_name} (Giữ {newest_name})"
                    ))
                    allowed_bases.append(old_path)
        except OSError:
            pass

    # Kiểm tra ms-playwright (Windows: %LOCALAPPDATA%\ms-playwright, macOS: ~/Library/Caches/ms-playwright)
    pw_dir = os.path.join(os.environ.get("LOCALAPPDATA", ""), "ms-playwright") if IS_WIN else os.path.join(home, "Library", "Caches", "ms-playwright")
    if os.path.exists(pw_dir):
        try:
            groups = {}
            for sub in os.scandir(pw_dir):
                if sub.is_dir(follow_symlinks=False):
                    m = _PLAYWRIGHT_VER_RE.match(sub.name)
                    if m:
                        prefix, rev = m.group(1), int(m.group(2))
                        groups.setdefault(prefix, []).append((rev, sub.path, sub.name))
            for prefix, rev_list in groups.items():
                if len(rev_list) > 1:
                    rev_list.sort(key=lambda x: x[0])
                    newest_name = rev_list[-1][2]
                    for _, old_path, old_name in rev_list[:-1]:
                        sz = dir_size(old_path)
                        items.append(CleanItem(
                            path=old_path,
                            size=sz,
                            category_id="app_old_versions",
                            is_dir=True,
                            display_name=f"Playwright — Bản cũ {old_name} (Giữ {newest_name})"
                        ))
                        allowed_bases.append(old_path)
        except OSError:
            pass

    return items, allowed_bases
