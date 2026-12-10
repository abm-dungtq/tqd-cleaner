"""App trên macOS: các .app trong /Applications, ngày mở cuối lấy từ Spotlight (kMDItemLastUsedDate).
Gỡ = chuyển .app vào Thùng rác (UI làm, qua send2trash)."""

import os
import time
import calendar
import plistlib
import subprocess
from typing import List, Optional

from .apps import InstalledApp
from .common import dir_size

ROOTS = ["/Applications", os.path.expanduser("~/Applications")]


def _bundles() -> List[str]:
    out = []
    for r in ROOTS:
        try:
            names = sorted(os.listdir(r))
        except OSError:
            continue
        for n in names:
            p = os.path.join(r, n)
            if n.endswith(".app"):
                out.append(p)
            elif os.path.isdir(p) and not n.startswith("."):
                try:
                    out += [os.path.join(p, m) for m in sorted(os.listdir(p)) if m.endswith(".app")]
                except OSError:
                    pass
    return out


def _parse_date(s: str) -> Optional[float]:
    s = s.strip()
    if not s or s == "(null)":
        return None
    try:
        return float(calendar.timegm(time.strptime(s[:19], "%Y-%m-%d %H:%M:%S")))  # mdls trả giờ UTC
    except ValueError:
        return None


def _last_used(paths: List[str]) -> List[Optional[float]]:
    vals: List[str] = []
    if paths:
        try:
            raw = subprocess.run(["mdls", "-raw", "-name", "kMDItemLastUsedDate", *paths],
                                 capture_output=True, timeout=60).stdout
            vals = raw.decode("utf-8", "replace").split("\0")
        except (OSError, subprocess.SubprocessError):
            pass
    if len(vals) < len(paths):
        vals += [""] * (len(paths) - len(vals))
    return [_parse_date(v) for v in vals[:len(paths)]]


def mac_apps() -> List[InstalledApp]:
    paths = _bundles()
    out = []
    for p, used in zip(paths, _last_used(paths)):
        try:
            with open(os.path.join(p, "Contents", "Info.plist"), "rb") as f:
                info = plistlib.load(f)
        except Exception:
            info = {}
        if str(info.get("CFBundleIdentifier", "")).startswith("com.apple."):
            continue  # app hệ thống của Apple
        try:
            st = os.stat(p)
        except OSError:
            continue
        name = info.get("CFBundleDisplayName") or info.get("CFBundleName") or os.path.basename(p)[:-4]
        out.append(InstalledApp(name=str(name), size=dir_size(p), location=p, uninstall=p,
                                installed=getattr(st, "st_birthtime", st.st_mtime), last_used=used))
    return out


def _selfcheck():
    import shutil
    import tempfile
    assert _parse_date("2026-10-10 12:34:56 +0000") == calendar.timegm((2026, 10, 10, 12, 34, 56, 0, 0, 0))
    assert _parse_date("(null)") is None and _parse_date("") is None
    tmp = tempfile.mkdtemp()
    for name, bid in [("Foo.app", "com.foo"), ("Safari.app", "com.apple.Safari"), ("Group/Bar.app", "com.bar")]:
        os.makedirs(os.path.join(tmp, name, "Contents"))
        with open(os.path.join(tmp, name, "Contents", "Info.plist"), "wb") as f:
            plistlib.dump({"CFBundleIdentifier": bid, "CFBundleName": name.split("/")[-1][:-4]}, f)
        with open(os.path.join(tmp, name, "Contents", "bin"), "wb") as f:
            f.write(b"x" * 1000)
    real = ROOTS[:]
    ROOTS[:] = [tmp]
    try:
        found = {a.name: a for a in mac_apps()}
        assert set(found) == {"Foo", "Bar"}, found
        assert found["Foo"].size > 1000 and found["Foo"].location.endswith("Foo.app")
    finally:
        ROOTS[:] = real
        shutil.rmtree(tmp)
    print("selfcheck app mac: ok")


if __name__ == "__main__":
    _selfcheck()
