"""Icon app ra PNG data URL, chỉ dùng thư viện chuẩn (Windows: GDI, Mac: sips)."""

import base64
import os
import plistlib
import re
import struct
import subprocess
import sys
import tempfile
import zlib
from typing import Optional

SIZE = 64


def _png(w: int, h: int, rgba: bytes) -> bytes:
    raw = b"".join(b"\0" + rgba[y * w * 4:(y + 1) * w * 4] for y in range(h))

    def chunk(t: bytes, d: bytes) -> bytes:
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def _split(spec: str):
    """'"C:\\a.exe",-101' | 'C:\\a.exe /x' -> (đường dẫn, chỉ số)."""
    s = spec.strip()
    m = re.search(r",\s*(-?\d+)\s*$", s)
    idx = int(m.group(1)) if m else 0
    if m:
        s = s[:m.start()]
    if s.startswith('"'):
        s = s[1:].partition('"')[0]
    else:
        i = s.lower().find(".exe")
        s = s[:i + 4] if i > 0 else s
    return os.path.expandvars(s.strip()), idx


def _win(spec: str) -> Optional[bytes]:
    import ctypes
    from ctypes import wintypes as w
    path, idx = _split(spec)
    if not os.path.isfile(path):
        return None
    u, g = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    g.CreateCompatibleDC.restype = g.CreateDIBSection.restype = g.SelectObject.restype = ctypes.c_void_p
    g.SelectObject.argtypes, g.DeleteObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p], [ctypes.c_void_p]
    g.DeleteDC.argtypes = [ctypes.c_void_p]
    g.CreateDIBSection.argtypes = [ctypes.c_void_p, ctypes.c_void_p, w.UINT, ctypes.c_void_p, ctypes.c_void_p, w.DWORD]
    u.DrawIconEx.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, w.HICON, ctypes.c_int, ctypes.c_int,
                             w.UINT, ctypes.c_void_p, w.UINT]
    S = max(32, round(32 * u.GetDpiForSystem() / 96))
    hicon, iid = w.HICON(), w.UINT()
    if u.PrivateExtractIconsW(path, idx, S, S, ctypes.byref(hicon), ctypes.byref(iid), 1, 0) != 1 or not hicon:
        return None
    n = S * S * 4
    bih = (w.DWORD * 10)(40, S, (-S) & 0xFFFFFFFF, 1 | (32 << 16), 0, 0, 0, 0, 0, 0)

    def draw(fill: int) -> bytes:
        bits = ctypes.c_void_p()
        dc = g.CreateCompatibleDC(None)
        bm = g.CreateDIBSection(dc, bih, 0, ctypes.byref(bits), None, 0)
        old = g.SelectObject(dc, bm)
        ctypes.memset(bits, fill, n)
        u.DrawIconEx(dc, 0, 0, hicon, S, S, 0, None, 3)
        g.GdiFlush()
        data = ctypes.string_at(bits, n)
        g.SelectObject(dc, old), g.DeleteObject(bm), g.DeleteDC(dc)
        return data

    # Render on black and white backgrounds to recover alpha channel cleanly
    black, white = draw(0), draw(255)
    u.DestroyIcon(hicon)
    out = bytearray(n)
    for i in range(0, n, 4):
        a = max(0, min(255, 255 - (white[i + 1] - black[i + 1])))
        if a:
            out[i:i + 4] = bytes((min(255, black[i + 2] * 255 // a), min(255, black[i + 1] * 255 // a),
                                  min(255, black[i] * 255 // a), a))
    return _png(S, S, bytes(out))


def _mac(app: str) -> Optional[bytes]:
    with open(os.path.join(app, "Contents", "Info.plist"), "rb") as f:
        name = plistlib.load(f).get("CFBundleIconFile")
    if not name:
        return None
    icns = os.path.join(app, "Contents", "Resources", name if name.endswith(".icns") else name + ".icns")
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "i.png")
        subprocess.run(["sips", "-s", "format", "png", "-Z", str(SIZE), icns, "--out", out],
                       capture_output=True, timeout=10)
        with open(out, "rb") as f:
            return f.read()


def _largest_exe(folder: str) -> str:
    try:
        exes = [e for e in os.scandir(folder) if e.name.lower().endswith(".exe") and not e.name.lower().startswith("unins")]
        return max(exes, key=lambda e: e.stat().st_size).path if exes else ""
    except (OSError, ValueError):
        return ""


def icon_url(spec: str, folder: str = "") -> str:
    """spec: Windows là DisplayIcon/đường dẫn exe, Mac là đường dẫn .app. Không có thì thử exe lớn nhất trong folder."""
    try:
        png = _mac(spec) if sys.platform == "darwin" else _win(spec) if sys.platform == "win32" else None
        if not png and folder and sys.platform == "win32":
            png = _win(_largest_exe(folder))
    except Exception:
        png = None
    return "data:image/png;base64," + base64.b64encode(png).decode() if png else ""


if __name__ == "__main__":
    probe = "/System/Applications/Calculator.app" if sys.platform == "darwin" else r"%SystemRoot%\System32\notepad.exe"
    url = icon_url(probe)
    png = base64.b64decode(url.split(",", 1)[1]) if url else b""
    assert png.startswith(b"\x89PNG") and len(png) > 300, "không lấy được icon"
    assert _split('"C:\\a b\\x.exe",-101') == ("C:\\a b\\x.exe", -101) and _split("C:\\u.exe /x") == ("C:\\u.exe", 0)
    print("selfcheck icon: ok", len(png), "byte")
