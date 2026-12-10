"""Black-box HTTP/SSE bridge and security tests for `main.py --web`."""

import http.client
import json
import os
import socket
import subprocess
import sys
import time
import unittest
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class TestHttpBridge(unittest.TestCase):
    """Test --web local HTTP/SSE bridge endpoints, auth token, Host, and Origin guards."""

    proc = None
    port = 0
    base_url = ""
    token = ""

    @classmethod
    def setUpClass(cls):
        cls.port = _free_port()
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.proc = subprocess.Popen(
            [sys.executable, os.path.join(ROOT, "main.py"), "--web", "--port", str(cls.port)],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        deadline = time.monotonic() + 25.0
        last_err = None
        while time.monotonic() < deadline:
            if cls.proc.poll() is not None:
                out, err = cls.proc.communicate()
                raise RuntimeError(f"main.py --web exited early ({cls.proc.returncode}):\n{out}\n{err}")
            conn = None
            try:
                conn = http.client.HTTPConnection("127.0.0.1", cls.port, timeout=2.0)
                conn.request("GET", "/api/session")
                resp = conn.getresponse()
                raw = resp.read().decode("utf-8")
                if resp.status == 200:
                    cls.token = json.loads(raw)["token"]
                    return
                last_err = RuntimeError(f"HTTP {resp.status}: {raw}")
            except Exception as exc:
                last_err = exc
            finally:
                if conn is not None:
                    conn.close()
            time.sleep(0.15)
        cls.tearDownClass()
        raise RuntimeError(f"HTTP bridge failed to start on {cls.base_url}: {last_err}")

    @classmethod
    def tearDownClass(cls):
        if cls.proc is not None and cls.proc.poll() is None:
            cls.proc.terminate()
            try:
                cls.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                cls.proc.kill()
                cls.proc.wait(timeout=2)

    def _raw_request(self, method: str, path: str, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        try:
            payload = json.dumps(body).encode("utf-8") if body is not None else b""
            hdrs = dict(headers or {})
            if body is not None and "Content-Type" not in hdrs:
                hdrs["Content-Type"] = "application/json"
            conn.request(method, path, body=payload, headers=hdrs)
            resp = conn.getresponse()
            raw = resp.read().decode("utf-8", "replace")
            return resp.status, dict(resp.getheaders()), raw
        finally:
            conn.close()

    def _post_api(self, method_name: str, args=None):
        status, _, raw = self._raw_request(
            "POST",
            f"/api/{method_name}",
            body={"args": args or []},
            headers={
                "Host": f"127.0.0.1:{self.port}",
                "Origin": self.base_url,
                "X-TQD-Token": self.token,
            },
        )
        self.assertEqual(status, 200, f"/api/{method_name} returned {status}: {raw}")
        return json.loads(raw) if raw else None

    def test_session_token_non_empty(self):
        self.assertIsInstance(self.token, str)
        self.assertGreaterEqual(len(self.token), 16)

    def test_valid_api_endpoints(self):
        rules = self._post_api("rules")
        self.assertIsInstance(rules, list)
        self.assertTrue(any(r.get("group") == "Vibecoding & AI" for r in rules), rules)

        info = self._post_api("app_info")
        self.assertIsInstance(info, dict)
        self.assertIn("TQD-Cleaner", info.get("name", ""))
        self.assertTrue(info.get("version"))

        health = self._post_api("health")
        self.assertIsInstance(health, dict)
        self.assertIn("disks", health)
        self.assertIn("vols", health)

        drives = self._post_api("drives")
        self.assertIsInstance(drives, list)
        self.assertGreaterEqual(len(drives), 1)

        apps = self._post_api("apps_list")
        self.assertIsInstance(apps, list)

        upd = self._post_api("update_check")
        self.assertIsNone(upd)

        # Must complete cleanly in headless --web mode without raising 500
        self._post_api("open_license")

    def test_security_rejects_missing_or_invalid_token_host_origin(self):
        # 1. Missing X-TQD-Token -> 403
        st, _, _ = self._raw_request(
            "POST",
            "/api/rules",
            body={"args": []},
            headers={"Host": f"127.0.0.1:{self.port}", "Origin": self.base_url},
        )
        self.assertEqual(st, 403)

        # 2. Invalid X-TQD-Token -> 403
        st, _, _ = self._raw_request(
            "POST",
            "/api/rules",
            body={"args": []},
            headers={
                "Host": f"127.0.0.1:{self.port}",
                "Origin": self.base_url,
                "X-TQD-Token": "invalid-token-value",
            },
        )
        self.assertEqual(st, 403)

        # 3. Invalid Host -> 403
        st, _, _ = self._raw_request(
            "POST",
            "/api/rules",
            body={"args": []},
            headers={
                "Host": f"evil.example.com:{self.port}",
                "Origin": self.base_url,
                "X-TQD-Token": self.token,
            },
        )
        self.assertEqual(st, 403)

        # 4. Cross-origin Origin -> 403
        st, _, _ = self._raw_request(
            "POST",
            "/api/rules",
            body={"args": []},
            headers={
                "Host": f"127.0.0.1:{self.port}",
                "Origin": "https://evil.example.com",
                "X-TQD-Token": self.token,
            },
        )
        self.assertEqual(st, 403)

    def test_sse_events_stream_connects_and_disconnects_cleanly(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request(
                "GET",
                "/api/events",
                headers={"Host": f"127.0.0.1:{self.port}", "Origin": self.base_url},
            )
            resp = conn.getresponse()
            self.assertEqual(resp.status, 200)
            self.assertIn("text/event-stream", resp.getheader("Content-Type", ""))
        finally:
            conn.close()

        # Verify server remains healthy after abrupt SSE disconnect
        rules = self._post_api("rules")
        self.assertIsInstance(rules, list)

    def test_string_coercion_rejected_with_http_400(self):
        hdrs = {
            "Host": f"127.0.0.1:{self.port}",
            "Origin": self.base_url,
            "X-TQD-Token": self.token,
        }
        st1, _, _ = self._raw_request("POST", "/api/clean", body={"args": ["user_temp"]}, headers=hdrs)
        self.assertEqual(st1, 400)

        st2, _, _ = self._raw_request("POST", "/api/disk_delete", body={"args": ["abc", True]}, headers=hdrs)
        self.assertEqual(st2, 400)


if __name__ == "__main__":
    unittest.main()
