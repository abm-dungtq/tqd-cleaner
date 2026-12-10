"""Pre-delete risk assessment and recycle bin quota lookup for manual cleanup."""

import os
import re
import sys
from typing import List, Tuple

from .disk_rules import rule_for


def _norm(path: str) -> str:
    return os.path.normcase(os.path.abspath(path))


_HOME = _norm(os.path.expanduser("~"))
_USERS_PARENT = os.path.dirname(_HOME)
_LOCAL = os.environ.get("LOCALAPPDATA", "")
_APPDATA = os.environ.get("APPDATA", "")

_APP_DATA_ROOTS = [_norm(p) for p in (
    _APPDATA,
    _LOCAL,
    os.path.join(_HOME, "AppData", "LocalLow"),
    os.path.join(_HOME, "Library"),
) if p]

_BROWSER_WARNING = "Hồ sơ trình duyệt: mất mật khẩu, dấu trang, lịch sử"
_PROTECTED_HINTS: List[Tuple[str, str]] = [
    (_norm(os.path.join(base, *parts)), msg)
    for base, parts, msg in (
        (_LOCAL, ("Google", "Chrome", "User Data"), _BROWSER_WARNING),
        (_LOCAL, ("CocCoc", "Browser", "User Data"), _BROWSER_WARNING),
        (_LOCAL, ("BraveSoftware", "Brave-Browser", "User Data"), _BROWSER_WARNING),
        (_APPDATA, ("Mozilla", "Firefox"), _BROWSER_WARNING),
        (_HOME, ("Library", "Application Support", "Google", "Chrome"), _BROWSER_WARNING),
        (_HOME, (".ssh",), "Khoá bảo mật SSH"),
        (_HOME, (".gnupg",), "Khoá mã hoá GPG"),
        (_HOME, (".aws",), "Thông tin xác thực AWS"),
        (_HOME, (".kube",), "Cấu hình cụm Kubernetes"),
        (_LOCAL, ("Docker",), "Dữ liệu Docker: mất toàn bộ image, container, volume"),
    )
    if base
]

_PERSONAL_TOP = frozenset({"desktop", "documents", "pictures", "music", "videos", "movies"})
_CLOUD_TOP = re.compile(r"onedrive|dropbox|google drive|icloud ?drive", re.IGNORECASE)


def assess_path_risk(path: str) -> str:
    """Return a concise risk warning string when manually deleting a sensitive path."""
    matched_rule = rule_for(path)
    if matched_rule and matched_rule.deletable:
        return ""

    norm_target = _norm(path)
    for guarded_path, warning in _PROTECTED_HINTS:
        if (
            norm_target == guarded_path
            or norm_target.startswith(guarded_path + os.sep)
            or guarded_path.startswith(norm_target + os.sep)
        ):
            return warning

    if matched_rule:
        return f"TQD-Cleaner không khuyên xoá: {matched_rule.text}"

    if os.path.basename(norm_target) == ".git" or os.path.isdir(os.path.join(path, ".git")):
        return "Kho mã nguồn (.git): mất code và lịch sử chưa đẩy lên"

    if norm_target.startswith(_HOME + os.sep):
        first_seg = norm_target[len(_HOME) + 1:].split(os.sep)[0].lower()
        if _CLOUD_TOP.match(first_seg):
            return "Thư mục đồng bộ đám mây: xoá ở đây là xoá luôn trên mây"
        if first_seg in _PERSONAL_TOP:
            return "Dữ liệu cá nhân (tài liệu, ảnh, video…)"
    elif norm_target.startswith(_USERS_PARENT + os.sep):
        return "Dữ liệu của tài khoản khác trên máy"

    if any(norm_target.startswith(app_dir + os.sep) for app_dir in _APP_DATA_ROOTS):
        return "Dữ liệu ứng dụng (cài đặt, tài khoản): app có thể mất dữ liệu hoặc lỗi"
    return ""


def recycle_bin_capacity(path: str) -> int:
    """Return Windows Recycle Bin max bytes for target drive; 0 disabled; -1 unknown."""
    if sys.platform != "win32":
        return -1
    import ctypes
    import winreg

    drive_root = os.path.splitdrive(path)[0] + "\\"
    buf = ctypes.create_unicode_buffer(64)
    if not ctypes.windll.kernel32.GetVolumeNameForVolumeMountPointW(drive_root, buf, 64):
        return -1
    raw = buf.value
    start, end = raw.find("{"), raw.find("}")
    if start < 0 or end <= start:
        return -1
    guid = raw[start:end + 1]
    reg_path = rf"Software\Microsoft\Windows\CurrentVersion\Explorer\BitBucket\Volume\{guid}"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, reg_path) as key:
            if winreg.QueryValueEx(key, "NukeOnDelete")[0]:
                return 0
            return int(winreg.QueryValueEx(key, "MaxCapacity")[0]) * (1024 ** 2)
    except OSError:
        return -1


def _run_selfcheck() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    j = os.path.join
    assert "cá nhân" in assess_path_risk(j(_HOME, "Documents", "doc.txt"))
    assert "mây" in assess_path_risk(j(_HOME, "OneDrive - Work", "notes"))
    assert "khác" in assess_path_risk(j(_USERS_PARENT, "someone", "Desktop"))
    assert assess_path_risk(j(_HOME, "Downloads", "archive.zip")) == ""
    assert "SSH" in assess_path_risk(j(_HOME, ".ssh"))
    if _LOCAL:
        assert "Docker" in assess_path_risk(j(_LOCAL, "Docker", "wsl"))
        assert "trình duyệt" in assess_path_risk(j(_LOCAL, "Google"))
    if _APPDATA:
        assert "ứng dụng" in assess_path_risk(j(_APPDATA, "SampleApp"))
    mb = recycle_bin_capacity(os.path.expanduser("~")) // (1024 ** 2)
    print(f"selfcheck path_risk: ok · bin_cap={mb} MB")


if __name__ == "__main__":
    _run_selfcheck()
