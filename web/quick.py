"""Dọn nhanh: quét, dọn, xem chi tiết."""

import os
from contextlib import nullcontext

from core.scanner import CategoryScanResult
from core.vibe_guards import classify_rule_tier


def _row(c: CategoryScanResult, done: bool = False) -> dict:
    r = c.rule
    return {"id": r.id, "name": r.name, "group": r.group, "def": r.default_selected, "size": c.total_size,
            "count": c.file_count, "items": len(c.items), "done": done, "error": c.error_message or "",
            "tier": classify_rule_tier(r.id)}


class QuickApi:
    def rules(self):
        with (getattr(self, "_lock", None) or nullcontext()):
            return [_row(c) for c in self._res.values()]

    def scan(self):
        with (getattr(self, "_scan_lock", None) or nullcontext()):
            def done(c):
                with (getattr(self, "_lock", None) or nullcontext()):
                    self._res[c.rule.id] = c
                self._emit({"t": "cat", "cat": _row(c, True)})

            self._scanner.scan(progress_cb=lambda name, _p: self._emit({"t": "status", "text": f"Đang quét: {name}"}, 0.1),
                               category_done_cb=done)
            return self._scanner.is_cancelled

    def clean(self, ids):
        if not isinstance(ids, (list, tuple, set)):
            raise TypeError("ids must be a list")
        with (getattr(self, "_scan_lock", None) or nullcontext()):
            with (getattr(self, "_lock", None) or nullcontext()):
                res = list(self._res.values())
            for r in res:
                r.selected = r.rule.id in ids

            def prog(i, n, path):
                self._emit({"t": "progress", "ratio": i / n if n else 0,
                            "text": f"Đang xoá ({i:,}/{n:,}): {os.path.basename(path) or path}"}, 0.08)

            s = self._cleaner.clean(res, progress_cb=prog)
            return {k: s[k] for k in ("freed_bytes", "deleted_files", "skipped_files")}

    def cancel(self):
        self._scanner.cancel()
        self._cleaner.cancel()

    def items(self, rid):
        with (getattr(self, "_lock", None) or nullcontext()):
            cat = self._res.get(rid)
            cat_items = list(cat.items) if cat else []
        g = {}
        for i in cat_items:
            named = i.display_name != os.path.basename(i.path)
            k = g.setdefault(i.display_name if named else i.path, {"path": i.path, "name": i.display_name, "size": 0, "n": 0})
            k["size"] += i.size
            k["n"] += 1
        out = sorted(g.values(), key=lambda x: -x["size"])[:300]
        for x in out:
            x["path"] = x["path"] if x["n"] == 1 else f"{x['n']} file"
        return out
