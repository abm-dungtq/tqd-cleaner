"""Quét kiểu WizTree: đọc thẳng bảng MFT của ổ NTFS thay vì duyệt từng thư mục. Cần quyền admin."""

import os
import sys
import heapq
import shutil
import struct
from array import array
from typing import Callable, Dict, List, Optional, Tuple

from .common import is_admin
from .disk_scan import DiskTree

_U16, _U32, _U64 = struct.Struct("<H"), struct.Struct("<I"), struct.Struct("<Q")
_II = struct.Struct("<II")
_HDR = struct.Struct("<4sHH12xHHI4xQ")      # sig, usa_off, usa_cnt, attr_off, flags, used, base
_ATT = struct.Struct("<IIBB6xIH")           # type, len, non_resident, name_len, value_len, value_off
_SI = struct.Struct("<8xQ16xI")             # mtime, attributes
_NR = struct.Struct("<Q24xQ")               # start_vcn, real_size
_REF = (1 << 48) - 1
_ROOT = 5
_EPOCH = 11644473600
_CLOUD = 0x1000 | 0x400000  # file đám mây chưa tải về; 0x40000 trong MFT là EA, không phải cloud
_REPARSE = 0x400


def supported(root: str) -> bool:
    """Chỉ gốc ổ NTFS (C:\\), không phải thư mục con."""
    if sys.platform != "win32" or len(root.rstrip("\\")) != 2 or not is_admin():
        return False
    import ctypes
    fs = ctypes.create_unicode_buffer(32)
    ctypes.windll.kernel32.GetVolumeInformationW(root[:2] + "\\", None, 0, None, None, None, fs, 32)
    return fs.value == "NTFS"


def _runs(buf, p: int) -> List[Tuple[int, int]]:
    out, lcn = [], 0
    while buf[p]:
        nl, no = buf[p] & 0xF, buf[p] >> 4
        n = int.from_bytes(buf[p + 1:p + 1 + nl], "little")
        lcn += int.from_bytes(buf[p + 1 + nl:p + 1 + nl + no], "little", signed=True)
        out.append((lcn, n))
        p += 1 + nl + no
    return out


