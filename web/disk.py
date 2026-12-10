"""Dọn chuyên sâu và Cây thư mục: một lần quét dùng chung."""

import os
import sys
import time
import shutil
from collections import Counter
from contextlib import nullcontext

from core import disk_rules as dr, disk_scan as ds, mft
from core.common import format_size, is_admin, open_path
from core.path_risk import assess_path_risk, recycle_bin_capacity
from core.vibe_guards import classify_path_tier, is_user_protected, load_pins
from .elevated import tree_from

MAX_ROWS = 80
GROUP_ROWS = 30
HOME = os.path.expanduser("~")


def _short(p: str) -> str:
    if not p:
        return p
    home = HOME.rstrip("\\/")
    np = os.path.normcase(os.path.abspath(p)) if os.path.isabs(p) else os.path.normcase(p)
    nh = os.path.normcase(home)
    if np == nh:
        return "~"
    if np.startswith(nh + os.sep):
        return "~" + p[len(home):]
    return p


class DiskApi:
    def drives(self):
        out = []
        for d in ds.drives():
            try:
                u = shutil.disk_usage(d)
            except OSError:
                continue
            out.append({"root": d, "free": u.free, "total": u.total,
                        "sys": d == ds.system_drive() or (sys.platform != "win32" and d == HOME)})
        return out

    def fast_info(self):
        return {"win": sys.platform == "win32", "admin": is_admin() or self._elev.ready}

    def elevate(self):
        return is_admin() or self._elev.start()

    def open_path(self, path, select=False):
        open_path(path, select)

    def disk_scan(self, root, fast):
        with (getattr(self, "_disk_lock", None) or nullcontext()):
            self._stop_disk = False
            t0 = time.time()
            helper = fast and not is_admin() and self._elev.ready
            fast = fast and (helper or mft.supported(root))
            unit = "bản ghi MFT" if fast else "tệp"

            def progress(path, n):
                self._emit({"t": "disk", "text": f"Đang quét {n:,} {unit} · {int(time.time() - t0)}s · {_short(path)}"}, 0.15)

            stop = lambda: self._stop_disk
            tree = None
            try:
                if helper:
                    m = self._elev.call({"cmd": "scan", "root": root}, progress)
                    if m["t"] == "stopped":
                        return None
                    tree = tree_from(m["tree"]) if m["t"] == "done" else None
                elif fast:
                    tree = mft.scan_mft(root, progress, stop)
                tree = tree or ds.scan_disk(root, progress, stop)
            except InterruptedError:
                return None
            except OSError:
                tree = ds.scan_disk(root, progress, stop)
            sugg = dr.suggestions(tree)
            with (getattr(self, "_lock", None) or nullcontext()):
                self._tree, self._sugg = tree, sugg
            return {"root": tree.root, "scanned": tree.scanned, "used": tree.used, "secs": time.time() - t0,
                    "stopped": self._stop_disk, "sel": {s.path: s.size for s in sugg if s.deletable and s.default}}

    def disk_cancel(self):
        self._stop_disk = True
        if self._elev.ready:
            self._elev.cancel()

    def disk_sugg(self):
        with (getattr(self, "_lock", None) or nullcontext()):
            sugg = list(self._sugg or [])
        pins = load_pins()
        groups = {}
        for s in sugg:
            groups.setdefault(s.rule.group, []).append(s)
        return [{"group": g, "total": sum(s.size for s in groups[g]), "can": sum(s.size for s in groups[g] if s.deletable),
                 "rows": [{"path": s.path, "name": _short(s.path), "size": s.size, "note": s.note,
                           "deletable": s.deletable, "file": s.is_file,
                           "tier": classify_path_tier(s.path, s.rule.group, s.deletable, s.default),
                           "pinned": is_user_protected(s.path, pins)[0]} for s in groups[g][:GROUP_ROWS]]}
                for g in dr.GROUP_ORDER if g in groups]

    def disk_dir(self, path):
        with (getattr(self, "_lock", None) or nullcontext()):
            t = self._tree
        if not t:
            return {"path": path or "", "name": _short(path or ""), "total": 0, "parent": "", "rows": []}
        if path not in t.sizes:
            path = t.root
        pins = load_pins()
        rows = [{"path": k, "name": os.path.basename(k.rstrip("\\/")) or k, "size": t.sizes[k], "kids": k in t.kids,
                 "note": dr.hint(k), "deletable": dr.can_delete(k, manual=True),
                 "pinned": is_user_protected(k, pins)[0]} for k in t.kids.get(path, [])[:MAX_ROWS]]
        own = t.files_here.get(path, 0)
        if own >= 1024 ** 2:
            rows.append({"path": "", "name": "Tệp nằm trực tiếp trong thư mục này", "size": own})
        if path == t.root and os.path.ismount(t.root) and t.used - t.scanned > 1024 ** 3:
            rows.append({"path": "", "name": "Không đọc được (System Volume Information, quyền admin...)",
                         "size": t.used - t.scanned})
        parent = "" if path == t.root else os.path.dirname(path.rstrip("\\/"))
        return {"path": path, "name": _short(path), "total": t.sizes.get(path, 0),
                "parent": parent if not parent or parent in t.sizes else t.root, "rows": rows}

    def disk_big(self):
        with (getattr(self, "_lock", None) or nullcontext()):
            t = self._tree
        if not t:
            return []
        files = t.big_files[:MAX_ROWS]
        dup = Counter(s for s, _, _ in files)
        pins = load_pins()
        return [{"path": p, "name": _short(p), "size": s, "file": True, "deletable": dr.can_delete(p, manual=True),
                 "pinned": is_user_protected(p, pins)[0],
                 "note": ("Có thể trùng (cùng dung lượng) · " if dup[s] > 1 else "")
                 + (dr.hint(p) or "sửa " + time.strftime("%d/%m/%Y", time.localtime(m)))} for s, p, m in files]

    def disk_risk(self, sizes, use_trash):
        risks = {}
        volume_totals = Counter()
        for target_path, byte_size in sizes.items():
            warning = assess_path_risk(target_path)
            drive_key = os.path.splitdrive(target_path)[0]
            volume_totals[drive_key] += byte_size
            cap = recycle_bin_capacity(target_path) if use_trash else -1
            if 0 <= cap < byte_size:
                overflow_msg = (
                    f"Lớn hơn Thùng rác ({format_size(cap)}), Windows sẽ xoá vĩnh viễn"
                    if cap
                    else "Thùng rác ổ này đang tắt, sẽ xoá vĩnh viễn"
                )
                warning = f"{warning} · {overflow_msg}" if warning else overflow_msg
            if warning:
                risks[target_path] = warning

        for drive_key, sum_bytes in volume_totals.items():
            cap = recycle_bin_capacity(drive_key + os.sep) if use_trash else -1
            if 0 < cap < sum_bytes:
                risks[""] = (
                    f"Tổng {format_size(sum_bytes)} lớn hơn Thùng rác ổ {drive_key} "
                    f"({format_size(cap)}): Windows sẽ xoá vĩnh viễn phần cũ nhất trong Thùng rác cho vừa"
                )
        return risks

    def disk_delete(self, paths, manual, use_trash=False):
        if not isinstance(paths, (list, tuple, set)):
            raise TypeError("paths must be a list")
        with (getattr(self, "_disk_lock", None) or nullcontext()):
            self._stop_disk = False
            top = ds.top_level(paths)
            done, failed = dr.delete_paths(
                top,
                lambda i, p: self._emit({"t": "disk", "text": f"Đang xoá {i + 1}/{len(top)}: {_short(p)}"}, 0.1),
                manual,
                lambda: self._stop_disk,
                use_trash=use_trash,
            )
            with (getattr(self, "_lock", None) or nullcontext()):
                if self._tree:
                    for p in done:
                        ds.forget(self._tree, p)
                    self._sugg = dr.suggestions(self._tree)
            return {"done": done, "failed": failed, "stopped": self._stop_disk}
