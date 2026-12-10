"""Tiến trình phụ có quyền admin: app chính giữ nguyên, chỉ hỏi UAC một lần mỗi phiên.

Tiến trình phụ chỉ nhận 2 lệnh chỉ-đọc dạng JSON (quét MFT một ổ, đọc SMART), không nhận lệnh tuỳ ý.
"""

import hmac
import json
import queue
import secrets
import socket
import threading
import time
from dataclasses import asdict

from core import disk_scan as ds, health, mft
from core.common import relaunch_as_admin


def _send(sock: socket.socket, m: dict):
    sock.sendall((json.dumps(m) + "\n").encode())


def tree_from(d: dict) -> ds.DiskTree:
    d["big_files"] = [tuple(x) for x in d["big_files"]]
    return ds.DiskTree(**d)


class Elevated:
    def __init__(self):
        self._sock = self._lines = None
        self._lock = threading.Lock()

    @property
    def ready(self) -> bool:
        return self._sock is not None

    def start(self) -> bool:
        if self.ready:
            return True
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        srv.settimeout(60)
        token = secrets.token_hex(16)
        try:
            if not relaunch_as_admin(f"--helper {srv.getsockname()[1]} {token}"):
                return False
            while True:
                c, _ = srv.accept()
                c.settimeout(None)
                lines = c.makefile(encoding="utf-8")
                if hmac.compare_digest(lines.readline().strip(), token):
                    break
                c.close()
        except OSError:
            return False
        finally:
            srv.close()
        self._sock, self._lines = c, lines
        return True

    def call(self, req: dict, progress=None) -> dict:
        # Serialize commands over the elevated pipe
        with self._lock:
            try:
                _send(self._sock, req)
                for line in self._lines:
                    m = json.loads(line)
                    if m["t"] != "progress":
                        return m
                    if progress:
                        progress(m["path"], m["n"])
            except OSError:
                pass
            self._sock = None
            return {"t": "error"}

    def close(self):
        if self._sock:
            self._lines.close()
            self._sock.close()
            self._sock = self._lines = None

    def cancel(self):
        try:
            _send(self._sock, {"cmd": "cancel"})
        except (OSError, AttributeError):
            pass


def serve(port: int, token: str):
    """Chạy trong tiến trình admin. Thoát khi app chính đóng kết nối."""
    sock = socket.create_connection(("127.0.0.1", port))
    sock.sendall((token + "\n").encode())
    stop, reqs = threading.Event(), queue.Queue()

    def reader():
        try:
            for line in sock.makefile(encoding="utf-8"):
                m = json.loads(line)
                stop.set() if m.get("cmd") == "cancel" else reqs.put(m)
        except (OSError, ValueError):
            pass
        stop.set()
        reqs.put(None)

    threading.Thread(target=reader, daemon=True).start()
    last = [0.0]

    def progress(path, n):
        if time.monotonic() - last[0] > 0.15:
            last[0] = time.monotonic()
            _send(sock, {"t": "progress", "path": path, "n": n})

    while (m := reqs.get()) is not None:
        stop.clear()
        try:
            if m.get("cmd") == "scan" and m.get("root") in ds.drives() and mft.supported(m["root"]):
                out = {"t": "done", "tree": asdict(mft.scan_mft(m["root"], progress, stop.is_set))}
            elif m.get("cmd") == "health":
                out = {"t": "done", "disks": [asdict(d) for d in health.disks()]}
            else:
                out = {"t": "error"}
        except InterruptedError:
            out = {"t": "stopped"}
        except Exception:
            out = {"t": "error"}
        try:
            _send(sock, out)
        except OSError:
            break
