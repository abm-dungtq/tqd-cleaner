"""App đã cài và app lâu không dùng (Windows: registry Uninstall + UserAssist; macOS: apps_mac)."""

import os
import re
import sys
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

IS_WIN = sys.platform == "win32"
if IS_WIN:
    import winreg
    import codecs
    import struct


def _reg_values(hive, path) -> List[Tuple[str, object]]:
    try:
        k = winreg.OpenKey(hive, path)
    except OSError:
        return []
    vals = []
    i = 0
    while True:
        try:
            n, v, _ = winreg.EnumValue(k, i)
        except OSError:
            break
        vals.append((n, v))
        i += 1
    return vals


@dataclass
class InstalledApp:
    name: str
    size: int
    location: str
    uninstall: str
    installed: Optional[float] = None
    last_used: Optional[float] = None
    icon: str = ""


_KNOWN_FOLDERS = {
    "{6D809377-6AF0-444B-8957-A3773F02200E}": os.environ.get("ProgramW6432", os.environ.get("ProgramFiles", "")),
    "{7C5A40EF-A0FB-4BFC-874A-C0F2E0B9FA8E}": os.environ.get("ProgramFiles(x86)", ""),
    "{F38BF404-1D43-42F2-9305-67DE0B28FC23}": os.environ.get("WINDIR", ""),
    "{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}": os.path.join(os.environ.get("WINDIR", ""), "System32"),
}
_VER_RE = re.compile(r"[\s\-_]*\(?v?\d+(\.\d+)+[\w\.\-]*\)?|\s*\((x64|x86|64-bit|32-bit)\)", re.I)
_NOISE_RE = re.compile(r"redistributable|runtime|sdk|driver|\.net|update|hotfix|visual c\+\+|webview|"
                       r"vc_redist|directx|framework|bootstrapper|targeting pack|host", re.I)


def _norm_name(s: str) -> str:
    return _VER_RE.sub("", s).strip().lower()


def _user_assist() -> List[Tuple[str, float]]:
    """(tên/đường dẫn đã giải mã, lần mở cuối) từ lịch sử Explorer."""
    out = []
    base = r"Software\Microsoft\Windows\CurrentVersion\Explorer\UserAssist"
    try:
        root = winreg.OpenKey(winreg.HKEY_CURRENT_USER, base)
        n_sub = winreg.QueryInfoKey(root)[0]
    except OSError:
        return out
    for i in range(n_sub):
        for name, data in _reg_values(root, winreg.EnumKey(root, i) + r"\Count"):
            if not isinstance(data, bytes) or len(data) < 68:
                continue
            ft = struct.unpack_from("<Q", data, 60)[0]
            if not ft:
                continue
            path = codecs.decode(name, "rot13")
            for guid, real in _KNOWN_FOLDERS.items():
                if path.startswith(guid) and real:
                    path = real + path[len(guid):]
            out.append((path.lower(), ft / 1e7 - 11644473600))
    return out


def installed_apps() -> List[InstalledApp]:
    if sys.platform == "darwin":
        from .apps_mac import mac_apps
        return mac_apps()
    if not IS_WIN:
        return []
    keys = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    ua = _user_assist()
    ua_names = [(os.path.basename(p), t) for p, t in ua]
    apps: Dict[str, InstalledApp] = {}
    for hive, path in keys:
        try:
            root = winreg.OpenKey(hive, path)
            n_sub = winreg.QueryInfoKey(root)[0]
        except OSError:
            continue
        for i in range(n_sub):
            try:
                k = winreg.OpenKey(root, winreg.EnumKey(root, i))
            except OSError:
                continue
            v = dict(_reg_values(k, ""))
            name = v.get("DisplayName")
            un = v.get("UninstallString")
            if not name or not un or v.get("SystemComponent") == 1 or v.get("ParentKeyName") or _NOISE_RE.search(name):
                continue
            loc = str(v.get("InstallLocation") or "").strip('" ').rstrip("\\").lower()
            icon = str(v.get("DisplayIcon") or "").split(",")[0].strip('" ').lower()
            exe = os.path.basename(icon) if icon.endswith(".exe") else ""
            nm = _norm_name(name)
            last = None
            for p, t in ua:
                if (len(loc) > 3 and p.startswith(loc + "\\")) or (exe and p.endswith("\\" + exe)):
                    last = max(last or 0, t)
            for base, t in ua_names:
                if base.endswith(".lnk") and _norm_name(base[:-4]) == nm:
                    last = max(last or 0, t)
            size = int(v.get("EstimatedSize") or 0) * 1024
            inst = _parse_install_date(v.get("InstallDate"))
            prev = apps.get(name)
            if prev is None or size > prev.size:
                apps[name] = InstalledApp(name, size, loc, str(un), inst, last, str(v.get("DisplayIcon") or un))
    return list(apps.values())


def _parse_install_date(s) -> Optional[float]:
    try:
        return time.mktime(time.strptime(str(s), "%Y%m%d"))
    except (ValueError, TypeError, OverflowError):
        return None


def unused_apps(apps: List[InstalledApp], days: int = 60) -> List[InstalledApp]:
    """App mở lần cuối > days ngày, hoặc không thấy mở và cài > days ngày. Lớn trước."""
    cutoff = time.time() - days * 86400
    out = [a for a in apps if (a.last_used and a.last_used < cutoff) or
           (not a.last_used and a.installed and a.installed < cutoff)]
    return sorted(out, key=lambda a: -a.size)


def uninstall(app: InstalledApp) -> str:
    """Mac: chuyển .app vào Thùng rác. Windows: mở trình gỡ của app. Lỗi thì raise."""
    if sys.platform == "darwin":
        from send2trash import send2trash
        send2trash(app.location)
        return f"Đã chuyển {app.name} vào Thùng rác."
    cmd = app.uninstall.strip()
    if cmd.startswith('"'):
        exe, _, args = cmd[1:].partition('"')
    else:
        i = cmd.lower().find(".exe")
        exe, args = (cmd[:i + 4], cmd[i + 4:]) if i > 0 else (cmd, "")
    os.startfile(exe, "open", args.strip())
    return f"Đã mở trình gỡ {app.name}."


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    found = installed_apps()
    assert found, "không đọc được danh sách app"
    for a in unused_apps(found)[:15]:
        lu = time.strftime("%d/%m/%Y", time.localtime(a.last_used)) if a.last_used else "chưa thấy mở"
        print(f"{a.size / 1024 ** 3:6.2f} GB  {lu:>12}  {a.name}")
