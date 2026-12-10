"""Ứng dụng, Tình trạng ổ cứng, Docker, cập nhật."""

import os
import sys
from contextlib import nullcontext
from dataclasses import asdict

from core import apps, health, update
from core.icons import icon_url
from core.common import is_admin, open_path, IS_WIN

DOCKER_VHDX = os.path.expandvars(r"%LOCALAPPDATA%\Docker\wsl\disk\docker_data.vhdx")


class SystemApi:
    def apps_list(self):
        found = apps.unused_apps(apps.installed_apps())[:80]
        with (getattr(self, "_lock", None) or nullcontext()):
            self._apps = found
        return [{"i": i, "name": a.name, "size": a.size, "last": a.last_used} for i, a in enumerate(found)]

    def app_icons(self):
        with (getattr(self, "_lock", None) or nullcontext()):
            snap = list(self._apps)
        return [icon_url(a.icon or a.location, a.location) for a in snap]

    def apps_uninstall(self, i):
        with (getattr(self, "_lock", None) or nullcontext()):
            if isinstance(i, bool) or not isinstance(i, int) or i < 0 or i >= len(self._apps):
                return {"ok": False, "msg": "Danh sách ứng dụng đã thay đổi, vui lòng làm mới."}
            a = self._apps[i]
        try:
            return {"ok": True, "msg": apps.uninstall(a), "reload": sys.platform == "darwin"}
        except Exception as e:
            return {"ok": False, "msg": f"Không gỡ được {a.name}: {e}"}

    def health(self):
        admin = is_admin()
        m = self._elev.call({"cmd": "health"}) if not admin and self._elev.ready else {}
        disks = [health.Disk(**d) for d in m["disks"]] if m.get("t") == "done" else health.disks()
        out = []
        for d in disks:
            level, issues = d.verdict()
            out.append({**asdict(d), "pct": d.health_pct, "smart": d.has_smart, "level": level, "issues": issues})
        return {"disks": out, "vols": [{"root": r, "total": t, "free": f} for r, t, f in health.volumes()],
                "os": sys.platform, "admin": admin or m.get("t") == "done"}

    def open_license(self):
        base = getattr(sys, "_MEIPASS", None)
        p = os.path.join(base, "notices", "LICENSE.txt") if base else \
            os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "LICENSE")
        if getattr(self, "_headless", False):
            try:
                with open(p, encoding="utf-8") as f:
                    return f.read()
            except OSError:
                return ""
        try:
            if os.path.isfile(p):
                open_path(p)
        except OSError:
            pass

    def app_info(self):
        return {
            "name": "TQD-Cleaner",
            "version": update.VERSION,
            "os": sys.platform,
            "license": "MIT",
            "repo_url": os.environ.get("TQD_CLEANER_REPO_URL", "https://github.com/abm-dungtq/tqd-cleaner"),
            "author": {
                "name": "DũngTQ",
                "phone": "0976202028",
                "website": "Tqd.me",
                "url": "https://tqd.me",
            },
        }

    def docker(self):
        return IS_WIN and os.path.exists(DOCKER_VHDX)

    def docker_compact(self):
        if not IS_WIN:
            return
        base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        os.startfile(os.path.join(base, "compact_docker.bat"))

    def update_check(self):
        upd = update.latest()
        with (getattr(self, "_lock", None) or nullcontext()):
            self._upd = upd
        return upd and upd["version"]

    def update_install(self):
        with (getattr(self, "_lock", None) or nullcontext()):
            upd = self._upd
        if not upd:
            return "Chưa có thông tin bản cập nhật."
        try:
            path = update.download(upd, lambda r: self._emit({"t": "update", "ratio": r}, 0.2))
        except OSError as e:
            return str(e)
        self._elev.close()
        update.install_on_exit(path)
        if self._win:
            self._win.destroy()
