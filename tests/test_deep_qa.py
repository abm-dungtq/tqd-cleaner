"""Deep QA & edge-case tests for vibe_stores, web/vibe, workspace_age, sandbox, preflight, and http_bridge."""

import http.client
import json
import os
import plistlib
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

from core import cleaner, safety, scanner, vibe_ai, vibe_guards, vibe_stores, workspace_age
from core.common import CleanItem, CleanRule
from main import Api
from web.http_bridge import create_server


def _fake_expanduser(home: str):
    return lambda p: home + p[1:] if p == "~" or p.startswith(("~/", "~\\")) else p


class TestVibeStores(unittest.TestCase):
    def setUp(self):
        vibe_stores._STORE_CACHE[0] = 0.0
        vibe_stores._STORE_CACHE[1] = None
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="tqd-qa-stores-"))

    def tearDown(self):
        vibe_stores._STORE_CACHE[0] = 0.0
        vibe_stores._STORE_CACHE[1] = None
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_xcode_derived_data_classifies_missing_stale_active_and_skips_modulecache(self):
        home = os.path.join(self.tmp, "home")
        dd = os.path.join(home, "Library", "Developer", "Xcode", "DerivedData")
        alive_ws = os.path.join(self.tmp, "alive.xcodeproj")
        os.makedirs(alive_ws)
        os.makedirs(os.path.join(dd, "ModuleCache.noindex"))

        specs = [
            ("MissingApp-aaa", os.path.join(self.tmp, "deleted.xcodeproj"), 0),
            ("StaleApp-bbb", alive_ws, 45 * 86400),
            ("FreshApp-ccc", alive_ws, 0),
        ]
        for folder, ws, age in specs:
            d = os.path.join(dd, folder)
            os.makedirs(d)
            with open(os.path.join(d, "info.plist"), "wb") as fh:
                plistlib.dump({"WorkspacePath": ws}, fh)
            with open(os.path.join(d, "build.bin"), "wb") as fh:
                fh.write(b"X" * 2048)
            if age:
                ts = time.time() - age
                os.utime(d, (ts, ts))

        with patch("os.path.expanduser", side_effect=_fake_expanduser(home)), \
             patch.object(vibe_stores, "IS_MAC", True), \
             patch.object(vibe_stores, "load_pins", return_value=[]):
            res = vibe_stores.scan_xcode_derived_data()

        by_name = {x["name"]: x for x in res}
        self.assertNotIn("ModuleCache.noindex", by_name)
        self.assertEqual(by_name["MissingApp-aaa"]["tier"], 1)
        self.assertTrue(by_name["MissingApp-aaa"]["missing_workspace"])
        self.assertEqual(by_name["StaleApp-bbb"]["tier"], 2)
        self.assertEqual(by_name["FreshApp-ccc"]["tier"], 3)

    def test_docker_compose_orphans_and_named_volumes(self):
        alive_dir = os.path.join(self.tmp, "alive-compose")
        os.makedirs(alive_dir)
        missing_dir = os.path.join(self.tmp, "gone-compose")

        ps_out = "\n".join([
            json.dumps({"ID": "c1", "Names": "old_web", "Image": "node:22", "State": "exited", "Status": "Exited",
                        "Labels": f"com.docker.compose.project=old,com.docker.compose.project.working_dir={missing_dir}"}),
            json.dumps({"ID": "c2", "Names": "run_web", "Image": "node:22", "State": "running", "Status": "Up",
                        "Labels": f"com.docker.compose.project=run,com.docker.compose.project.working_dir={missing_dir}"}),
            json.dumps({"ID": "c3", "Names": "live_web", "Image": "node:22", "State": "exited", "Status": "Exited",
                        "Labels": f"com.docker.compose.project=live,com.docker.compose.project.working_dir={alive_dir}"}),
        ])
        vol_out = json.dumps({"Name": "pgdata", "Driver": "local"})

        def fake_run(cmd, **kw):
            if cmd[1] == "ps":
                return subprocess.CompletedProcess(cmd, 0, stdout=ps_out, stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout=vol_out, stderr="")

        with patch("shutil.which", return_value="/usr/local/bin/docker"), \
             patch("subprocess.run", side_effect=fake_run):
            out = vibe_stores.scan_docker_compose_orphans()

        self.assertTrue(out["available"])
        self.assertEqual([c["name"] for c in out["containers"]], ["old_web"])
        self.assertEqual(out["containers"][0]["tier"], 2)
        self.assertEqual([(v["name"], v["tier"]) for v in out["volumes"]], [("pgdata", 3)])

        with patch("shutil.which", return_value=None):
            off = vibe_stores.scan_docker_compose_orphans()
        self.assertEqual(off, {"available": False, "containers": [], "volumes": []})

    def test_package_stores_hardlink_dedup_and_prune(self):
        pnpm_dir = os.path.join(self.tmp, "pnpm-store")
        os.makedirs(pnpm_dir)
        f1 = os.path.join(pnpm_dir, "blob1.bin")
        f2 = os.path.join(pnpm_dir, "blob2.bin")
        with open(f1, "wb") as fh:
            fh.write(b"H" * 16384)
        os.link(f1, f2)

        fake_dirs = {"pnpm": (pnpm_dir, True, "pnpm store prune")}
        with patch.object(vibe_stores, "_store_dirs", return_value=fake_dirs), \
             patch("shutil.which", return_value="/usr/local/bin/pnpm"):
            stores = vibe_stores.scan_package_stores(force=True)
            self.assertEqual(len(stores), 1)
            self.assertLess(stores[0]["physical_bytes"], stores[0]["logical_bytes"])

            bad_tool = vibe_stores.prune_package_store("bun")
            self.assertFalse(bad_tool["ok"])

            fail_run = subprocess.CompletedProcess(["pnpm"], 1, stdout="", stderr="store busy")
            with patch("subprocess.run", return_value=fail_run):
                failed = vibe_stores.prune_package_store("pnpm")
            self.assertFalse(failed["ok"])

            def ok_prune(cmd, **kw):
                os.remove(f2)
                os.remove(f1)
                return subprocess.CompletedProcess(cmd, 0, stdout="done", stderr="")

            with patch("subprocess.run", side_effect=ok_prune):
                ok = vibe_stores.prune_package_store("pnpm")
            self.assertTrue(ok["ok"])
            self.assertGreater(ok["freed_bytes"], 0)


