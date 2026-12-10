"""API Vibecoding Lab: worktree, package store, DerivedData, pins, dry-run & disk pressure."""

import os
import shutil
from contextlib import nullcontext

from core.common import IS_MAC, on_rmtree_error
from core.disk_scan import system_drive
from core.safety import is_safe_target
from core.vibe_guards import (
    is_user_protected,
    load_pins,
    load_settings,
    norm_pin,
    save_pins,
    save_settings,
)
from core.vibe_report import build_dry_run_report, eval_disk_pressure
from core.vibe_stores import (
    prune_package_store,
    scan_docker_compose_orphans,
    scan_package_stores,
    scan_xcode_derived_data,
)
from core.vibe_worktrees import (
    default_workspace_roots,
    prune_worktree_metadata,
    remove_clean_worktree,
    scan_git_worktrees,
)


def _clean_roots(roots) -> list[str]:
    out, seen = [], set()
    for r in roots:
        if not isinstance(r, str) or not r.strip():
            continue
        ab = os.path.abspath(os.path.expanduser(r.strip()))
        np = norm_pin(ab)
        if np not in seen and os.path.isdir(ab):
            seen.add(np)
            out.append(ab)
    return out


class VibeApi:
    def vibe_roots(self, roots=None):
        with (getattr(self, "_lock", None) or nullcontext()):
            data = load_settings()
            if roots is not None:
                if not isinstance(roots, list):
                    raise TypeError("roots must be a list")
                cleaned = _clean_roots(roots)
                data["vibe_roots"] = cleaned
                save_settings(data)
                return cleaned
            saved = data.get("vibe_roots")
            return _clean_roots(saved) if isinstance(saved, list) and saved else default_workspace_roots()

    def vibe_workbench(self, roots=None, force=False):
        active = self.vibe_roots(roots)
        worktrees = scan_git_worktrees(active)
        with (getattr(self, "_lock", None) or nullcontext()):
            self._worktrees = worktrees
        return {
            "roots": active,
            "worktrees": worktrees,
            "xcode": scan_xcode_derived_data(),
            "docker": scan_docker_compose_orphans(),
            "stores": scan_package_stores(force=bool(force)),
            "pins": load_pins(),
        }

    def worktree_prune(self, repo):
        if not isinstance(repo, str):
            raise TypeError("repo must be a string")
        return prune_worktree_metadata(repo)

    def worktree_remove(self, repo, wt_path, trash=True):
        if not isinstance(repo, str) or not isinstance(wt_path, str):
            raise TypeError("repo and wt_path must be strings")
        return remove_clean_worktree(repo, wt_path, bool(trash))

    def xcode_delete(self, path, trash=True):
        if not IS_MAC or not isinstance(path, str) or not path:
            return {"ok": False, "msg": "Đường dẫn Xcode DerivedData không hợp lệ."}
        base = os.path.join(os.path.expanduser("~"), "Library", "Developer", "Xcode", "DerivedData")
        ab_path, ab_base = os.path.abspath(path), os.path.abspath(base)
        if os.path.normcase(os.path.dirname(ab_path)) != os.path.normcase(ab_base) or os.path.islink(ab_path) or not is_safe_target(ab_path, [ab_base]):
            return {"ok": False, "msg": "Chỉ được phép xoá thư mục con trực tiếp trong DerivedData."}
        prot, why = is_user_protected(ab_path)
        if prot:
            return {"ok": False, "msg": f"Bị chặn: {why}"}
        try:
            if trash:
                from send2trash import send2trash
                send2trash(ab_path)
                return {"ok": True, "msg": f"Đã chuyển {os.path.basename(ab_path)} vào Thùng rác."}
            shutil.rmtree(ab_path, onerror=on_rmtree_error)
            return {"ok": True, "msg": f"Đã xoá {os.path.basename(ab_path)}."}
        except OSError as e:
            return {"ok": False, "msg": str(e)}

    def store_prune(self, tool):
        if not isinstance(tool, str):
            raise TypeError("tool must be a string")
        return prune_package_store(tool)

    def pins_list(self):
        return load_pins()

    def pin_add(self, path):
        if not isinstance(path, str) or not path.strip():
            raise TypeError("path must be a non-empty string")
        expanded = os.path.expanduser(path.strip())
        if not os.path.isabs(expanded):
            raise ValueError("Vui lòng nhập đường dẫn tuyệt đối (VD: /Users/... hoặc ~/...)")
        with (getattr(self, "_lock", None) or nullcontext()):
            pins = load_pins()
            pins.append(expanded)
            return save_pins(pins)

    def pin_remove(self, path):
        if not isinstance(path, str):
            raise TypeError("path must be a string")
        target = norm_pin(path)
        with (getattr(self, "_lock", None) or nullcontext()):
            pins = [p for p in load_pins() if norm_pin(p) != target]
            return save_pins(pins)

    def dry_run_report(self, fmt="json"):
        with (getattr(self, "_lock", None) or nullcontext()):
            res = list(self._res.values())
            sugg = list(self._sugg or [])
            worktrees = list(getattr(self, "_worktrees", None) or [])
        report = build_dry_run_report(res, sugg, worktrees, load_pins(), system_drive())
        return report["markdown"] if fmt == "markdown" else report

    def disk_pressure(self, config=None):
        with (getattr(self, "_lock", None) or nullcontext()):
            data = load_settings()
            if isinstance(config, dict):
                cur = dict(data.get("disk_pressure") or {})
                if "enabled" in config:
                    cur["enabled"] = bool(config["enabled"])
                if "threshold_pct" in config:
                    cur["threshold_pct"] = max(1, min(90, int(config["threshold_pct"])))
                if "threshold_gb" in config:
                    cur["threshold_gb"] = max(1, min(500, int(config["threshold_gb"])))
                data["disk_pressure"] = cur
                save_settings(data)
            cfg = data.get("disk_pressure")
        return eval_disk_pressure(system_drive(), cfg)
