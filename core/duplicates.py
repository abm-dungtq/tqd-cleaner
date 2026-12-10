"""File trùng trong thư mục cá nhân: cùng dung lượng → cùng mẫu băm → cùng SHA-256 cả file.
Chỉ xoá bản lộn xộn (nằm ngay trong Downloads/Desktop, hoặc tên kiểu "x (1)", "x - Copy"), giữ bản trong
thư mục có tổ chức: file trùng bên trong app/project (ffmpeg.exe, model...) thì không đụng.
Trước khi xoá so lại từng byte với bản giữ (cleaner), nên mẫu băm có trùng nhầm cũng không mất dữ liệu."""

import os
import re
import hashlib
from typing import Dict, List, Tuple

from .common import CleanItem

MIN_SIZE = 1024 ** 2
_PERSONAL = ("Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos", "Movies")
_SKIP_DIRS = {"node_modules", "target", "venv", "__pycache__", "site-packages", "build", "dist"}
_SKIP_ATTR = 0x400 | 0x1000 | 0x40000 | 0x400000  # link, file đám mây chưa tải về
_SAMPLE = 64 * 1024
_TEMP_EXT = (".tmp", ".temp", ".part", ".partial", ".crdownload", ".download")
_COPY_RE = re.compile(r"(\s*\(\d+\)|\s*-\s*(copy|bản sao)(\s*\(\d+\))?)$", re.I)


def bases() -> List[str]:
    home = os.path.expanduser("~")
    return [p for p in (os.path.join(home, d) for d in _PERSONAL) if os.path.isdir(p)]


def in_bases(path: str) -> bool:
    n = os.path.normcase(os.path.abspath(path))
    return any(n.startswith(os.path.normcase(b) + os.sep) for b in bases())


def _walk(base: str, out: List[Tuple[int, str, float]]):
    stack = [base]
    while stack:
        try:
            with os.scandir(stack.pop()) as it:
                entries = list(it)
        except OSError:
            continue
        if any(e.name == ".git" for e in entries):
            continue  # repo code: file trùng là bình thường
        for e in entries:
            try:
                st = e.stat(follow_symlinks=False)
            except OSError:
                continue
            if getattr(st, "st_file_attributes", 0) & _SKIP_ATTR:
                continue
            if e.is_dir(follow_symlinks=False):
                if e.name not in _SKIP_DIRS and not e.name.startswith("."):
                    stack.append(e.path)
            elif st.st_size >= MIN_SIZE and not e.name.lower().endswith(_TEMP_EXT):
                out.append((st.st_size, e.path, st.st_mtime))


def _loose(path: str) -> bool:
    home = os.path.expanduser("~")
    d = os.path.normcase(os.path.dirname(path))
    return d in (os.path.normcase(os.path.join(home, "Downloads")), os.path.normcase(os.path.join(home, "Desktop")))


def _is_copy(path: str) -> bool:
    return bool(_COPY_RE.search(os.path.splitext(os.path.basename(path))[0]))