class TestVibeApi(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="tqd-qa-api-"))
        self.settings_file = os.path.join(self.tmp, "TQD-Cleaner", "settings.json")
        self.patchers = [
            patch.object(vibe_guards, "SETTINGS_PATH", self.settings_file),
        ]
        for p in self.patchers:
            p.start()
        self.api = Api()

    def tearDown(self):
        for p in reversed(self.patchers):
            p.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_pins_crud_and_relative_rejection(self):
        with self.assertRaises(ValueError):
            self.api.pin_add("relative/typo-path")
        target = os.path.join(self.tmp, "keep-me")
        pins1 = self.api.pin_add(target)
        pins2 = self.api.pin_add(target + os.sep)
        self.assertEqual(len(pins1), 1)
        self.assertEqual(len(pins2), 1)
        after = self.api.pin_remove(target)
        self.assertEqual(after, [])

    def test_vibe_roots_validation_and_persistence(self):
        with self.assertRaises(TypeError):
            self.api.vibe_roots("not-a-list")
        r1 = os.path.join(self.tmp, "ws1")
        os.makedirs(r1)
        saved = self.api.vibe_roots([r1, r1, os.path.join(self.tmp, "nonexistent")])
        self.assertEqual(saved, [os.path.abspath(r1)])
        self.assertEqual(self.api.vibe_roots(), [os.path.abspath(r1)])

    def test_xcode_delete_security_guards(self):
        home = os.path.join(self.tmp, "home")
        dd = os.path.join(home, "Library", "Developer", "Xcode", "DerivedData")
        victim = os.path.join(dd, "App-123")
        pinned = os.path.join(dd, "PinnedApp-456")
        outside = os.path.join(home, "Library", "Developer", "Xcode", "EscapeDir")
        sym = os.path.join(dd, "SymApp")
        for d in (victim, pinned, outside):
            os.makedirs(d)
        os.symlink(outside, sym, target_is_directory=True)
        self.api.pin_add(pinned)

        with patch("os.path.expanduser", side_effect=_fake_expanduser(home)), patch("web.vibe.IS_MAC", True):
            self.assertFalse(self.api.xcode_delete(os.path.join(dd, "..", "EscapeDir"), trash=False)["ok"])
            self.assertFalse(self.api.xcode_delete(sym, trash=False)["ok"])
            self.assertFalse(self.api.xcode_delete(pinned, trash=False)["ok"])
            res = self.api.xcode_delete(victim, trash=False)
            self.assertTrue(res["ok"], res)
            self.assertFalse(os.path.exists(victim))
            self.assertTrue(os.path.exists(outside))

    def test_disk_pressure_persistence_and_clamping(self):
        p = self.api.disk_pressure({"enabled": False, "threshold_pct": 999, "threshold_gb": -5})
        self.assertFalse(p["enabled"])
        self.assertFalse(p["alert"])
        self.assertEqual(p["threshold_pct"], 90)
        self.assertEqual(p["threshold_gb"], 1)

    def test_dry_run_report_json_and_markdown_via_api(self):
        rep_json = self.api.dry_run_report("json")
        self.assertIsInstance(rep_json, dict)
        self.assertIn("tier_totals", rep_json)
        self.assertIn("total_reclaimable", rep_json)
        rep_md = self.api.dry_run_report("markdown")
        self.assertIsInstance(rep_md, str)
        self.assertIn("Báo cáo Dry-Run", rep_md)


