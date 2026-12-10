"""Regression tests reproducing 5 proven backend/security/UI-bridge bugs before fixing."""

import http.client
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core import vibe_report, vibe_stores
from core.common import CleanItem, CleanRule
from core.scanner import CategoryScanResult
from main import Api
from web import disk as web_disk
from web.http_bridge import create_server


class TestDebugFixes(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="tqd-debug-"))

    def tearDown(self):
        vibe_stores._STORE_CACHE[0] = 0.0
        vibe_stores._STORE_CACHE[1] = None
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_cross_site_top_level_navigation_allowed_while_api_blocked(self):
        dist_dir = os.path.join(ROOT, "webui", "dist")
        srv, token = create_server(Api(), dist_dir, port=0, extra_hosts=["tqd.tail496c36.ts.net"])
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            def req(method, path, body=None, headers=None):
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                try:
                    hdrs = {"Connection": "close", **(headers or {})}
                    c.request(method, path, body=body, headers=hdrs)
                    r = c.getresponse()
                    return r.status, r.read()
                finally:
                    c.close()

            # Top-level link click from chat/browser (cross-site navigate to allowed tailnet host) -> 200
            st_nav, body_nav = req("GET", "/", headers={
                "Host": "tqd.tail496c36.ts.net",
                "Sec-Fetch-Site": "cross-site",
                "Sec-Fetch-Mode": "navigate",
                "Sec-Fetch-Dest": "document",
                "Referer": "https://chat.example.com/",
            })
            self.assertEqual(st_nav, 200)
            self.assertIn(b"tqd-token", body_nav)

            # Invalid Host still blocked even on navigate
            st_bad_host, _ = req("GET", "/", headers={
                "Host": "evil.example.com",
                "Sec-Fetch-Site": "cross-site",
                "Sec-Fetch-Mode": "navigate",
                "Sec-Fetch-Dest": "document",
            })
            self.assertEqual(st_bad_host, 403)

            # Non-navigate cross-site fetch to / still blocked
            st_cors, _ = req("GET", "/", headers={
                "Host": "tqd.tail496c36.ts.net",
                "Sec-Fetch-Site": "cross-site",
                "Sec-Fetch-Mode": "cors",
                "Sec-Fetch-Dest": "empty",
            })
            self.assertEqual(st_cors, 403)

            # API routes MUST block cross-site even with Sec-Fetch-Mode: navigate
            st_sess, _ = req("GET", "/api/session", headers={
                "Host": "tqd.tail496c36.ts.net",
                "Sec-Fetch-Site": "cross-site",
                "Sec-Fetch-Mode": "navigate",
            })
            self.assertEqual(st_sess, 403)

            st_post, _ = req("POST", "/api/rules", body=b'{"args":[]}', headers={
                "Host": "tqd.tail496c36.ts.net",
                "Content-Type": "application/json",
                "X-TQD-Token": token,
                "Sec-Fetch-Site": "cross-site",
            })
            self.assertEqual(st_post, 403)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_dry_run_report_sums_all_items_beyond_150(self):
        rule = CleanRule("ai_agent_caches", "AI caches", "", "Vibecoding & AI", False, lambda: [])
        cat = CategoryScanResult(rule)
        items = [CleanItem(os.path.join(self.tmp, f"f_{i}.log"), 1000, "ai_agent_caches") for i in range(399)]
        biggest = CleanItem(os.path.join(self.tmp, "f_big.log"), 50000, "ai_agent_caches")
        items.append(biggest)
        cat.items = items
        cat.file_count = len(items)
        cat.total_size = sum(it.size for it in items)

        rep = vibe_report.build_dry_run_report([cat], pinned=[], volume_root=self.tmp)
        self.assertEqual(rep["total_reclaimable"], 449000)
        self.assertEqual(rep["items"][0]["path"], biggest.path)

    def test_package_store_cache_and_fast_invalidation(self):
        pnpm_dir = os.path.join(self.tmp, "pnpm")
        os.makedirs(pnpm_dir)
        with open(os.path.join(pnpm_dir, "pkg.bin"), "wb") as fh:
            fh.write(b"P" * 4096)

        calls = [0]
        orig_measure = getattr(vibe_stores, "_measure_store", None)

        def counting_dirs():
            calls[0] += 1
            return {"pnpm": (pnpm_dir, True, "pnpm store prune")}

        vibe_stores._STORE_CACHE[0] = 0.0
        vibe_stores._STORE_CACHE[1] = None
        with patch.object(vibe_stores, "_store_dirs", side_effect=counting_dirs), \
             patch("shutil.which", return_value="/usr/local/bin/pnpm"):
            r1 = vibe_stores.scan_package_stores(force=False)
            r2 = vibe_stores.scan_package_stores(force=False)
            self.assertEqual(calls[0], 1, "Second call within TTL should use cached result")
            self.assertEqual(r1, r2)

            r3 = vibe_stores.scan_package_stores(force=True)
            self.assertEqual(calls[0], 2, "force=True must bypass cache")
            self.assertEqual(len(r3), 1)

            with patch("subprocess.run", return_value=subprocess.CompletedProcess(["pnpm"], 0, stdout="", stderr="")):
                vibe_stores.prune_package_store("pnpm")
            vibe_stores.scan_package_stores(force=False)
            self.assertEqual(calls[0], 4, "prune_package_store must invalidate cache")

    def test_concurrent_scan_calls_do_not_corrupt_state(self):
        api = Api()
        active = [0]
        max_concurrent = [0]
        lock = threading.Lock()

        def fake_scan(progress_cb=None, category_done_cb=None):
            with lock:
                active[0] += 1
                max_concurrent[0] = max(max_concurrent[0], active[0])
            time.sleep(0.08)
            with lock:
                active[0] -= 1
            return []

        api._scanner.scan = fake_scan
        api._scanner.is_cancelled = False
        t1 = threading.Thread(target=api.scan)
        t2 = threading.Thread(target=api.scan)
        t1.start()
        t2.start()
        t1.join(timeout=5)
        t2.join(timeout=5)
        self.assertEqual(max_concurrent[0], 1, "Concurrent api.scan() calls must be serialized")

    def test_macos_drives_marks_home_as_sys(self):
        api = Api()
        with patch.object(web_disk.sys, "platform", "darwin"), \
             patch("core.disk_scan.drives", return_value=[web_disk.HOME]):
            d = api.drives()
        self.assertEqual(len(d), 1)
        self.assertTrue(d[0]["sys"])

    def test_create_server_skips_reverse_dns_getfqdn(self):
        dist_dir = os.path.join(ROOT, "webui", "dist")
        with patch("socket.getfqdn", side_effect=AssertionError("must not call getfqdn")):
            srv, _ = create_server(Api(), dist_dir, port=0)
        try:
            self.assertEqual(srv.server_name, "127.0.0.1")
        finally:
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