def _fixup(buf, o: int, rs: int):
    uo = _U16.unpack_from(buf, o + 4)[0]
    for k in range(1, rs // 512 + 1):
        buf[o + k * 512 - 2:o + k * 512] = buf[o + uo + 2 * k:o + uo + 2 * k + 2]


def _attrs(rec, rs: int):
    a = _U16.unpack_from(rec, 0x14)[0]
    while a < rs:
        t, ln = _II.unpack_from(rec, a)
        if t == 0xFFFFFFFF or not ln:
            return
        yield t, a
        a += ln


def _read_rec(f, off: int, rs: int, bps: int) -> bytearray:
    start = off - off % bps
    f.seek(start)
    data = f.read(-(-(off - start + rs) // bps) * bps)
    rec = bytearray(data[off - start:off - start + rs])
    _fixup(rec, 0, rs)
    return rec


def _disk_off(runs: List[Tuple[int, int]], off: int, cs: int) -> int:
    vcn, acc = off // cs, 0
    for lcn, n in runs:
        if vcn < acc + n:
            return (lcn + vcn - acc) * cs + off % cs
        acc += n
    raise ValueError("MFT record ngoài vùng đã biết")


def _mft_runs(f, mft_off: int, cs: int, rs: int, bps: int) -> Tuple[List[Tuple[int, int]], int]:
    """Các đoạn của $MFT trên đĩa; MFT phân mảnh thì phần sau nằm ở bản ghi phụ (attribute list)."""
    rec0 = _read_rec(f, mft_off, rs, bps)
    ext: Dict[int, List[Tuple[int, int]]] = {}
    total, alist = 0, None
    for t, a in _attrs(rec0, rs):
        if t == 0x20:
            alist = a
        elif t == 0x80 and rec0[a + 8]:
            vcn = _U64.unpack_from(rec0, a + 0x10)[0]
            ext[vcn] = _runs(rec0, a + _U16.unpack_from(rec0, a + 0x20)[0])
            if vcn == 0:
                total = _U64.unpack_from(rec0, a + 0x38)[0] // rs
    if alist is not None and not rec0[alist + 8]:  # Skip non-resident attribute lists
        v = alist + _U16.unpack_from(rec0, alist + 0x14)[0]
        end = v + _U32.unpack_from(rec0, alist + 0x10)[0]
        seen = set()
        while v < end:
            t, ln = _U32.unpack_from(rec0, v)[0], _U16.unpack_from(rec0, v + 4)[0]
            ref = _U64.unpack_from(rec0, v + 0x10)[0] & _REF
            if t == 0x80 and ref and ref not in seen:
                seen.add(ref)
                known = [x for k in sorted(ext) for x in ext[k]]
                r = _read_rec(f, _disk_off(known, ref * rs, cs), rs, bps)
                for t2, a2 in _attrs(r, rs):
                    if t2 == 0x80 and r[a2 + 8]:
                        ext[_U64.unpack_from(r, a2 + 0x10)[0]] = _runs(r, a2 + _U16.unpack_from(r, a2 + 0x20)[0])
            if not ln:
                break
            v += ln
    return [x for k in sorted(ext) for x in ext[k]], total


def scan_mft(root: str, progress: Optional[Callable[[str, int], None]] = None,
             cancelled: Callable[[], bool] = lambda: False,
             keep_min: int = 50 * 1024 ** 2, top_files: int = 400) -> DiskTree:
    root = root[:2] + "\\"
    with open("\\\\.\\" + root[:2], "rb", buffering=0) as f:
        boot = f.read(512)
        bps, spc = _U16.unpack_from(boot, 0x0B)[0], boot[0x0D]
        cs = bps * (spc if spc <= 128 else 1 << (256 - spc))
        cpr = struct.unpack_from("<b", boot, 0x40)[0]
        rs = cs * cpr if cpr > 0 else 1 << -cpr
        runs, n = _mft_runs(f, _U64.unpack_from(boot, 0x30)[0] * cs, cs, rs, bps)

        parent = array("q", [-1]) * n
        name: List[Optional[str]] = [None] * n
        size = array("Q", [0]) * n
        mtime = array("Q", [0]) * n
        attrs = array("I", [0]) * n
        isdir = bytearray(n)
        nsec = rs // 512
        idx, chunk = 0, max(rs, 16 * 1024 * 1024 // cs * cs)
        for lcn, cnt in runs:
            left = cnt * cs
            f.seek(lcn * cs)
            while left > 0 and idx < n:
                if cancelled():
                    raise InterruptedError
                buf = bytearray(f.read(min(chunk, left)))
                left -= len(buf)
                for o in range(0, len(buf) - rs + 1, rs):
                    i = idx
                    idx += 1
                    if i >= n:
                        break
                    sig, uo, _, a, flags, used, base = _HDR.unpack_from(buf, o)
                    if sig != b"FILE" or not flags & 1:
                        continue
                    for k in range(1, nsec + 1):
                        p, s = o + k * 512 - 2, o + uo + 2 * k
                        buf[p:p + 2] = buf[s:s + 2]
                    base &= _REF
                    tgt = base or i
                    if not base and flags & 2:
                        isdir[i] = 1
                    a += o
                    end = o + min(used, rs)
                    while a + 24 <= end:  # header thuộc tính tối thiểu 24 byte
                        t, ln, nr, nl, vlen, voff = _ATT.unpack_from(buf, a)
                        if t > 0x80 or not ln:
                            break
                        if t == 0x10:
                            mtime[tgt], attrs[tgt] = _SI.unpack_from(buf, a + voff)
                        elif t == 0x30 and name[tgt] is None:
                            v = a + voff
                            if buf[v + 0x41] != 2:
                                parent[tgt] = _U64.unpack_from(buf, v)[0] & _REF
                                name[tgt] = buf[v + 0x42:v + 0x42 + 2 * buf[v + 0x40]].decode("utf-16-le", "replace")
                        elif t == 0x80 and not nl:
                            if not nr:
                                size[tgt] += vlen
                            else:
                                vcn, real = _NR.unpack_from(buf, a + 0x10)
                                if not vcn:
                                    size[tgt] += real
                        a += ln
                if progress:
                    progress(root, idx)
    return _build(root, parent, name, size, mtime, isdir, attrs, keep_min, top_files)


def _build(root, parent, name, size, mtime, isdir, attrs, keep_min, top_files) -> DiskTree:
    n = len(parent)
    path: List[Optional[str]] = [None] * n
    path[_ROOT] = root

    def dir_path(i: int) -> Optional[str]:
        chain = []
        while path[i] is None:
            if i < 24 or not isdir[i] or attrs[i] & _REPARSE or parent[i] < 0 or parent[i] >= n:
                return None
            chain.append(i)
            i = parent[i]
        p = path[i]
        for j in reversed(chain):
            p = path[j] = os.path.join(p, name[j])
        return p

    own = array("Q", [0]) * n
    heap: List[Tuple[int, int]] = []
    for i in range(24, n):
        if isdir[i] or name[i] is None or attrs[i] & _CLOUD:
            continue
        pi = parent[i]
        if 0 <= pi < n and (path[pi] is not None or dir_path(pi) is not None):
            own[pi] += size[i]
            if len(heap) < top_files:
                heapq.heappush(heap, (size[i], i))
            elif size[i] > heap[0][0]:
                heapq.heapreplace(heap, (size[i], i))
    dirs = [i for i in range(n) if path[i] is not None or (isdir[i] and dir_path(i) is not None)]
    total = array("Q", own)
    for d in sorted(dirs, key=lambda d: path[d].count("\\"), reverse=True):
        if d != _ROOT:
            total[parent[d]] += total[d]

    tree = DiskTree(root=root, scanned=total[_ROOT])
    kids: Dict[int, List[int]] = {}
    for d in dirs:
        if total[d] >= keep_min or d == _ROOT:
            tree.sizes[path[d]], tree.files_here[path[d]] = total[d], own[d]
            if d != _ROOT:
                kids.setdefault(parent[d], []).append(d)
    for p, ks in kids.items():
        tree.kids[path[p]] = [path[k] for k in sorted(ks, key=lambda k: -total[k])]
    tree.big_files = sorted(((s, os.path.join(path[parent[i]], name[i]), max(0.0, mtime[i] / 1e7 - _EPOCH))
                             for s, i in heap), reverse=True)
    try:
        tree.used = shutil.disk_usage(root).used
    except OSError:
        tree.used = tree.scanned
    return tree