class TestProjectsAndSandboxAndGuards(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="tqd-qa-guards-"))

    def tearDown(self):
        workspace_age._OPEN_CACHE[0] = 0.0
        workspace_age._OPEN_CACHE[1] = set()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_stale_respects_active_open_process(self):
        repo = os.path.join(self.tmp, "active-old-repo")
        os.makedirs(os.path.join(repo, ".git"))
        nm = os.path.join(repo, "node_modules")
        os.makedirs(nm)
        srv = os.path.join(repo, "server.js")
        with open(srv, "w", encoding="utf-8") as fh:
            fh.write("console.log(1);")
        old_ts = time.time() - 60 * 86400
        os.utime(srv, (old_ts, old_ts))
        workspace_age.workspace_idle_days.cache_clear()
        workspace_age._OPEN_CACHE[0] = 0.0

        with patch.object(workspace_age, "open_files", return_value={os.path.realpath(srv)}):
            is_stale, why = workspace_age.check_stale_project(nm)
        self.assertFalse(is_stale)
        self.assertIn("tiến trình", why)

    def test_stale_venv_detects_missing_base_python(self):
        repo = os.path.join(self.tmp, "venv-repo")
        venv = os.path.join(repo, ".venv")
        os.makedirs(os.path.join(repo, ".git"))
        os.makedirs(venv)
        with open(os.path.join(venv, "pyvenv.cfg"), "w", encoding="utf-8") as fh:
            fh.write(f"home = {os.path.join(self.tmp, 'deleted-python-bin')}\n")
        ok, why = workspace_age.check_stale_venv(venv)
        self.assertTrue(ok)
        self.assertIn("Python gốc", why)

    def test_scan_agent_temp_sandboxes_age_prefix_open_and_safety(self):
        home = os.path.join(self.tmp, "home")
        tmp_root = os.path.join(self.tmp, "tmp")
        fh_dir = os.path.join(home, ".claude", "file-history")
        os.makedirs(fh_dir)
        os.makedirs(tmp_root)
        claude_cfg = os.path.join(home, ".claude.json")
        with open(claude_cfg, "w", encoding="utf-8") as fh:
            fh.write('{"token":"keep"}')

        old_sb = os.path.join(tmp_root, "claude-old-1")
        fresh_sb = os.path.join(tmp_root, "claude-fresh-2")
        other_sb = os.path.join(tmp_root, "unrelated-old")
        open_sb = os.path.join(tmp_root, "playwright-open-3")
        old_hist = os.path.join(fh_dir, "hist-old.txt")
        for d in (old_sb, fresh_sb, other_sb, open_sb):
            os.makedirs(d)
            with open(os.path.join(d, "a.tmp"), "wb") as fh:
                fh.write(b"Z" * 1024)
        with open(old_hist, "wb") as fh:
            fh.write(b"H" * 1024)

        old_72h = time.time() - 72 * 3600
        old_10d = time.time() - 10 * 86400
        for p in (old_sb, other_sb, open_sb):
            os.utime(p, (old_72h, old_72h))
        os.utime(old_hist, (old_10d, old_10d))

        with patch("os.path.expanduser", side_effect=_fake_expanduser(home)), \
             patch.object(vibe_ai, "_sandbox_tmp_dirs", return_value=[tmp_root]), \
             patch.object(vibe_ai, "open_files", return_value={os.path.realpath(open_sb)}):
            items, allowed = vibe_ai.scan_agent_temp_sandboxes()

        paths = {os.path.realpath(it.path) for it in items}
        self.assertEqual(paths, {os.path.realpath(old_sb), os.path.realpath(old_hist)})
        for it in items:
            self.assertTrue(safety.is_safe_target(it.path, allowed))
        self.assertTrue(os.path.isfile(claude_cfg))

    def test_dedup_dir_size_real_hardlinks_and_preflight_fresh_lockfile(self):
        repo = os.path.join(self.tmp, "lock-repo")
        nm = os.path.join(repo, "node_modules")
        os.makedirs(os.path.join(repo, ".git"))
        os.makedirs(nm)
        a = os.path.join(nm, "a.bin")
        b = os.path.join(nm, "b.bin")
        with open(a, "wb") as fh:
            fh.write(b"D" * 8192)
        os.link(a, b)
        phys, logi = vibe_guards.dedup_dir_size(nm)
        self.assertLess(phys, logi)

        with open(os.path.join(repo, "package-lock.json"), "w", encoding="utf-8") as fh:
            fh.write("{}")
        ok, reasons = vibe_guards.preflight_guard(nm, pinned=[])
        self.assertFalse(ok)
        self.assertTrue(any("package-lock.json" in r for r in reasons))

    def test_scanner_and_cleaner_enforce_pins_and_ignore_e2e(self):
        base = os.path.join(self.tmp, "cache-base")
        os.makedirs(base)
        keep_pin = os.path.join(base, "pinned.log")
        keep_ign = os.path.join(base, "ignored.log")
        del_me = os.path.join(base, "trash.log")
        for p in (keep_pin, keep_ign, del_me):
            with open(p, "wb") as fh:
                fh.write(b"L" * 1024)
        with open(os.path.join(base, ".tqdcleanerignore"), "w", encoding="utf-8") as fh:
            fh.write("ignored.log\n")

        rule = CleanRule("qa_rule", "QA", "Vibecoding & AI", "Vibecoding & AI", True, lambda: [base])
        with patch.object(scanner, "load_pins", return_value=[keep_pin]), \
             patch.object(scanner, "open_files", return_value=set()):
            res = scanner.Scanner([rule]).scan()
        self.assertEqual([os.path.realpath(it.path) for it in res[0].items], [os.path.realpath(del_me)])

        # Simulate pin added between scan and clean
        res[0].selected = True
        with patch.object(cleaner, "load_pins", return_value=[del_me]), \
             patch.object(cleaner, "open_files", return_value=set()):
            summary = cleaner.Cleaner().clean(res)
        self.assertTrue(os.path.exists(del_me))
        self.assertEqual(summary["deleted_files"], 0)
        self.assertEqual(summary["skipped_files"], 1)


