"""TQD-Cleaner (pywebview + React). Chạy: python main.py [--dev | --web --port 8765]"""

import argparse
import os
import sys
import json
import time
import ctypes
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.common import IS_WIN
from core.disk_scan import system_drive
from core.rules import RULES
from core.scanner import Scanner, CategoryScanResult
from core.cleaner import Cleaner
from core.vibe_guards import load_pins
from core.vibe_report import build_dry_run_report
from web.quick import QuickApi
from web.disk import DiskApi
from web.system import SystemApi
from web.vibe import VibeApi
from web.elevated import Elevated, serve

_APP_DIR = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/Library/Application Support")
SETTINGS = os.path.join(_APP_DIR, "TQD-Cleaner", "settings.json")
BG = {"dark": "#0c0f12", "light": "#f4f3ef"}
FG = {"dark": "#f2f4f7", "light": "#121519"}


def _ref(h: str) -> int:
    return int(h[5:7] + h[3:5] + h[1:3], 16)


def _settings() -> dict:
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                return data
    except (OSError, ValueError):
        pass
    return {}


def _get_setting(key: str, default):
    return _settings().get(key, default)


def _set_setting(key: str, value):
    s = _settings()
    s[key] = value
    os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
    with open(SETTINGS, "w", encoding="utf-8") as f:
        json.dump(s, f)
    return value


class Api(QuickApi, DiskApi, SystemApi, VibeApi):
    def __init__(self):
        self._win = None
        self._lock = threading.RLock()
        self._scan_lock = threading.Lock()
        self._disk_lock = threading.Lock()
        self._scanner = Scanner()
        self._cleaner = Cleaner()
        self._res = {r.id: CategoryScanResult(r) for r in RULES}
        self._tree = self._sugg = None
        self._worktrees = []
        self._apps = []
        self._upd = None
        self._stop_disk = False
        self._elev = Elevated()
        self._last = {}
        self._headless = False
        self._sse_emit = None

    def _emit(self, e: dict, every: float = 0):
        ch = str(e.get("t", ""))
        now = time.monotonic()
        with self._lock:
            if every and now - self._last.get(ch, 0.0) < every:
                return
            self._last[ch] = now
        if self._sse_emit:
            try:
                self._sse_emit(e)
            except Exception:
                pass
        if self._win:
            try:
                payload = json.dumps(e)
                self._win.evaluate_js(f"window.tqdCleaner&&window.tqdCleaner({payload})")
            except Exception:
                pass

    def theme(self, value=None):
        with self._lock:
            if value in ("light", "dark"):
                self._caption(value)
                return _set_setting("theme", value)
            return _get_setting("theme", "dark")

    def fast_pref(self, value=None):
        with self._lock:
            if value is not None:
                return _set_setting("fast", bool(value))
            return _get_setting("fast", False)

    def _caption(self, theme: str):
        if not IS_WIN or not (self._win and self._win.native):
            return
        try:
            hwnd = self._win.native.Handle.ToInt32()
            dwm = ctypes.WinDLL("dwmapi")
            for attr, v in ((20, int(theme == "dark")), (35, _ref(BG[theme])), (36, _ref(FG[theme]))):
                dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(ctypes.c_int(v)), 4)
            opt = (ctypes.c_uint * 2)(3, 3)
            ctypes.WinDLL("uxtheme").SetWindowThemeAttribute(hwnd, 1, ctypes.byref(opt), 8)
            u = ctypes.WinDLL("user32")
            u.CreateIcon.restype = ctypes.c_void_p
            blank = u.CreateIcon(None, 16, 16, 1, 1, b"\xff" * 32, b"\0" * 32)
            u.SendMessageW(hwnd, 0x80, 0, ctypes.c_void_p(blank))
            u.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x27)
        except Exception:
            pass


def _page() -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "webui", "dist", "index.html")


def main():
    if "--helper" in sys.argv:
        i = sys.argv.index("--helper")
        return serve(int(sys.argv[i + 1]), sys.argv[i + 2])
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--dev", action="store_true")
    ap.add_argument("--web", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--allow-host", action="append", default=[])
    ap.add_argument("--port", type=int, default=8765)
    args, _ = ap.parse_known_args()
    if args.dry_run:
        results = Scanner().scan()
        report = build_dry_run_report(results, pinned=load_pins(), volume_root=system_drive())
        try:
            print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else report["markdown"])
        except BrokenPipeError:
            pass
        return
    api = Api()
    page = _page()
    if args.web:
        from web.http_bridge import serve_web
        hosts = [h.strip() for raw in args.allow_host for h in raw.split(",") if h.strip()]
        return serve_web(api, os.path.dirname(page), args.port, extra_hosts=hosts)
    if not args.dev and not os.path.isfile(page):
        print(f"Không tìm thấy {page}. Hãy chạy: cd webui && npm install && npm run build", file=sys.stderr)
        sys.exit(1)
    t = api.theme()
    import webview
    api._win = webview.create_window("TQD-Cleaner", ("http://localhost:5173" if args.dev else page) + "#" + t,
                                     js_api=api, width=1180, height=780, min_size=(900, 600), background_color=BG[t])
    api._win.events.shown += lambda: api._caption(api.theme())
    webview.start(debug=args.dev, http_server=not args.dev)


if __name__ == "__main__":
    main()
