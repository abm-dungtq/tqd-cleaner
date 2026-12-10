"""Báo cáo Dry-Run và đánh giá áp lực dung lượng ổ cứng (không tự động xoá)."""

import os
import shutil
from datetime import datetime, timezone
from typing import Optional

from .common import IS_MAC, format_size
from .vibe_guards import classify_path_tier, classify_rule_tier, is_ignored_by_file, is_pinned, is_user_protected, load_pins, load_settings


def eval_disk_pressure(root: str, cfg: Optional[dict] = None) -> dict:
    raw = cfg if cfg is not None else load_settings().get("disk_pressure", {})
    enabled = bool(raw.get("enabled", True)) if isinstance(raw, dict) else True
    pct_th = float(raw.get("threshold_pct", 15)) if isinstance(raw, dict) else 15.0
    gb_th = float(raw.get("threshold_gb", 30)) if isinstance(raw, dict) else 30.0
    try:
        u = shutil.disk_usage(root)
    except OSError:
        return {"enabled": enabled, "alert": False, "level": "ok", "root": root,
                "free": 0, "total": 0, "free_pct": 100.0, "threshold_pct": pct_th, "threshold_gb": gb_th}
    free_pct = (u.free * 100.0 / u.total) if u.total else 100.0
    low = enabled and (free_pct < pct_th or u.free < gb_th * (1024 ** 3))
    crit = enabled and (free_pct < max(5.0, pct_th / 2.0) or u.free < min(10.0, gb_th / 2.0) * (1024 ** 3))
    level = "critical" if crit else ("warn" if low else "ok")
    return {"enabled": enabled, "alert": low, "level": level, "root": root, "free": u.free,
            "total": u.total, "free_pct": round(free_pct, 1), "threshold_pct": pct_th, "threshold_gb": gb_th}


def build_dry_run_report(quick_results, disk_sugg=None, worktrees=None,
                         pinned=None, volume_root: Optional[str] = None) -> dict:
    pins = load_pins() if pinned is None else list(pinned)
    items, tier_totals, ign_cache = [], {1: 0, 2: 0, 3: 0}, {}

    def _prot(path: str):
        if path and os.path.basename(path.rstrip("\\/")) == ".tqdcleanerignore":
            return True, "Tệp cấu hình loại trừ (.tqdcleanerignore)"
        if is_pinned(path, pins):
            return True, "Đã ghim giữ lại"
        parent = os.path.dirname(os.path.abspath(path))
        ign = ign_cache.get(parent)
        if ign is None:
            ign = is_ignored_by_file(path)
            if not os.path.isfile(os.path.join(parent, ".tqdcleanerignore")):
                ign_cache[parent] = ign
        elif ign is False and is_ignored_by_file(path):
            ign = True
        return (True, "Bỏ qua bởi .tqdcleanerignore") if ign else (False, "")

    for cat in quick_results or []:
        if getattr(cat, "total_size", 0) <= 0 and not getattr(cat, "items", None):
            continue
        tier = classify_rule_tier(cat.rule.id)
        cat_items = getattr(cat, "items", None)
        if cat_items:
            top_cat = []
            for it in cat_items:
                prot, why = _prot(it.path)
                if not prot:
                    tier_totals[tier] += it.size
                if len(top_cat) < 60 or it.size > top_cat[-1][0]:
                    top_cat.append((it.size, it, prot, why))
                    if len(top_cat) > 60:
                        top_cat.sort(key=lambda x: -x[0])
                        top_cat.pop()
            for _, it, prot, why in top_cat:
                items.append({"path": it.path, "name": it.display_name, "group": cat.rule.group, "source": "quick",
                              "tier": tier, "size": it.size, "reason": why if prot else cat.rule.name, "pinned": prot})
        elif getattr(cat, "total_size", 0) > 0:
            tier_totals[tier] += cat.total_size
            items.append({"path": cat.rule.id, "name": cat.rule.name, "group": cat.rule.group, "source": "quick",
                          "tier": tier, "size": cat.total_size, "reason": "Mục hệ thống", "pinned": False})
    for sg in disk_sugg or []:
        if not getattr(sg, "deletable", False):
            continue
        prot, why = is_user_protected(sg.path, pins)
        tier = classify_path_tier(sg.path, sg.rule.group, sg.deletable, sg.default)
        if not prot:
            tier_totals[tier] += sg.size
        items.append({"path": sg.path, "name": os.path.basename(sg.path) or sg.path, "group": sg.rule.group,
                      "source": "deep", "tier": tier, "size": sg.size, "reason": why or sg.note, "pinned": prot})
    for wt in worktrees or []:
        if not wt.get("can_remove"):
            continue
        prot, why = is_user_protected(wt["path"], pins)
        tier = int(wt.get("tier", 2))
        if not prot:
            tier_totals[tier] += wt.get("size", 0)
        items.append({"path": wt["path"], "name": f"{wt.get('repo_name', '')} ({wt.get('branch', '')})",
                      "group": "Git Worktrees", "source": "worktree", "tier": tier, "size": wt.get("size", 0),
                      "reason": why or wt.get("reason", ""), "pinned": prot})
    items.sort(key=lambda x: (x["tier"], -x["size"]))
    reclaimable = sum(tier_totals.values())
    root = volume_root or (os.path.expanduser("~") if IS_MAC else os.environ.get("SystemDrive", "C:") + "\\")
    try:
        du = shutil.disk_usage(root)
        v_free, v_total = du.free, du.total
    except OSError:
        v_free, v_total = 0, 0
    lines = ["# Báo cáo Dry-Run TQD-Cleaner",
             f"- Tổng có thể thu hồi: **{format_size(reclaimable)}** (Tier 1: {format_size(tier_totals[1])}, "
             f"Tier 2: {format_size(tier_totals[2])}, Tier 3: {format_size(tier_totals[3])})",
             f"- Ổ `{root}` trống trước: **{format_size(v_free)}** -> dự kiến sau dọn: **{format_size(v_free + reclaimable)}**", ""]
    for it in items[:40]:
        tag = "[PIN]" if it["pinned"] else f"[T{it['tier']}]"
        lines.append(f"- {tag} `{it['path']}` ({format_size(it['size'])}) - {it['reason']}")
    return {"generated_at": datetime.now(timezone.utc).isoformat(), "items": items[:400],
            "tier_totals": {"1": tier_totals[1], "2": tier_totals[2], "3": tier_totals[3]},
            "total_reclaimable": reclaimable, "volume_root": root, "volume_free_before": v_free,
            "volume_free_after": v_free + reclaimable, "volume_total": v_total, "markdown": "\n".join(lines)}