class TestHttpBridgeEdgeSecurity(unittest.TestCase):
    srv = None
    port = 0
    token = ""

    @classmethod
    def setUpClass(cls):
        dist_dir = os.path.join(ROOT, "webui", "dist")
        cls.srv, cls.token = create_server(Api(), dist_dir, port=0)
        cls.port = cls.srv.server_address[1]
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        if cls.srv:
            cls.srv.shutdown()
            cls.srv.server_close()

    def _req(self, method: str, path: str, raw_body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            hdrs = {"Host": f"127.0.0.1:{self.port}", "Connection": "close"}
            if headers:
                hdrs.update(headers)
            conn.request(method, path, body=raw_body, headers=hdrs)
            resp = conn.getresponse()
            return resp.status, resp.read()
        finally:
            conn.close()

    def test_head_requests_return_empty_body(self):
        for path, host, expected in [
            ("/", f"127.0.0.1:{self.port}", 200),
            ("/missing-static.js", f"127.0.0.1:{self.port}", 404),
            ("/", "evil.example.com", 403),
        ]:
            st, body = self._req("HEAD", path, headers={"Host": host})
            self.assertEqual(st, expected)
            self.assertEqual(body, b"")

    def test_traversal_cross_site_and_malformed_json_guards(self):
        st_trav, _ = self._req("GET", "/../main.py")
        self.assertEqual(st_trav, 403)

        hdrs = {
            "Origin": f"http://127.0.0.1:{self.port}",
            "X-TQD-Token": self.token,
            "Content-Type": "application/json",
        }
        st_cs, _ = self._req("POST", "/api/rules", b'{"args":[]}', headers={**hdrs, "Sec-Fetch-Site": "cross-site"})
        self.assertEqual(st_cs, 403)

        st_404, _ = self._req("POST", "/api/unknown_fn", b'{"args":[]}', headers=hdrs)
        self.assertEqual(st_404, 404)

        for bad in (b"{bad-json", b"[]", b'{"args":"not-list"}'):
            st, _ = self._req("POST", "/api/rules", bad, headers=hdrs)
            self.assertEqual(st, 400)

    def test_vibe_http_endpoints_return_200(self):
        hdrs = {
            "Origin": f"http://127.0.0.1:{self.port}",
            "X-TQD-Token": self.token,
            "Content-Type": "application/json",
        }
        for ep in ("disk_pressure", "dry_run_report", "vibe_roots", "pins_list"):
            st, body = self._req("POST", f"/api/{ep}", b'{"args":[]}', headers=hdrs)
            self.assertEqual(st, 200, f"{ep} returned {st}: {body}")
            json.loads(body.decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
