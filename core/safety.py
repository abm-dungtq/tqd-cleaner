"""
Safety Validator for TQD-Cleaner (Windows & macOS Cross-Platform)
Đảm bảo an toàn tuyệt đối cho hệ điều hành:
1. Cơ chế Strict Whitelist: Chỉ cho phép quét và xóa trong các thư mục rác / bản cập nhật cũ được phê duyệt trước.
2. Blacklist cứng:
   - Windows: System32, SysWOW64, WinSxS, Boot,Packages, WindowsApps và toàn bộ thư mục dữ liệu cá nhân.
   - macOS: /System, /Library, /Applications, /bin, /sbin, /usr và toàn bộ thư mục dữ liệu cá nhân (Desktop, Documents, Downloads, Pictures, Movies, Music).
3. Tối ưu hóa trước (Pre-normalized): Kiểm tra hàng chục ngàn file trong < 0.1 giây.
"""

import os
import sys
from typing import List

IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform == "win32"


class SecurityViolationError(Exception):
    """Ngoại lệ khi phát hiện hành vi truy cập hoặc xóa tệp nguy hiểm."""
    pass


RAW_FORBIDDEN_ROOTS: List[str] = []
USERPROFILE = os.path.expanduser("~")

if IS_WIN:
    windir = os.environ.get("WINDIR", r"C:\Windows")
    RAW_FORBIDDEN_ROOTS.extend([
        os.path.abspath(os.path.join(windir, "System32")),
        os.path.abspath(os.path.join(windir, "SysWOW64")),
        os.path.abspath(os.path.join(windir, "WinSxS")),
        os.path.abspath(os.path.join(windir, "Boot")),
        os.path.abspath(os.path.join(windir, "servicing")),
    ])
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        RAW_FORBIDDEN_ROOTS.extend([
            os.path.abspath(os.path.join(local, "Packages")),
            os.path.abspath(os.path.join(local, "Application Data")),
            os.path.abspath(os.path.join(local, "Microsoft", "WindowsApps")),
        ])
elif IS_MAC:
    RAW_FORBIDDEN_ROOTS.extend([
        "/System",
        "/Library",
        "/Applications",
        "/bin",
        "/sbin",
        "/usr",
        "/etc",
        "/private/etc",
        "/private/var/db",
        "/cores",
    ])

if USERPROFILE:
    for personal_dir in ["Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos", "Movies",
                         "OneDrive", "iCloud Drive", ".ssh", ".gnupg", ".aws", ".kube"]:
        RAW_FORBIDDEN_ROOTS.append(os.path.abspath(os.path.join(USERPROFILE, personal_dir)))
    if IS_MAC:
        RAW_FORBIDDEN_ROOTS.append(os.path.abspath(os.path.join(USERPROFILE, "Library", "Keychains")))

FORBIDDEN_FILENAMES = {
    "pagefile.sys",
    "hiberfil.sys",
    "swapfile.sys",
    "bootmgr",
    "ntldr",
    "ntuser.dat",
    "ntuser.dat.log",
    "usrclass.dat",
    "desktop.ini",
}


def _real_norm(path: str) -> str:
    try:
        return os.path.normcase(os.path.abspath(os.path.realpath(path)))
    except Exception:
        return str(path).lower()


def _is_link_or_junction(path: str) -> bool:
    return os.path.islink(path) or getattr(os.path, "isjunction", lambda _: False)(path)


def normalize_path(path: str) -> str:
    """Chuẩn hóa đường dẫn thực (giải quyết symlink để chống thoát whitelist)."""
    try:
        ab = os.path.abspath(path)
        if _is_link_or_junction(ab):
            ab = os.path.join(os.path.realpath(os.path.dirname(ab)), os.path.basename(ab))
        else:
            ab = os.path.realpath(ab)
        return os.path.normcase(os.path.abspath(ab))
    except Exception:
        return str(path).lower()


def has_symlink_between(base: str, path: str) -> bool:
    """Kiểm tra có thư mục cha dạng symlink nằm giữa base và path hay không."""
    ab_base = os.path.normcase(os.path.abspath(base))
    rl_base = os.path.normcase(os.path.realpath(base))
    if os.path.normcase(os.path.abspath(path)) == ab_base or os.path.normcase(os.path.realpath(path)) == rl_base:
        return False
    cur = os.path.dirname(os.path.abspath(path))
    for _ in range(64):
        nc = os.path.normcase(cur)
        if nc == ab_base or nc == rl_base:
            return False
        if IS_MAC and nc in ("/var", "/tmp"):
            return False
        if _is_link_or_junction(cur):
            return True
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return False


NORM_FORBIDDEN_ROOTS: List[str] = [normalize_path(p) for p in RAW_FORBIDDEN_ROOTS]
NORM_ROOT_DIRS = {
    _real_norm(os.environ.get("WINDIR", r"C:\Windows")),
    _real_norm(USERPROFILE) if USERPROFILE else "",
    _real_norm(os.environ.get("ProgramFiles", r"C:\Program Files")),
    _real_norm(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")),
    _real_norm("/"),
    _real_norm("/Users"),
    _real_norm("/Applications"),
    _real_norm("/System"),
    _real_norm("/Library"),
    _real_norm(os.path.join(USERPROFILE, "Library")) if USERPROFILE else "",
}


def is_safe_target(path: str, allowed_bases: List[str]) -> bool:
    """
    Kiểm tra tính an toàn của một tệp hoặc thư mục:
    1. Không được là ổ đĩa gốc hoặc thư mục gốc hệ thống / user profile / Applications.
    2. Không nằm trong danh sách FORBIDDEN_ROOTS.
    3. Không trùng với FORBIDDEN_FILENAMES.
    4. BẮT BUỘC phải nằm bên trong (hoặc trùng với) ít nhất một mục Whitelist không qua symlink thoát ra ngoài.
    """
    if not path:
        return False

    norm_target = normalize_path(path)

    # 1. Kiểm tra ổ đĩa / thư mục gốc
    drive, rest = os.path.splitdrive(norm_target)
    if not rest.strip(r"\/") or norm_target in NORM_ROOT_DIRS:
        return False

    # 2. Kiểm tra tên tệp hệ thống
    basename = os.path.basename(norm_target).lower()
    if basename in FORBIDDEN_FILENAMES:
        return False

    # 3. Kiểm tra blacklist hệ thống
    for norm_forbidden in NORM_FORBIDDEN_ROOTS:
        if norm_target == norm_forbidden or norm_target.startswith(norm_forbidden + os.sep):
            return False

    # 4. Kiểm tra whitelist
    ab_path = os.path.abspath(path)
    for base in allowed_bases:
        ab_base = os.path.abspath(base)
        if _is_link_or_junction(ab_base):
            continue
        norm_base = _real_norm(ab_base)
        if norm_base in NORM_ROOT_DIRS:
            continue
        if (norm_target.startswith(norm_base + os.sep) or norm_target == norm_base) and not has_symlink_between(ab_base, ab_path):
            return True

    return False


def assert_safe_to_delete(path: str, allowed_bases: List[str]) -> None:
    """Ném ngoại lệ SecurityViolationError nếu đường dẫn không an toàn."""
    if not is_safe_target(path, allowed_bases):
        raise SecurityViolationError(f"CẢNH BÁO AN TOÀN: Thao tác bị chặn trên đường dẫn không an toàn: '{path}'")
