"""Integration & regression tests for all 4 Vibecoding Proposal pillars and UI/HTTP guards."""

import http.client
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core import disk_rules, vibe_ai, vibe_blobs, vibe_guards, vibe_report, vibe_worktrees
from main import Api
from web.http_bridge import create_server


class TestVibecodingProposalPillars(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tqd-proposal-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_orphaned_workspace_storage(self):
        ws_root = os.path.join(self.tmp, "Code", "User", "workspaceStorage")
        global_dir = os.path.join(self.tmp, "Code", "User", "globalStorage")
        existing_proj = os.path.join(self.tmp, "alive-proj")
        missing_proj = os.path.join(self.tmp, "deleted-proj")
        os.makedirs(existing_proj)
        os.makedirs(global_dir)

        for name, uri in [
            ("ws_missing", Path(missing_proj).as_uri()),
            ("ws_alive", Path(existing_proj).as_uri()),
            ("ws_remote", "vscode-remote://ssh-remote+devbox/home/user/proj"),
        ]:
            d = os.path.join(ws_root, name)
            os.makedirs(d)
            with open(os.path.join(d, "workspace.json"), "w", encoding="utf-8") as fh:
                json.dump({"folder": uri}, fh)
            with open(os.path.join(d, "state.vscdb"), "wb") as fh:
                fh.write(b"x" * 2048)

        with patch.object(vibe_ai, "_workspace_storage_roots", return_value=[ws_root]):
            items, bases = vibe_ai.scan_orphaned_workspace_storage()

        self.assertEqual(bases, [ws_root])
        paths = [it.path for it in items]
        self.assertEqual(paths, [os.path.join(ws_root, "ws_missing")])
        self.assertTrue(os.path.isdir(global_dir))

    def test_orphan_ai_blobs(self):
        old_ts = time.time() - 90000
        hub = os.path.join(self.tmp, "hf-hub")
        blobs = os.path.join(hub, "blobs")
        snaps = os.path.join(hub, "models--org--demo", "snapshots", "rev1")
        os.makedirs(blobs)
        os.makedirs(snaps)
        ref_b = os.path.join(blobs, "sha_ref")
        orph_b = os.path.join(blobs, "sha_orphan")
        part_b = os.path.join(blobs, "dl.incomplete")
        for fp in (ref_b, orph_b, part_b):
            with open(fp, "wb") as fh:
                fh.write(b"B" * 4096)
            os.utime(fp, (old_ts, old_ts))
        os.symlink(ref_b, os.path.join(snaps, "weights.bin"))

        ollama = os.path.join(self.tmp, "ollama")
        ob = os.path.join(ollama, "blobs")
        om = os.path.join(ollama, "manifests", "registry", "lib", "llama")
        os.makedirs(ob)
        os.makedirs(om)
        o_ref = os.path.join(ob, "sha256-aaa111")
        o_orph = os.path.join(ob, "sha256-bbb222")
        for fp in (o_ref, o_orph):
            with open(fp, "wb") as fh:
                fh.write(b"O" * 4096)
            os.utime(fp, (old_ts, old_ts))
        with open(os.path.join(om, "latest"), "w", encoding="utf-8") as fh:
            json.dump({"config": {"digest": "sha256:aaa111"}, "layers": []}, fh)

        fake_home = os.path.join(self.tmp, "empty-home")
        os.makedirs(fake_home)
        with patch.dict(os.environ, {"HF_HUB_CACHE": hub, "OLLAMA_MODELS": ollama}), \
             patch("os.path.expanduser", return_value=fake_home):
            items, _ = vibe_blobs.scan_orphan_ai_blobs()

        found = {os.path.realpath(it.path) for it in items}
        self.assertIn(os.path.realpath(orph_b), found)
        self.assertIn(os.path.realpath(part_b), found)
        self.assertIn(os.path.realpath(o_orph), found)
        self.assertNotIn(os.path.realpath(ref_b), found)
        self.assertNotIn(os.path.realpath(o_ref), found)

        # Corrupt manifest must abort Ollama orphan scan completely
        with open(os.path.join(om, "broken"), "w", encoding="utf-8") as fh:
            fh.write("{not-valid-json")
        with patch.dict(os.environ, {"HF_HUB_CACHE": hub, "OLLAMA_MODELS": ollama}), \
             patch("os.path.expanduser", return_value=fake_home):
            items2, _ = vibe_blobs.scan_orphan_ai_blobs()
        found2 = {os.path.realpath(it.path) for it in items2}
        self.assertNotIn(os.path.realpath(o_orph), found2)

    def test_superseded_browsers(self):
        fake_home = os.path.join(self.tmp, "home")
        pw = os.path.join(fake_home, "Library", "Caches", "ms-playwright")
        c_old = os.path.join(pw, "chromium-1140")
        c_new = os.path.join(pw, "chromium-1161")
        os.makedirs(c_old)
        os.makedirs(c_new)
        with open(os.path.join(c_old, "bin"), "wb") as fh:
            fh.write(b"1" * 1024)
        with open(os.path.join(c_new, "bin"), "wb") as fh:
            fh.write(b"2" * 1024)

        with patch("os.path.expanduser", return_value=fake_home), \
             patch.object(vibe_ai, "IS_MAC", True), \
             patch.object(vibe_ai, "IS_WIN", False), \
             patch.object(vibe_ai, "open_files", return_value=set()):
            items, _ = vibe_ai.scan_superseded_browsers()

        paths = {os.path.realpath(it.path) for it in items}
        self.assertEqual(paths, {os.path.realpath(c_old)})

    def test_ephemeral_tool_envs_respects_pinned_mcp(self):
        fake_home = os.path.join(self.tmp, "home")
        npx = os.path.join(fake_home, ".npm", "_npx")
        pinned_env = os.path.join(npx, "env_mcp")
        free_env = os.path.join(npx, "env_old")
        os.makedirs(pinned_env)
        os.makedirs(free_env)
        with open(os.path.join(fake_home, ".claude.json"), "w", encoding="utf-8") as fh:
            json.dump({"mcpServers": {"gh": {"args": ["@modelcontextprotocol/server-github"]}}}, fh)
        with open(os.path.join(pinned_env, "package.json"), "w", encoding="utf-8") as fh:
            json.dump({"dependencies": {"@modelcontextprotocol/server-github": "1.0.0"}}, fh)
        with open(os.path.join(free_env, "package.json"), "w", encoding="utf-8") as fh:
            json.dump({"dependencies": {"cowsay": "1.6.0"}}, fh)
        old_ts = time.time() - 20 * 86400
        os.utime(pinned_env, (old_ts, old_ts))
        os.utime(free_env, (old_ts, old_ts))

        with patch("os.path.expanduser", return_value=fake_home), \
             patch.object(vibe_ai, "IS_WIN", False):
            items, _ = vibe_ai.scan_ephemeral_tool_envs()

        paths = {os.path.realpath(it.path) for it in items}
        self.assertIn(os.path.realpath(free_env), paths)
        self.assertNotIn(os.path.realpath(pinned_env), paths)

    def test_git_worktree_3_states(self):
        repo = os.path.join(self.tmp, "demo-repo")
        os.makedirs(repo)
        env = {**os.environ, "GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@t.local",
               "GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": "t@t.local"}
        subprocess.run(["git", "init", "-b", "main", repo], check=True, capture_output=True)
        with open(os.path.join(repo, "README.md"), "w", encoding="utf-8") as fh:
            fh.write("init\n")
        subprocess.run(["git", "-C", repo, "add", "."], check=True, capture_output=True)
        subprocess.run(["git", "-C", repo, "commit", "-m", "init"], check=True, capture_output=True, env=env)

        wt_prunable = os.path.join(self.tmp, "wt-prunable")
        wt_stale = os.path.join(self.tmp, "wt-stale")
        wt_dirty = os.path.join(self.tmp, "wt-dirty")
        for w, br in ((wt_prunable, "br-prune"), (wt_stale, "br-stale"), (wt_dirty, "br-dirty")):
            subprocess.run(["git", "-C", repo, "worktree", "add", "-b", br, w], check=True, capture_output=True, env=env)

        shutil.rmtree(wt_prunable)
        with open(os.path.join(wt_dirty, "README.md"), "w", encoding="utf-8") as fh:
            fh.write("uncommitted\n")
        old_ts = time.time() - 20 * 86400
        os.utime(wt_stale, (old_ts, old_ts))

        with patch.object(vibe_worktrees, "load_pins", return_value=[]), \
             patch.object(vibe_worktrees, "open_files", return_value=set()):
            wts = vibe_worktrees.scan_git_worktrees([self.tmp], stale_days=14)

        by_branch = {w["branch"]: w for w in wts}
        self.assertEqual(by_branch["br-prune"]["state"], "prunable")
        self.assertEqual(by_branch["br-prune"]["tier"], 1)
        self.assertEqual(by_branch["br-stale"]["state"], "clean_stale")
        self.assertEqual(by_branch["br-stale"]["tier"], 2)
        self.assertTrue(by_branch["br-stale"]["can_remove"])
        self.assertEqual(by_branch["br-dirty"]["state"], "dirty")
        self.assertEqual(by_branch["br-dirty"]["tier"], 3)
        self.assertFalse(by_branch["br-dirty"]["can_remove"])

        with patch.object(vibe_worktrees, "open_files", return_value=set()):
            refused = vibe_worktrees.remove_clean_worktree(repo, wt_dirty, trash=False)
            self.assertFalse(refused["ok"])
            self.assertTrue(os.path.isdir(wt_dirty))

            removed = vibe_worktrees.remove_clean_worktree(repo, wt_stale, trash=False)
            self.assertTrue(removed["ok"], removed)
            self.assertFalse(os.path.exists(wt_stale))

            pruned = vibe_worktrees.prune_worktree_metadata(repo)
            self.assertTrue(pruned["ok"])

    def test_pins_and_tqdcleanerignore_and_preflight(self):
        proj = os.path.join(self.tmp, "pinned-proj")
        nm = os.path.join(proj, "node_modules")
        os.makedirs(os.path.join(proj, ".git"))
        os.makedirs(nm)
        with open(os.path.join(proj, "package.json"), "w", encoding="utf-8") as fh:
            fh.write("{}")

        # Pinned child blocks both child and parent
        self.assertTrue(vibe_guards.is_pinned(nm, [nm]))
        self.assertTrue(vibe_guards.is_pinned(proj, [nm]))
        ok_pf, _ = vibe_guards.preflight_guard(nm, pinned=[nm])
        self.assertFalse(ok_pf)

        # .tqdcleanerignore blocks matching dir
        with open(os.path.join(proj, ".tqdcleanerignore"), "w", encoding="utf-8") as fh:
            fh.write("node_modules\n")
        self.assertTrue(vibe_guards.is_ignored_by_file(nm))
        self.assertFalse(disk_rules.can_delete(nm))

        # .git/index.lock blocks preflight even without ignore
        os.remove(os.path.join(proj, ".tqdcleanerignore"))
        with open(os.path.join(proj, ".git", "index.lock"), "w", encoding="utf-8") as fh:
            fh.write("lock")
        ok_lock, reasons = vibe_guards.preflight_guard(nm, pinned=[])
        self.assertFalse(ok_lock)
        self.assertTrue(any("index.lock" in r for r in reasons))

    def test_dry_run_report_and_cli(self):
        rep = vibe_report.build_dry_run_report([], worktrees=[
            {"path": "/tmp/wt1", "repo_name": "app", "branch": "old", "tier": 2, "size": 4096, "can_remove": True, "reason": "stale"}
        ], pinned=[], volume_root=self.tmp)
        self.assertEqual(rep["tier_totals"]["2"], 4096)
        self.assertEqual(rep["total_reclaimable"], 4096)
        self.assertIn("Báo cáo Dry-Run", rep["markdown"])

        fake_home = os.path.join(self.tmp, "cli-home")
        fake_tmp = os.path.join(self.tmp, "cli-tmp")
        os.makedirs(fake_home)
        os.makedirs(fake_tmp)
        env = {
            **os.environ,
            "HOME": fake_home,
            "USERPROFILE": fake_home,
            "TMPDIR": fake_tmp,
            "TEMP": fake_tmp,
            "TMP": fake_tmp,
            "LOCALAPPDATA": os.path.join(fake_home, "AppData", "Local"),
            "APPDATA": os.path.join(fake_home, "AppData", "Roaming"),
            "PYTHONIOENCODING": "utf-8",
        }
        proc = subprocess.run(
            [sys.executable, os.path.join(ROOT, "main.py"), "--dry-run", "--json"],
            cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertIn("total_reclaimable", data)
        self.assertIn("tier_totals", data)

    def test_disk_pressure_and_allow_host(self):
        fake_du = shutil._ntuple_diskusage(100 * 1024 ** 3, 92 * 1024 ** 3, 8 * 1024 ** 3)
        with patch("shutil.disk_usage", return_value=fake_du):
            p_on = vibe_report.eval_disk_pressure("/", {"enabled": True, "threshold_pct": 15, "threshold_gb": 30})
            self.assertTrue(p_on["alert"])
            p_off = vibe_report.eval_disk_pressure("/", {"enabled": False, "threshold_pct": 15, "threshold_gb": 30})
            self.assertFalse(p_off["alert"])

        dist_dir = os.path.join(ROOT, "webui", "dist")
        srv, token = create_server(Api(), dist_dir, port=0, extra_hosts=["tqd.tail496c36.ts.net"])
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            def post(host, origin, tok):
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                try:
                    c.request("POST", "/api/pins_list", body=b'{"args":[]}', headers={
                        "Host": host, "Origin": origin, "Content-Type": "application/json",
                        "X-TQD-Token": tok, "Connection": "close",
                    })
                    return c.getresponse().status
                finally:
                    c.close()

            self.assertEqual(post("tqd.tail496c36.ts.net", "https://tqd.tail496c36.ts.net:8765", token), 200)
            self.assertEqual(post("evil.example.com", "https://tqd.tail496c36.ts.net:8765", token), 403)
            self.assertEqual(post("tqd.tail496c36.ts.net", "https://tqd.tail496c36.ts.net:8765", "bad-tok"), 403)
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
