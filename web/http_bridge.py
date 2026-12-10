"""Localhost-only HTTP + SSE bridge cho chế độ --web (127.0.0.1)."""

import hmac
import json
import mimetypes
import os
import queue
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from socketserver import TCPServer
from urllib.parse import unquote, urlparse

ALLOWED_METHODS = frozenset({
    "rules", "scan", "clean", "cancel", "items",
    "drives", "fast_info", "elevate", "fast_pref", "open_path",
    "disk_scan", "disk_cancel", "disk_sugg", "disk_dir", "disk_big",
    "disk_risk", "disk_delete",
    "apps_list", "app_icons", "apps_uninstall", "health", "theme",
    "open_license", "docker", "docker_compact", "update_check",
    "update_install", "app_info",
    "vibe_workbench", "vibe_roots", "worktree_prune", "worktree_remove",
    "xcode_delete", "store_prune", "pins_list", "pin_add", "pin_remove",
    "dry_run_report", "disk_pressure",
})

_MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".woff2": "font/woff2",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}


class EventHub:
    """Quản lý subscriber SSE thread-safe."""

    def __init__(self):
        self._lock = threading.Lock()
        self._subs: set[queue.Queue] = set()

    def subscribe(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=256)
        with self._lock:
            self._subs.add(q)
        return q

    def unsubscribe(self, q: queue.Queue):
        with self._lock:
            self._subs.discard(q)

    def broadcast(self, event: dict):
        payload = f"data: {json.dumps(event, ensure_ascii=False)}\n\n".encode("utf-8")
        with self._lock:
            subs = list(self._subs)
        for q in subs:
            try:
                q.put_nowait(payload)
            except queue.Full:
                try:
                    q.get_nowait()
                    q.put_nowait(payload)
                except Exception:
                    pass


def _inject_token(html_text: str, token: str) -> bytes:
    meta = f'<meta name="tqd-token" content="{token}">'
    low = html_text.lower()
    idx = low.find("<head>")
    if idx != -1:
        pos = idx + len("<head>")
        out = html_text[:pos] + "\n    " + meta + html_text[pos:]
    else:
        out = meta + "\n" + html_text
    return out.encode("utf-8")


