"""
Core Engine: Scanner and Cleaner (Targeted & Ultra-fast)
Chịu trách nhiệm quét tìm và xóa dọn rác với nhiều lớp bảo vệ:
- Luôn kiểm tra qua safety validator trước khi chạm vào bất kỳ file hay thư mục nào.
- Bỏ qua mọi tệp tin đang bị khóa bởi hệ điều hành hoặc ứng dụng khác (In-use).
- Hỗ trợ xóa các thư mục phiên bản cũ (is_dir=True), bộ cài cập nhật thừa, Thùng rác, Docker.
"""

import os
import stat
import filecmp
import shutil
import ctypes
import subprocess
from typing import Callable, Dict, List, Optional

from .common import IS_WIN, NO_WINDOW, make_open_checker, on_rmtree_error, open_files
from .safety import is_safe_target, assert_safe_to_delete, SecurityViolationError
from .scanner import CategoryScanResult, DockerDown, get_docker_scan_info
from .duplicates import in_bases
from .vibe_guards import load_pins, preflight_guard

if IS_WIN:
    from .common import SHERB_FLAGS


class Cleaner:
    def __init__(self):
        self.is_cancelled = False

    def cancel(self):
        self.is_cancelled = True

    def clean(
        self,
        results: List[CategoryScanResult],
        progress_cb: Optional[Callable[[int, int, str], None]] = None,
        file_done_cb: Optional[Callable[[str, int, bool, str], None]] = None
    ) -> Dict:
        self.is_cancelled = False
        summary = {
            "freed_bytes": 0,
            "deleted_files": 0,
            "skipped_files": 0,
            "recycle_bin_emptied": False,
            "docker_cleaned": False
        }

        total_items = 0
        categories_to_clean: List[CategoryScanResult] = []
        clean_recycle_bin = False
        clean_docker = False
        dups: List[CategoryScanResult] = []

        for res in results:
            if not res.selected:
                continue
            if res.rule.id == "recycle_bin" and IS_WIN:
                clean_recycle_bin = True
            elif res.rule.id == "docker_cache":
                clean_docker = True
            elif res.rule.id == "duplicates":
                dups.append(res)
                total_items += len(res.items)
            else:
                categories_to_clean.append(res)
                total_items += len(res.items)

        current_step = 0
        opened = open_files()  # macOS: file mở sau lúc quét cũng phải bỏ qua
        check_open = make_open_checker(opened)
        pins = load_pins()

        # 1. Xóa các tệp / thư mục phiên bản cũ trong từng danh mục
        for cat in categories_to_clean:
            if self.is_cancelled:
                break

            bases = cat.custom_allowed_bases if cat.rule.custom_scanner else cat.rule.get_bases()

            for item in cat.items:
                if self.is_cancelled:
                    break

                current_step += 1
                if progress_cb:
                    progress_cb(current_step, total_items, item.path)

                try:
                    assert_safe_to_delete(item.path, bases)
                    ok_guard, guard_reasons = preflight_guard(item.path, opened, pins)
                    if not ok_guard:
                        raise PermissionError("; ".join(guard_reasons))
                    if not item.is_dir and check_open(item.path):
                        raise PermissionError("file đang mở")

                    if item.is_dir and os.path.isdir(item.path) and not os.path.islink(item.path):
                        shutil.rmtree(item.path, onerror=on_rmtree_error)
                        if os.path.exists(item.path):
                            summary["skipped_files"] += 1
                            if file_done_cb:
                                file_done_cb(item.path, item.size, False, "Một số tệp bên trong đang mở")
                            continue
                    else:
                        try:
                            os.remove(item.path)
                        except FileNotFoundError:
                            continue
                        except PermissionError:
                            os.chmod(item.path, stat.S_IWRITE)
                            os.remove(item.path)

                    summary["freed_bytes"] += item.size
                    summary["deleted_files"] += 1
                    if file_done_cb:
                        file_done_cb(item.path, item.size, True, "")

                except (PermissionError, OSError) as e:
                    summary["skipped_files"] += 1
                    if file_done_cb:
                        file_done_cb(item.path, item.size, False, f"Đang được sử dụng: {e}")
                except SecurityViolationError as e:
                    summary["skipped_files"] += 1
                    if file_done_cb:
                        file_done_cb(item.path, item.size, False, f"Bảo mật chặn: {e}")

            # Dọn thư mục con rỗng đối với quy tắc quét thư mục thông thường
            if not cat.rule.custom_scanner:
                for base in bases:
                    self._remove_empty_subdirs(base, bases)

        # 1b. File trùng: so lại từng byte với bản giữ rồi mới xoá
        for item in [i for c in dups for i in c.items]:
            if self.is_cancelled:
                break
            current_step += 1
            if progress_cb:
                progress_cb(current_step, total_items, item.path)
            try:
                ok_guard, _ = preflight_guard(item.path, opened, pins)
                same = (ok_guard and item.keep and item.keep != item.path and in_bases(item.path) and os.path.isfile(item.path)
                        and os.path.isfile(item.keep) and filecmp.cmp(item.path, item.keep, shallow=False))
                if not same:
                    summary["skipped_files"] += 1
                    continue
                os.remove(item.path)
                summary["freed_bytes"] += item.size
                summary["deleted_files"] += 1
            except OSError:
                summary["skipped_files"] += 1

        # 2. Xóa Thùng rác nếu được chọn
        if clean_recycle_bin and not self.is_cancelled:
            if progress_cb:
                progress_cb(current_step, total_items, "Đang dọn dẹp Thùng rác (Recycle Bin)...")
            try:
                res = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, SHERB_FLAGS)
                if res == 0:
                    summary["recycle_bin_emptied"] = True
                    for r in results:
                        if r.rule.id == "recycle_bin":
                            summary["freed_bytes"] += r.total_size
                            summary["deleted_files"] += r.file_count
                            break
            except Exception:
                pass

        # 3. Dọn Docker nếu được chọn
        if clean_docker and not self.is_cancelled:
            if progress_cb:
                progress_cb(current_step, total_items, "Đang dọn dẹp Docker (Containers tắt & Volume mồ côi)...")
            try:
                before = get_docker_scan_info()[0]
                ok = True
                err_msg = ""
                # volume có tên (thường là dữ liệu DB) không xoá; build cache không dùng thì xoá hết
                for cmd in (['docker', 'system', 'prune', '--volumes', '-f'], ['docker', 'builder', 'prune', '-af']):
                    proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                          text=True, timeout=900, **NO_WINDOW)
                    if proc.returncode != 0:
                        ok = False
                        err_msg = (proc.stderr or "").strip() or f"docker exited {proc.returncode}"
                if ok:
                    summary["docker_cleaned"] = True
                    summary["freed_bytes"] += max(0, before - get_docker_scan_info()[0])
                    summary["deleted_files"] += 1
                else:
                    summary["skipped_files"] += 1
                    if file_done_cb:
                        file_done_cb("Docker", 0, False, err_msg)
            except (DockerDown, OSError, subprocess.SubprocessError) as e:
                summary["skipped_files"] += 1
                if file_done_cb:
                    file_done_cb("Docker", 0, False, str(e))

        return summary

    def _remove_empty_subdirs(self, current_dir: str, bases: List[str]):
        if not os.path.exists(current_dir) or not os.path.isdir(current_dir):
            return

        try:
            for entry in os.scandir(current_dir):
                if entry.is_dir(follow_symlinks=False):
                    self._remove_empty_subdirs(entry.path, bases)

            if current_dir not in bases and is_safe_target(current_dir, bases):
                try:
                    os.rmdir(current_dir)
                except OSError:
                    pass
        except (PermissionError, OSError):
            pass