def _sample(path: str, size: int) -> bytes:
    h = hashlib.blake2b(digest_size=16)
    with open(path, "rb") as f:
        for off in (0, size // 2, max(0, size - _SAMPLE)):
            f.seek(off)
            h.update(f.read(_SAMPLE))
    return h.digest()


def full_sha256(path: str) -> bytes:
    """Stream full-file SHA-256 in 256 KiB blocks to verify candidate matches."""
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(262144)
            if not chunk:
                break
            digest.update(chunk)
    return digest.digest()


def partition_candidates(entries: list, key_fn) -> list:
    """Group candidate tuples by key_fn(path), discarding groups of size < 2."""
    buckets: dict = {}
    for entry in entries:
        try:
            key = key_fn(entry[2])
        except OSError:
            continue
        buckets.setdefault(key, []).append(entry)
    return [bucket for bucket in buckets.values() if len(bucket) > 1]


def find_duplicates() -> List[CleanItem]:
    files: List[Tuple[int, str, float]] = []
    for b in bases():
        _walk(b, files)
    by_size: Dict[int, List[Tuple[int, str, float]]] = {}
    for f in files:
        by_size.setdefault(f[0], []).append(f)

    items: List[CleanItem] = []
    for size, group in by_size.items():
        if len(group) < 2:
            continue
        candidates, seen_inodes = [], set()
        for _, p, m in group:
            try:
                st = os.stat(p)
            except OSError:
                continue
            ino_key = (st.st_dev, st.st_ino)
            if ino_key not in seen_inodes:  # hard link: cùng một file, xoá không được gì
                seen_inodes.add(ino_key)
                candidates.append((m, len(p), p))
        sampled_groups = partition_candidates(candidates, lambda path: _sample(path, size))
        verified_groups = [
            match
            for grp in sampled_groups
            for match in partition_candidates(grp, full_sha256)
        ]
        for same in verified_groups:
            same.sort()
            paths = [p for _, _, p in same]
            drop = [p for p in paths if _loose(p) or _is_copy(p)]
            keepers = [p for p in paths if p not in drop]
            if not keepers:
                keepers = [next((p for p in drop if not _is_copy(p)), drop[0])]
                drop.remove(keepers[0])
            keep = keepers[0]
            for p in drop:
                items.append(CleanItem(path=p, size=size, category_id="duplicates", keep=keep,
                                       display_name=f"{p}   ← trùng {os.path.basename(keep)}"))
    return items


def _selfcheck():
    import shutil
    import tempfile
    from . import duplicates as me
    from .rules import RULES
    from .scanner import CategoryScanResult
    from .cleaner import Cleaner
    tmp, real = tempfile.mkdtemp(), me.bases
    me.bases = lambda: [tmp]
    try:
        os.makedirs(os.path.join(tmp, "proj"))
        data = os.urandom(2 * MIN_SIZE)

        def w(name, d):
            with open(os.path.join(tmp, "proj", name), "wb") as fh:
                fh.write(d)
        mid = data[:200_000] + b"M" + data[200_001:]  # khác ở đoạn mẫu băm không đọc: SHA phải bắt
        for name, d in [("a.bin", data), ("a (1).bin", data), ("b - Copy.bin", data), ("diff.bin", data[:-1] + b"X"),
                        ("mid (1).bin", mid),
                        ("c.wav", data[::-1]), ("c (2).wav", data[::-1])]:
            w(name, d)
        found = me.find_duplicates()  # me, không phải __main__: cleaner dùng bản trong core
        assert sorted(os.path.basename(i.path) for i in found) == ["a (1).bin", "b - Copy.bin", "c (2).wav"]
        w("c (2).wav", data[::-1][:-1] + b"Z")  # sửa sau khi quét: phải bỏ qua
        cat = CategoryScanResult(next(r for r in RULES if r.id == "duplicates"))
        cat.selected, cat.items = True, found
        s = Cleaner().clean([cat])
        assert sorted(os.listdir(os.path.join(tmp, "proj"))) == ["a.bin", "c (2).wav", "c.wav", "diff.bin", "mid (1).bin"]
        assert s["deleted_files"] == 2 and s["skipped_files"] == 1
    finally:
        me.bases = real
        shutil.rmtree(tmp)
    print("selfcheck file trùng: ok")


if __name__ == "__main__":
    import sys
    import time
    sys.stdout.reconfigure(encoding="utf-8")
    t = time.time()
    found = find_duplicates()
    print(f"{len(found)} file trùng, {sum(i.size for i in found) / 1024 ** 3:.2f} GB, {time.time() - t:.1f}s")
    for i in sorted(found, key=lambda x: -x.size)[:10]:
        print(f"{i.size / 1024 ** 2:8.1f} MB  {i.path}\n           giữ: {i.keep}")
    _selfcheck()
