"""Dò bộ cài cập nhật thừa (*-updater, .nupkg, ShipIt...)."""

import os
from typing import List, Tuple

from .common import IS_MAC, IS_WIN, CleanItem, dir_size


def scan_app_updaters() -> Tuple[List[CleanItem], List[str]]:
    r"""
    Dò tìm tất cả các bộ cài đặt cập nhật tải về bỏ quên:
    - Windows: *-updater, *.update, packages/*.nupkg, GoogleUpdater\crx_cache, EdgeUpdate
    - macOS: ~/Library/Caches/*.ShipIt (Electron ShipIt updaters), *-updater, Sparkle, Homebrew downloads
    """
    items: List[CleanItem] = []
    allowed_bases: List[str] = []
    home = os.path.expanduser("~")

    if IS_WIN:
        local = os.environ.get("LOCALAPPDATA", "")
        prog86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")

        # 1. Quét *-updater và *.update trong %LOCALAPPDATA%
        if os.path.exists(local):
            try:
                for entry in os.scandir(local):
                    if not entry.is_dir(follow_symlinks=False):
                        continue
                    low = entry.name.lower()
                    if low.endswith("-updater") or low.endswith(".update") or low == "squirrel-temp":
                        allowed_bases.append(entry.path)
                        try:
                            for sub in os.scandir(entry.path):
                                if sub.is_file(follow_symlinks=False):
                                    sz = sub.stat(follow_symlinks=False).st_size
                                    if sz > 0:
                                        items.append(CleanItem(
                                            path=sub.path,
                                            size=sz,
                                            category_id="app_updaters",
                                            is_dir=False,
                                            display_name=f"{entry.name} / {sub.name}"
                                        ))
                                elif sub.is_dir(follow_symlinks=False):
                                    sz = dir_size(sub.path)
                                    if sz > 0:
                                        items.append(CleanItem(
                                            path=sub.path,
                                            size=sz,
                                            category_id="app_updaters",
                                            is_dir=True,
                                            display_name=f"{entry.name} / {sub.name} (Gói chờ cập nhật cũ)"
                                        ))
                        except OSError:
                            pass
            except OSError:
                pass

        # 2. Quét thư mục packages (*.nupkg) của Squirrel apps
        if os.path.exists(local):
            try:
                for entry in os.scandir(local):
                    if not entry.is_dir(follow_symlinks=False):
                        continue
                    try:
                        if entry.stat(follow_symlinks=False).st_file_attributes & 0x400:
                            continue
                    except OSError:
                        continue
                    if entry.name.lower() in ("application data", "packages", "microsoft", "temp", "programs"):
                        continue

                    pkg_dir = os.path.join(entry.path, "packages")
                    if os.path.isdir(pkg_dir):
                        allowed_bases.append(pkg_dir)
                        try:
                            for sub in os.scandir(pkg_dir):
                                if sub.is_file(follow_symlinks=False) and sub.name.lower().endswith(".nupkg"):
                                    sz = sub.stat(follow_symlinks=False).st_size
                                    items.append(CleanItem(
                                        path=sub.path,
                                        size=sz,
                                        category_id="app_updaters",
                                        is_dir=False,
                                        display_name=f"{entry.name} — Gói cài đặt {sub.name}"
                                    ))
                                elif sub.is_dir(follow_symlinks=False) and sub.name.lower() == "squirreltemp":
                                    sz = dir_size(sub.path)
                                    if sz > 0:
                                        items.append(CleanItem(
                                            path=sub.path,
                                            size=sz,
                                            category_id="app_updaters",
                                            is_dir=True,
                                            display_name=f"{entry.name} — Thư mục tạm packages/{sub.name}"
                                        ))
                        except OSError:
                            pass
            except OSError:
                pass

        # 3. Bộ đệm tải bản cập nhật của Chrome & Edge
        browser_update_dirs = [
            ("Google Chrome Updater", os.path.join(prog86, "Google", "GoogleUpdater", "crx_cache")),
            ("Google Chrome Updater (Local)", os.path.join(local, "Google", "Update", "Download")),
            ("Microsoft Edge Updater (Download)", os.path.join(prog86, "Microsoft", "EdgeUpdate", "Download")),
            ("Microsoft Edge Updater (Install)", os.path.join(prog86, "Microsoft", "EdgeUpdate", "Install")),
            ("Microsoft Edge Updater (Local)", os.path.join(local, "Microsoft", "EdgeUpdate", "Download")),
        ]
        for label, b_dir in browser_update_dirs:
            if os.path.isdir(b_dir):
                sz = dir_size(b_dir)
                if sz > 0:
                    allowed_bases.append(b_dir)
                    try:
                        for sub in os.scandir(b_dir):
                            sub_sz = dir_size(sub.path) if sub.is_dir(follow_symlinks=False) else sub.stat(follow_symlinks=False).st_size
                            if sub_sz > 0:
                                items.append(CleanItem(
                                    path=sub.path,
                                    size=sub_sz,
                                    category_id="app_updaters",
                                    is_dir=sub.is_dir(follow_symlinks=False),
                                    display_name=f"{label} — {sub.name}"
                                ))
                    except OSError:
                        pass

    elif IS_MAC:
        mac_caches = os.path.join(home, "Library", "Caches")
        mac_support = os.path.join(home, "Library", "Application Support")
        mac_app_caches = os.path.join(mac_support, "Caches")
        for search_root in [mac_caches, mac_support, mac_app_caches]:
            if not os.path.exists(search_root):
                continue
            try:
                for entry in os.scandir(search_root):
                    if not entry.is_dir(follow_symlinks=False):
                        continue
                    low = entry.name.lower()
                    # Electron ShipIt (*.ShipIt), *-updater, Sparkle
                    if low.endswith(".shipit") or low.endswith("-updater") or low.endswith(".update") or "sparkle" in low:
                        sz = dir_size(entry.path)
                        if sz > 0:
                            allowed_bases.append(entry.path)
                            items.append(CleanItem(
                                path=entry.path,
                                size=sz,
                                category_id="app_updaters",
                                is_dir=True,
                                display_name=f"macOS Updater — {entry.name}"
                            ))
            except OSError:
                pass

        # GoogleUpdater crx_cache & Homebrew downloads trên Mac
        mac_updater_dirs = [
            ("Google Updater Cache", os.path.join(mac_support, "Google", "GoogleUpdater", "crx_cache")),
            ("Homebrew Downloads", os.path.join(mac_caches, "Homebrew", "downloads")),
        ]
        for label, b_dir in mac_updater_dirs:
            if os.path.isdir(b_dir):
                allowed_bases.append(b_dir)
                try:
                    for sub in os.scandir(b_dir):
                        sub_sz = dir_size(sub.path) if sub.is_dir(follow_symlinks=False) else sub.stat(follow_symlinks=False).st_size
                        if sub_sz > 0:
                            items.append(CleanItem(
                                path=sub.path,
                                size=sub_sz,
                                category_id="app_updaters",
                                is_dir=sub.is_dir(follow_symlinks=False),
                                display_name=f"{label} — {sub.name}"
                            ))
                except OSError:
                    pass

    return items, allowed_bases