def create_server(api, dist_dir: str, port: int = 8765, extra_hosts=None):
    token = secrets.token_urlsafe(32)
    hub = EventHub()
    api._headless = True
    api._sse_emit = hub.broadcast
    real_dist = os.path.realpath(dist_dir)
    allowed_extra = {h.strip().lower().split(":")[0] for h in (extra_hosts or []) if isinstance(h, str) and h.strip()}

    class BridgeHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            pass

        def _valid_origin(self, allow_cross_site_nav: bool = False) -> bool:
            p = self.server.server_port
            hosts = {f"127.0.0.1:{p}", f"localhost:{p}"}
            if p == 80:
                hosts.update({"127.0.0.1", "localhost"})
            host = (self.headers.get("Host") or "").strip().lower()
            host_only = host.split(":")[0]
            if host not in hosts and host_only not in allowed_extra:
                return False
            sec_site = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
            sec_mode = (self.headers.get("Sec-Fetch-Mode") or "").strip().lower()
            sec_dest = (self.headers.get("Sec-Fetch-Dest") or "").strip().lower()
            cross_nav = allow_cross_site_nav and (sec_mode == "navigate" or sec_dest == "document")
            if sec_site == "cross-site" and not cross_nav:
                return False
            origins = {f"http://127.0.0.1:{p}", f"http://localhost:{p}"}
            if p == 80:
                origins.update({"http://127.0.0.1", "http://localhost"})
            origin = (self.headers.get("Origin") or "").strip().lower()
            if origin:
                ou = urlparse(origin)
                oh = (ou.hostname or "").lower()
                if origin not in origins and (oh not in allowed_extra or ou.scheme.lower() not in ("http", "https")):
                    return False
            ref = (self.headers.get("Referer") or "").strip()
            if ref and not cross_nav:
                u = urlparse(ref)
                rh = (u.hostname or "").lower()
                if f"{u.scheme.lower()}://{u.netloc.lower()}" not in origins and (rh not in allowed_extra or u.scheme.lower() not in ("http", "https")):
                    return False
            return True

        def _send_json(self, code: int, data, extra_headers=None, head_only: bool = False):
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            if not head_only:
                self.wfile.write(body)

        def _send_bytes(self, code: int, ctype: str, body: bytes, no_store: bool = False, head_only: bool = False):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            if no_store:
                self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if not head_only:
                self.wfile.write(body)

        def do_HEAD(self):
            path = urlparse(self.path).path
            if not self._valid_origin(allow_cross_site_nav=(path in ("/", "/index.html"))):
                return self._send_bytes(403, "application/json; charset=utf-8", b"", no_store=True, head_only=True)
            if path.startswith("/api/"):
                return self._send_json(405, {"error": "Method not allowed"}, head_only=True)
            return self._serve_static(path, head_only=True)

        def do_GET(self):
            path = urlparse(self.path).path
            if not self._valid_origin(allow_cross_site_nav=(path in ("/", "/index.html"))):
                return self._send_json(403, {"error": "Forbidden"})
            if path == "/api/session":
                return self._send_json(200, {"token": token})
            if path == "/api/events":
                return self._handle_sse()
            return self._serve_static(path)

        def do_POST(self):
            if not self._valid_origin():
                return self._send_json(403, {"error": "Forbidden"})
            got = (self.headers.get("X-TQD-Token") or "").strip()
            if not got or not hmac.compare_digest(got, token):
                return self._send_json(403, {"error": "Invalid or missing X-TQD-Token"})
            path = urlparse(self.path).path
            if not path.startswith("/api/"):
                return self._send_json(404, {"error": "Not found"})
            method = path[len("/api/"):]
            if method not in ALLOWED_METHODS or not hasattr(api, method):
                return self._send_json(404, {"error": f"Unknown method: {method}"})
            try:
                length = int(self.headers.get("Content-Length") or "0")
            except ValueError:
                return self._send_json(400, {"error": "Invalid Content-Length"})
            if length < 0 or length > 2_000_000:
                return self._send_json(400, {"error": "Payload too large"})
            raw = self.rfile.read(length) if length else b""
            try:
                payload = json.loads(raw.decode("utf-8")) if raw else {}
            except (UnicodeDecodeError, ValueError):
                return self._send_json(400, {"error": "Invalid JSON body"})
            if not isinstance(payload, dict):
                return self._send_json(400, {"error": "Body must be a JSON object"})
            args = payload.get("args", [])
            if not isinstance(args, list):
                return self._send_json(400, {"error": "args must be a list"})
            try:
                res = getattr(api, method)(*args)
                return self._send_json(200, res)
            except TypeError as e:
                return self._send_json(400, {"error": str(e)})
            except Exception as e:
                return self._send_json(500, {"error": str(e)})

        def _handle_sse(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            q = hub.subscribe()
            try:
                self.wfile.write(b": connected\n\n")
                self.wfile.flush()
                while True:
                    try:
                        chunk = q.get(timeout=15)
                    except queue.Empty:
                        chunk = b": keepalive\n\n"
                    self.wfile.write(chunk)
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                self.close_connection = True
            finally:
                hub.unsubscribe(q)

        def _serve_static(self, url_path: str, head_only: bool = False):
            rel = unquote(url_path.lstrip("/")) or "index.html"
            full = os.path.realpath(os.path.join(real_dist, rel))
            if full != real_dist and not full.startswith(real_dist + os.sep):
                return self._send_json(403, {"error": "Forbidden"}, head_only=head_only)
            if not os.path.isfile(full):
                if rel == "index.html":
                    msg = "webui/dist/index.html not found. Run: cd webui && npm install && npm run build"
                    return self._send_bytes(503, "text/plain; charset=utf-8", msg.encode("utf-8"), True, head_only)
                return self._send_json(404, {"error": "Not found"}, head_only=head_only)
            ext = os.path.splitext(full)[1].lower()
            ctype = _MIME.get(ext) or (mimetypes.guess_type(full)[0] or "application/octet-stream")
            try:
                if os.path.basename(full) == "index.html":
                    with open(full, encoding="utf-8") as f:
                        return self._send_bytes(200, ctype, _inject_token(f.read(), token), no_store=True, head_only=head_only)
                with open(full, "rb") as f:
                    return self._send_bytes(200, ctype, f.read(), head_only=head_only)
            except OSError:
                return self._send_json(500, {"error": "Read error"}, head_only=head_only)

    class LocalHTTPServer(ThreadingHTTPServer):
        allow_reuse_address = True
        daemon_threads = True

        def server_bind(self):
            TCPServer.server_bind(self)
            self.server_name = "127.0.0.1"
            self.server_port = self.server_address[1]

    server = LocalHTTPServer(("127.0.0.1", port), BridgeHandler)
    return server, token


def serve_web(api, dist_dir: str, port: int = 8765, extra_hosts=None):
    server, _ = create_server(api, dist_dir, port, extra_hosts=extra_hosts)
    actual_port = server.server_address[1]
    print(f"TQD-Cleaner web server running at http://127.0.0.1:{actual_port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
