"""Kiểu dữ liệu và hàm dùng chung."""

import os
import sys
import stat
import ctypes
import subprocess
from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple

IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform == "win32"
NO_WINDOW = {"creationflags": subprocess.CREATE_NO_WINDOW} if IS_WIN else {}

if IS_MAC:
    # Mở từ Finder thì PATH chỉ có /usr/bin:/bin..., không thấy docker/brew
    _extra = ["/usr/local/bin", "/opt/homebrew/bin", os.path.expanduser("~/.docker/bin"),
              "/Applications/Docker.app/Contents/Resources/bin"]
    _path = os.environ.get("PATH", "/usr/bin:/bin:/usr/sbin:/sbin").split(os.pathsep)
    os.environ["PATH"] = os.pathsep.join(_path + [p for p in _extra if p not in _path])


def disk_bytes(st: os.stat_result) -> int:
    """Dung lượng thật trên ổ: file thưa (Docker.raw) và file chỉ có trên mây (iCloud/Dropbox) không bị tính khống."""
    blocks = getattr(st, "st_blocks", None)
    return st.st_size if blocks is None else blocks * 512


def open_files() -> set:
    """macOS xoá được file đang mở (Windows thì khoá), nên phải tự bỏ qua. Trả đường dẫn thật đang mở."""
    if not IS_MAC:
        return set()
    try:
        out = subprocess.run(["lsof", "-nP", "-Fn", "-u", str(os.getuid())], capture_output=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    return {ln[1:] for ln in out.decode("utf-8", "replace").splitlines() if ln.startswith("n/")}


def is_open(path: str, opened: set) -> bool:
    return bool(opened) and os.path.realpath(path) in opened


def make_open_checker(opened: set):
    """Kiểm tra file đang mở với cache realpath theo thư mục để tránh hàng trăm ngàn syscall."""
    if not opened:
        return lambda path, is_link=False: False
    dir_cache = {}

    def check(path: str, is_link: bool = False) -> bool:
        if is_link or os.path.islink(path):
            return os.path.realpath(path) in opened
        d = os.path.dirname(path)
        rd = dir_cache.get(d)
        if rd is None:
            try:
                rd = os.path.realpath(d)
            except OSError:
                rd = d
            dir_cache[d] = rd
        return os.path.join(rd, os.path.basename(path)) in opened

    return check

if IS_WIN:
    from ctypes import wintypes

    class SHQUERYRBINFO(ctypes.Structure):
        _fields_ = [
            ('cbSize', wintypes.DWORD),
            ('i64Size', ctypes.c_int64),
            ('i64NumItems', ctypes.c_int64),
        ]

    SHERB_FLAGS = 0x00000001 | 0x00000002 | 0x00000004


@dataclass
class CleanItem:
    """Đại diện cho một tệp hoặc thư mục (như thư mục version cũ) được phát hiện."""
    path: str
    size: int
    category_id: str
    is_dir: bool = False
    display_name: str = ""
    keep: str = ""  # file trùng: bản được giữ lại

    def __post_init__(self):
        if not self.display_name:
            self.display_name = os.path.basename(self.path) or self.path


@dataclass
class CleanRule:
    """Định nghĩa một quy tắc dọn dẹp an toàn."""
    id: str
    name: str
    description: str
    group: str
    default_selected: bool
    get_bases: Callable[[], List[str]]
    is_special: bool = False
    file_patterns: Optional[List[str]] = None
    custom_scanner: Optional[Callable[[], Tuple[List[CleanItem], List[str]]]] = None
    min_age_hours: float = 0  # bỏ qua file mới sửa (tệp tạm / log app đang chạy dùng)
    tier: int = 1


def format_size(bytes_size: int) -> str:
    """Format dung lượng bytes thành chuỗi thân thiện (B, KB, MB, GB)."""
    if bytes_size < 1024:
        return f"{bytes_size} B"
    elif bytes_size < 1024 * 1024:
        return f"{bytes_size / 1024:.1f} KB"
    elif bytes_size < 1024 * 1024 * 1024:
        return f"{bytes_size / (1024 * 1024):.1f} MB"
    else:
        return f"{bytes_size / (1024 * 1024 * 1024):.2f} GB"


def dir_size(path: str) -> int:
    total = 0
    try:
        for root, _, files in os.walk(path):
            for f in files:
                try:
                    total += disk_bytes(os.stat(os.path.join(root, f), follow_symlinks=False))
                except OSError:
                    pass
    except OSError:
        pass
    return total


def on_rmtree_error(func, path, exc_info):
    """Gỡ bỏ thuộc tính Read-Only nếu gặp khi xóa thư mục phiên bản cũ."""
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except Exception:
        pass


def open_path(path: str, select: bool = False):
    if sys.platform == "win32":
        if select:
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
        else:
            os.startfile(path)
    else:
        subprocess.Popen(["open", "-R", path] if select else ["open", path])


def is_admin() -> bool:
    if sys.platform != "win32":
        return False
    import ctypes
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def relaunch_as_admin(arg: str = "--fast") -> bool:
    """Mở lại TQD-Cleaner với quyền admin (hiện popup UAC). True nếu user đồng ý."""
    import ctypes
    if getattr(sys, "frozen", False):
        exe, params = sys.executable, arg
    else:
        w = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        exe, params = (w if os.path.exists(w) else sys.executable), f'"{os.path.abspath(sys.argv[0])}" {arg}'
    return ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, os.getcwd(), 1) > 32
