"""Quét sâu một ổ/thư mục: cây dung lượng, file lớn nhất, danh sách ổ."""

import os
import sys
import heapq
import shutil
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

from .common import disk_bytes

IS_WIN = sys.platform == "win32"
GB = 1024 ** 3
_SKIP_ATTR = 0x400 | 0x1000 | 0x40000 | 0x400000


@dataclass
class DiskTree:
    root: str
    sizes: Dict[str, int] = field(default_factory=dict)
    kids: Dict[str, List[str]] = field(default_factory=dict)
    files_here: Dict[str, int] = field(default_factory=dict)
    big_files: List[Tuple[int, str, float]] = field(default_factory=list)
    used: int = 0
    scanned: int = 0


def _clean_root(r: str) -> str:
    drive, rest = os.path.splitdrive(r)
    if not rest.strip("\\/"):
        return (drive + os.sep) if drive else os.sep
    return r.rstrip("\\/")


def scan_disk(root: str, progress: Optional[Callable[[str, int], None]] = None,
              cancelled: Callable[[], bool] = lambda: False,
              keep_min: int = 50 * 1024 ** 2, top_files: int = 400) -> DiskTree:
    # Keep directories >= keep_min to bound tree memory
    root = _clean_root(root)
    tree = DiskTree(root=root)
    heap: List[Tuple[int, str, float]] = []
    counter = [0]
    links: set = set()  # hardlink (pnpm, Time Machine...) chỉ tính một lần

    def walk(path: str) -> int:
        total = own = 0
        subs: List[Tuple[str, int]] = []
        try:
            with os.scandir(path) as it:
                for e in it:
                    if cancelled():
                        break
                    try:
                        st = e.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    attrs = getattr(st, "st_file_attributes", 0)
                    if e.is_dir(follow_symlinks=False):
                        if attrs & 0x400 or e.is_symlink():
                            continue
                        sz = walk(e.path)
                        total += sz
                        if sz >= keep_min:
                            subs.append((e.path, sz))
                    else:
                        if attrs & _SKIP_ATTR:
                            continue
                        if st.st_nlink > 1 and not IS_WIN:
                            if (st.st_dev, st.st_ino) in links:
                                continue
                            links.add((st.st_dev, st.st_ino))
                        sz = disk_bytes(st)
                        own += sz
                        if len(heap) < top_files:
                            heapq.heappush(heap, (sz, e.path, st.st_mtime))
                        elif sz > heap[0][0]:
                            heapq.heapreplace(heap, (sz, e.path, st.st_mtime))
                        counter[0] += 1
                        if progress and counter[0] % 5000 == 0:
                            progress(path, counter[0])
        except OSError:
            pass
        total += own
        if total >= keep_min or path == root:
            tree.sizes[path] = total
            tree.files_here[path] = own
        if subs:
            tree.kids[path] = [p for p, _ in sorted(subs, key=lambda x: -x[1])]
        return total

    tree.scanned = walk(root)
    try:
        tree.used = shutil.disk_usage(root).used
    except OSError:
        tree.used = tree.scanned
    tree.big_files = sorted(heap, reverse=True)
    return tree


def system_drive() -> str:
    return (os.environ.get("SystemDrive", "C:") + "\\") if IS_WIN else "/"


def drives() -> List[str]:
    if not IS_WIN:
        return [os.path.expanduser("~")]  # Avoid counting APFS firmlinks or external /Volumes from /
    import ctypes
    k = ctypes.windll.kernel32
    mask, out = k.GetLogicalDrives(), []
    for i in range(26):
        r = f"{chr(65 + i)}:\\"
        fs = ctypes.create_unicode_buffer(32)
        if mask >> i & 1 and k.GetDriveTypeW(r) == 3 and k.GetVolumeInformationW(r, None, 0, None, None, None, fs, 32):
            if fs.value in ("NTFS", "ReFS", "exFAT"):
                out.append(r)  # bỏ ổ ảo Google Drive (FAT32)
    return out


def top_level(paths: List[str]) -> List[str]:
    """Bỏ đường dẫn nằm trong một đường dẫn khác của danh sách."""
    seen, normed = set(), []
    for p in paths:
        if not p:
            continue
        ab = os.path.abspath(p)
        nc = os.path.normcase(ab)
        if nc not in seen:
            seen.add(nc)
            normed.append((nc, ab))
    normed.sort(key=lambda x: len(x[0]))
    out_nc: List[str] = []
    out: List[str] = []
    for nc, ab in normed:
        if not any(nc == q or nc.startswith(q if q.endswith(os.sep) else q + os.sep) for q in out_nc):
            out_nc.append(nc)
            out.append(ab)
    return out


def forget(tree: DiskTree, path: str):
    """Cập nhật cây sau khi xoá path: bỏ nhánh, trừ dung lượng các thư mục cha."""
    path = _clean_root(path)
    tree_root = _clean_root(tree.root)
    is_file = path not in tree.sizes
    size = tree.sizes.get(path) or next((s for s, p, _ in tree.big_files if p == path), 0)
    pre = path + os.sep
    for k in [k for k in tree.sizes if k == path or k.startswith(pre)]:
        tree.sizes.pop(k)
        tree.kids.pop(k, None)
        tree.files_here.pop(k, None)
    tree.big_files = [f for f in tree.big_files if f[1] != path and not f[1].startswith(pre)]
    for v in tree.kids.values():
        if path in v:
            v.remove(path)
    parent = os.path.dirname(path)
    if is_file and parent in tree.files_here:
        tree.files_here[parent] -= size
    d = path
    while d != tree_root:
        nd = os.path.dirname(d)
        if nd == d:
            break
        d = nd
        if d in tree.sizes:
            tree.sizes[d] -= size
        elif d == tree_root and tree.root in tree.sizes:
            tree.sizes[tree.root] -= size
    tree.scanned -= size
    tree.used -= size
