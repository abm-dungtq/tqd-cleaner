"""Regression tests for B-01 through B-08 in TQD-Cleaner."""

import json
import ntpath
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core.apps import InstalledApp
from core.cleaner import Cleaner
from core.common import CleanItem, CleanRule
from core.safety import is_safe_target
from core.scanner import CategoryScanResult


class TestB01ProjectsAndGlobalToolchains(unittest.TestCase):
    """B-01: Toolchain managers with .git must not cause global node_modules to be flagged as Build code."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tqd-b01-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_nvm_git_does_not_flag_global_node_modules(self):
        from core import disk_rules, workspace_age

        nvm_root = os.path.join(self.tmp, ".nvm")
        os.makedirs(os.path.join(nvm_root, ".git"))
        pkg_dir = os.path.join(nvm_root, "versions", "node", "v25", "lib", "node_modules", "pkg")
        global_nm = os.path.join(pkg_dir, "node_modules")
        os.makedirs(global_nm)
        with open(os.path.join(pkg_dir, "package.json"), "w", encoding="utf-8") as fh:
            fh.write("{}")
        with open(os.path.join(global_nm, "a.js"), "w", encoding="utf-8") as fh:
            fh.write("console.log(1);")

        self.assertFalse(workspace_age.find_repo_root(global_nm))
        self.assertFalse(workspace_age.is_in_repo(global_nm))
        self.assertFalse(disk_rules.can_delete(global_nm))
        r = disk_rules.rule_for(global_nm)
        if r is not None:
            self.assertNotEqual(r.group, disk_rules.BUILD)

    def test_real_project_repo_node_modules_is_detected(self):
        from core import disk_rules, workspace_age

        real_repo = os.path.join(self.tmp, "projects", "my-app")
        os.makedirs(os.path.join(real_repo, ".git"))
        real_nm = os.path.join(real_repo, "node_modules")
        os.makedirs(real_nm)
        with open(os.path.join(real_repo, "package.json"), "w", encoding="utf-8") as fh:
            fh.write("{}")
        with open(os.path.join(real_nm, "index.js"), "w", encoding="utf-8") as fh:
            fh.write("module.exports = 1;")

        self.assertEqual(os.path.normpath(workspace_age.find_repo_root(real_nm)), os.path.normpath(real_repo))
        self.assertTrue(workspace_age.is_in_repo(real_nm))
        r = disk_rules.rule_for(real_nm)
        self.assertIsNotNone(r)
        self.assertEqual(r.group, disk_rules.BUILD)
        self.assertTrue(r.deletable)
        self.assertTrue(disk_rules.can_delete(real_nm))


class TestB02HuggingFaceBlobs(unittest.TestCase):
    """B-02: scan_hf_models skips .lock/.refs metadata, resolves symlinked blob sizes, and ignores missing dirs."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tqd-b02-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_scan_hf_models_skips_lock_refs_and_counts_real_blob_size(self):
        from core import paths

        hub = os.path.join(self.tmp, "hub")
        blobs_sub = os.path.join(hub, "blobs", "92")
        os.makedirs(blobs_sub)
        blob_file = os.path.join(blobs_sub, "abcdef0123456789")
        with open(blob_file, "wb") as fh:
            fh.write(b"M" * 8192)

        lock_file = os.path.join(blobs_sub, "abcdef0123456789.lock")
        refs_file = os.path.join(blobs_sub, "abcdef0123456789.refs")
        with open(lock_file, "wb") as fh:
            fh.write(b"")
        with open(refs_file, "w", encoding="utf-8") as fh:
            fh.write("models--org--model/snapshots/rev1/model.bin\n")

        snap_dir = os.path.join(hub, "models--org--model", "snapshots", "rev1")
        os.makedirs(snap_dir)
        os.symlink(blob_file, os.path.join(snap_dir, "model.bin"))

        with patch("core.paths.get_huggingface_cache_bases", return_value=[hub]):
            items, bases = paths.scan_hf_models()

        self.assertEqual(bases, [hub])
        item_paths = [it.path for it in items]
        self.assertFalse(any(p.endswith(".lock") or p.endswith(".refs") for p in item_paths), item_paths)

        model_items = [it for it in items if "org/model" in it.display_name]
        self.assertTrue(model_items, f"Expected org/model item, got {items}")
        total_model_size = sum(it.size for it in model_items)
        self.assertGreaterEqual(total_model_size, 8192)

    def test_scan_hf_models_missing_dir_does_not_raise(self):
        from core import paths

        missing = os.path.join(self.tmp, "does-not-exist", "hub")
        with patch("core.paths.get_huggingface_cache_bases", return_value=[missing]):
            items, bases = paths.scan_hf_models()
        self.assertEqual(items, [])
        self.assertEqual(bases, [missing])

    def test_scan_hf_models_skips_dotfiles_in_blobs(self):
        from core import paths

        hub = os.path.join(self.tmp, "hub")
        blobs_dir = os.path.join(hub, "blobs")
        blobs_sub = os.path.join(blobs_dir, "92")
        os.makedirs(blobs_sub)
        for dot in (os.path.join(blobs_dir, ".huggingface-shared-blobs"), os.path.join(blobs_sub, ".DS_Store")):
            with open(dot, "wb") as fh:
                fh.write(b"dot")

        with patch("core.paths.get_huggingface_cache_bases", return_value=[hub]):
            items, _ = paths.scan_hf_models()
        self.assertEqual(items, [], f"Expected dotfiles in blobs/ to be skipped, got {items}")


class TestB03OldVersionsSafety(unittest.TestCase):
    """B-03: /Applications/*.app/... and unsafe directories are excluded from scan_old_app_versions."""

    def test_applications_excluded_on_macos(self):
        from core import old_versions

        items, allowed = old_versions.scan_old_app_versions()
        for it in items:
            self.assertFalse(it.path.startswith("/Applications/"), f"Unsafe path emitted: {it.path}")
            self.assertTrue(is_safe_target(it.path, allowed), f"Item failed is_safe_target: {it.path}")
        for base in allowed:
            self.assertFalse(base.startswith("/Applications/"), f"Unsafe base emitted: {base}")

    def test_windows_unsafe_localappdata_dirs_excluded(self):
        from core import old_versions

        tmp = tempfile.mkdtemp(prefix="tqd-b03-win-")
        try:
            for unsafe in ("Temp", "Packages", "Microsoft", "Programs", "pip", "uv", "ms-playwright", "npm-cache"):
                for v in ("1.0", "2.0"):
                    os.makedirs(os.path.join(tmp, unsafe, v))
            os.makedirs(os.path.join(tmp, "RealApp", "app-1.0.0"))
            os.makedirs(os.path.join(tmp, "RealApp", "app-2.0.0"))

            with patch.object(old_versions, "IS_WIN", True), \
                 patch.object(old_versions, "IS_MAC", False), \
                 patch.dict(os.environ, {"LOCALAPPDATA": tmp, "ProgramFiles": "", "ProgramFiles(x86)": ""}, clear=False):
                items, _ = old_versions.scan_old_app_versions()

            flagged = [it.path for it in items]
            for unsafe in ("Temp", "Packages", "Microsoft", "Programs", "pip", "uv", "ms-playwright", "npm-cache"):
                self.assertFalse(any(os.path.join(tmp, unsafe) in p for p in flagged), flagged)
            self.assertTrue(any(os.path.join(tmp, "RealApp", "app-1.0.0") == p for p in flagged), flagged)
            self.assertFalse(any(os.path.join(tmp, "RealApp", "app-2.0.0") == p for p in flagged), flagged)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestB04CleanerCorrectnessAndSafety(unittest.TestCase):
    """B-04: Cleaner ignores missing files, preserves is_open guard, and checks docker returncode."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tqd-b04-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _make_cat(self, rule_id: str, items, bases=None, is_special=False):
        rule = CleanRule(
            id=rule_id,
            name=rule_id,
            description="",
            group="Test",
            default_selected=True,
            get_bases=(lambda b=bases or []: b),
            is_special=is_special,
        )
        cat = CategoryScanResult(rule)
        cat.selected = True
        cat.items = items
        cat.file_count = len(items)
        cat.total_size = sum(i.size for i in items)
        return cat

    def test_missing_files_do_not_increment_freed_or_deleted(self):
        missing = os.path.join(self.tmp, "already-gone.tmp")
        cat = self._make_cat("user_temp", [CleanItem(missing, 4096, "user_temp")], bases=[self.tmp])

        with patch("core.cleaner.open_files", return_value=set()):
            summary = Cleaner().clean([cat])

        self.assertEqual(summary["freed_bytes"], 0)
        self.assertEqual(summary["deleted_files"], 0)

    def test_open_files_are_skipped_and_real_files_deleted(self):
        open_p = os.path.join(self.tmp, "in_use.log")
        free_p = os.path.join(self.tmp, "stale.log")
        with open(open_p, "wb") as fh:
            fh.write(b"x" * 200)
        with open(free_p, "wb") as fh:
            fh.write(b"y" * 512)

        items = [CleanItem(open_p, 200, "user_temp"), CleanItem(free_p, 512, "user_temp")]
        cat = self._make_cat("user_temp", items, bases=[self.tmp])

        with patch("core.cleaner.open_files", return_value={os.path.realpath(open_p)}):
            summary = Cleaner().clean([cat])

        self.assertTrue(os.path.exists(open_p))
        self.assertFalse(os.path.exists(free_p))
        self.assertEqual(summary["deleted_files"], 1)
        self.assertEqual(summary["skipped_files"], 1)
        self.assertEqual(summary["freed_bytes"], 512)

    def test_docker_nonzero_returncode_does_not_mark_cleaned(self):
        cat = self._make_cat("docker_cache", [], is_special=True)
        failed_proc = subprocess.CompletedProcess(["docker"], returncode=1)

        with patch("core.cleaner.open_files", return_value=set()), \
             patch("core.cleaner.get_docker_scan_info", return_value=(4096, 1, [])), \
             patch("core.cleaner.subprocess.run", return_value=failed_proc):
            summary = Cleaner().clean([cat])

        self.assertFalse(summary["docker_cleaned"])
        self.assertEqual(summary["deleted_files"], 0)

    def test_docker_zero_returncode_marks_cleaned(self):
        cat = self._make_cat("docker_cache", [], is_special=True)
        ok_proc = subprocess.CompletedProcess(["docker"], returncode=0)

        with patch("core.cleaner.open_files", return_value=set()), \
             patch("core.cleaner.get_docker_scan_info", side_effect=[(4096, 1, []), (1024, 0, [])]), \
             patch("core.cleaner.subprocess.run", return_value=ok_proc):
            summary = Cleaner().clean([cat])

        self.assertTrue(summary["docker_cleaned"])
        self.assertEqual(summary["deleted_files"], 1)
        self.assertEqual(summary["freed_bytes"], 3072)


class TestB05ProtectedPathsAndMacUpdaters(unittest.TestCase):
    """B-05: Aerials/com.apple.* not auto-deletable, ~/.aws & ~/.kube & system paths protected, Mac Caches updaters covered."""

    def test_apple_wallpaper_aerial_and_caches_not_auto_deletable(self):
        from core import disk_rules

        home = os.path.expanduser("~")
        aerial = os.path.join(home, "Library", "Application Support", "com.apple.wallpaper", "aerials", "videos", "test.mov")
        apple_zip = os.path.join(home, "Library", "Caches", "com.apple.SoftwareUpdate", "pkg.zip")
        app_sup_zip = os.path.join(home, "Library", "Application Support", "Caches", "zalo-updater", "update.zip")

        with patch("core.vibecoding.IS_MAC", True), \
             patch("os.path.exists", return_value=True), \
             patch("os.path.ismount", return_value=False), \
             patch("os.path.islink", return_value=False):
            self.assertFalse(disk_rules.can_delete(aerial, manual=False))
            self.assertFalse(disk_rules.can_delete(apple_zip, manual=False))
            self.assertFalse(disk_rules.can_delete(app_sup_zip, manual=False))

    def test_sensitive_and_system_paths_protected_even_on_manual_delete(self):
        from core import disk_rules

        home = os.path.expanduser("~")
        protected = [
            os.path.join(home, ".aws", "credentials"),
            os.path.join(home, ".kube", "config"),
            "/private/var/db/auth.db",
            "/private/etc/hosts",
            "/cores/core.1234",
        ]
        with patch("os.path.exists", return_value=True), \
             patch("os.path.ismount", return_value=False), \
             patch("os.path.islink", return_value=False):
            for p in protected:
                self.assertFalse(disk_rules.can_delete(p, manual=False), f"Auto delete must block {p}")
                self.assertFalse(disk_rules.can_delete(p, manual=True), f"Manual delete must block {p}")

    def test_macos_updaters_covers_application_support_caches(self):
        from core import updaters

        tmp_home = tempfile.mkdtemp(prefix="tqd-b05-upd-")
        try:
            zalo_upd = os.path.join(tmp_home, "Library", "Application Support", "Caches", "zalo-updater")
            os.makedirs(zalo_upd)
            zip_path = os.path.join(zalo_upd, "ZaloSetup.zip")
            with open(zip_path, "wb") as fh:
                fh.write(b"Z" * 1024)

            with patch.object(updaters, "IS_MAC", True), \
                 patch.object(updaters, "IS_WIN", False), \
                 patch("core.updaters.os.path.expanduser", return_value=tmp_home):
                items, bases = updaters.scan_app_updaters()

            self.assertTrue(any(zalo_upd in it.path for it in items), items)
            self.assertTrue(any(zalo_upd in b for b in bases), bases)
        finally:
            shutil.rmtree(tmp_home, ignore_errors=True)

    def test_top_level_normalizes_trailing_slashes_and_dots(self):
        from core.disk_scan import top_level

        base = os.path.join(tempfile.gettempdir(), "tqd-top-level-test")
        child = os.path.join(base, "sub")
        res = top_level([base + os.sep, os.path.join(base, ".", "sub"), child])
        self.assertEqual(len(res), 1, res)


class TestB06UserTempDeduplication(unittest.TestCase):
    """B-06: get_user_temp_bases deduplicates trailing-slash and case duplicates."""

    def test_deduplicates_trailing_slash_and_case_variants(self):
        from core import paths

        tmp = tempfile.mkdtemp(prefix="tqd-b06-")
        try:
            temp_dir = os.path.join(tmp, "Temp")
            os.makedirs(temp_dir)

            with patch.object(paths, "IS_WIN", True), \
                 patch.dict(os.environ, {"TEMP": temp_dir + os.sep, "LOCALAPPDATA": tmp}, clear=False):
                bases = paths.get_user_temp_bases()
            self.assertEqual(len(bases), 1, bases)

            with patch.object(paths, "IS_WIN", True), \
                 patch("core.paths.os.path.normcase", side_effect=ntpath.normcase), \
                 patch.dict(os.environ, {"TEMP": temp_dir.upper() + os.sep, "LOCALAPPDATA": tmp.lower()}, clear=False), \
                 patch("core.paths.os.path.exists", return_value=True):
                bases_case = paths.get_user_temp_bases()
            self.assertEqual(len(bases_case), 1, bases_case)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestB07AppsMacAndUpdate(unittest.TestCase):
    """B-07: Broken .app symlink doesn't crash mac_apps; empty REPO returns None; update download sanitizes filename."""

    def test_broken_app_symlink_does_not_crash_mac_apps(self):
        from core import apps_mac

        tmp = tempfile.mkdtemp(prefix="tqd-b07-mac-")
        try:
            os.symlink("/nonexistent/Missing.app", os.path.join(tmp, "Broken.app"))
            good_contents = os.path.join(tmp, "Good.app", "Contents")
            os.makedirs(good_contents)
            with open(os.path.join(good_contents, "Info.plist"), "wb") as fh:
                plistlib.dump({"CFBundleIdentifier": "com.example.good", "CFBundleName": "Good"}, fh)
            with open(os.path.join(good_contents, "bin"), "wb") as fh:
                fh.write(b"x" * 64)

            orig_roots = apps_mac.ROOTS[:]
            apps_mac.ROOTS[:] = [tmp]
            try:
                with patch("core.apps_mac._last_used", side_effect=lambda ps: [None] * len(ps)):
                    apps = apps_mac.mac_apps()
            finally:
                apps_mac.ROOTS[:] = orig_roots

            self.assertEqual([a.name for a in apps], ["Good"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_update_latest_returns_none_when_repo_empty(self):
        from core import update

        with patch.object(update, "REPO", ""), \
             patch("core.update.subprocess.run") as mock_run:
            self.assertIsNone(update.latest("0.0.1"))
            mock_run.assert_not_called()

    def test_update_download_sanitizes_filename_and_checks_exists(self):
        from core import update

        created_paths = []

        class FakeProc:
            returncode = 0

            def __init__(self, cmd, write_file=True):
                out_idx = cmd.index("-o") + 1
                dest = cmd[out_idx]
                created_paths.append(dest)
                if write_file:
                    with open(dest, "wb") as fh:
                        fh.write(b"12345")

            def poll(self):
                return 0

        info = {"name": "../../evil.dmg", "url": "https://example.com/evil.dmg", "size": 5, "digest": ""}
        try:
            with patch("core.update.subprocess.Popen", side_effect=lambda cmd, **kw: FakeProc(cmd, True)):
                dest = update.download(info)
            self.assertEqual(os.path.dirname(os.path.abspath(dest)), os.path.abspath(tempfile.gettempdir()))
            self.assertEqual(os.path.basename(dest), "evil.dmg")

            with patch("core.update.subprocess.Popen", side_effect=lambda cmd, **kw: FakeProc(cmd, False)):
                with self.assertRaises(OSError):
                    update.download({"name": "missing.dmg", "url": "https://example.com/m.dmg", "size": 5, "digest": ""})
        finally:
            for p in created_paths:
                if os.path.exists(p):
                    os.remove(p)


class TestB08WebAndMainGuards(unittest.TestCase):
    """B-08: _short prefix boundary, None _tree guards, SystemApi bounds/OS guards, _emit per-channel & settings fallback."""

    def test_short_does_not_mangle_sibling_home_prefix(self):
        from web import disk as web_disk

        home = web_disk.HOME.rstrip("\\/")
        sibling = home + "2" + os.sep + "foo"
        inside = home + os.sep + "foo"
        self.assertEqual(web_disk._short(sibling), sibling)
        self.assertEqual(web_disk._short(inside), "~" + os.sep + "foo")

    def test_disk_api_none_tree_guards(self):
        from web.disk import DiskApi

        class DummyDisk(DiskApi):
            def __init__(self):
                self._tree = None
                self._sugg = None
                self._stop_disk = False

            def _emit(self, *args, **kwargs):
                pass

        d = DummyDisk()
        self.assertEqual(d.disk_sugg(), [])
        self.assertEqual(d.disk_big(), [])
        res_dir = d.disk_dir("/tmp")
        self.assertIsInstance(res_dir, dict)
        self.assertEqual(res_dir.get("rows", []), [])
        res_del = d.disk_delete(["/tmp/nonexistent"], False)
        self.assertEqual(res_del.get("done", []), [])

    def test_system_api_guards(self):
        from web.system import SystemApi

        class DummySystem(SystemApi):
            def __init__(self):
                self._apps = [
                    InstalledApp("App0", 100, "/Applications/App0.app", "/Applications/App0.app"),
                    InstalledApp("App1", 200, "/Applications/App1.app", "/Applications/App1.app"),
                ]
                self._upd = None
                self._win = None
                self._elev = SimpleNamespace(ready=False, close=lambda: None)

            def _emit(self, *args, **kwargs):
                pass

        s = DummySystem()
        r_oob = s.apps_uninstall(5)
        self.assertFalse(r_oob["ok"])
        r_neg = s.apps_uninstall(-1)
        self.assertFalse(r_neg["ok"])
        r_bool_true = s.apps_uninstall(True)
        self.assertFalse(r_bool_true["ok"])
        r_bool_false = s.apps_uninstall(False)
        self.assertFalse(r_bool_false["ok"])

        # Should not raise when _upd is None
        res_upd = s.update_install()
        self.assertIsInstance(res_upd, (str, type(None)))

        # Should not call os.startfile on non-Windows
        with patch("web.system.IS_WIN", False), \
             patch("os.startfile", create=True) as mock_startfile:
            s.docker_compact()
            mock_startfile.assert_not_called()

    def test_main_emit_per_channel_throttling_and_window_safety(self):
        import main

        api = main.Api()
        calls = []
        api._win = SimpleNamespace(evaluate_js=lambda js: calls.append(js))

        api._emit({"t": "status", "text": "one"}, every=10.0)
        api._emit({"t": "status", "text": "two"}, every=10.0)
        api._emit({"t": "cat", "cat": {"id": "user_temp"}}, every=10.0)

        self.assertEqual(len(calls), 2, f"Expected status throttled but cat emitted: {calls}")
        self.assertIn('"t": "status"', calls[0])
        self.assertIn('"t": "cat"', calls[1])

        api._win = SimpleNamespace(evaluate_js=lambda _js: (_ for _ in ()).throw(RuntimeError("closed")))
        api._emit({"t": "disk", "text": "ok"})  # must not raise

        api._win = None
        api._emit({"t": "progress", "ratio": 0.5})  # must not raise

    def test_main_settings_isolated_to_tqd_cleaner(self):
        import importlib
        import main

        self.assertIn("TQD-Cleaner", main.SETTINGS)
        tmp = tempfile.mkdtemp(prefix="tqd-b08-cfg-")
        try:
            unrelated = os.path.join(tmp, "Kleaner", "settings.json")
            os.makedirs(os.path.dirname(unrelated))
            with open(unrelated, "w", encoding="utf-8") as fh:
                json.dump({"theme": "light", "fast": True}, fh)

            tqd_cfg = os.path.join(tmp, "TQD-Cleaner", "settings.json")
            with patch.dict(os.environ, {"LOCALAPPDATA": tmp}, clear=False), \
                 patch("os.path.expanduser", side_effect=lambda p: p.replace("~", tmp)):
                importlib.reload(main)
                self.assertEqual(main._settings(), {})
                os.makedirs(os.path.dirname(tqd_cfg))
                with open(tqd_cfg, "w", encoding="utf-8") as fh:
                    json.dump({"theme": "light"}, fh)
                self.assertEqual(main._settings().get("theme"), "light")
        finally:
            importlib.reload(main)
            shutil.rmtree(tmp, ignore_errors=True)

    def test_quick_and_disk_reject_string_sequence_coercion(self):
        from web.disk import DiskApi
        from web.quick import QuickApi

        class DummyQuick(QuickApi):
            def __init__(self):
                self._res = {}
                self._scanner = SimpleNamespace(cancel=lambda: None)
                self._cleaner = Cleaner()

            def _emit(self, *args, **kwargs):
                pass

        class DummyDisk(DiskApi):
            def __init__(self):
                self._tree = None
                self._sugg = None
                self._stop_disk = False

            def _emit(self, *args, **kwargs):
                pass

        with self.assertRaises(TypeError):
            DummyQuick().clean("user_temp")
        with self.assertRaises(TypeError):
            DummyDisk().disk_delete("abc", True)


class TestSecurityAndPathHardening(unittest.TestCase):
    """Challenger regression tests: symlink escape guards and disk_scan.forget trailing-slash handling."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tqd-sec-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_symlink_escape_rejected_by_safety_scanner_cleaner_and_disk_rules(self):
        from core import disk_rules
        from core.scanner import Scanner

        allowed = os.path.join(self.tmp, "allowed")
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(allowed)
        os.makedirs(outside)
        keep_me = os.path.join(outside, "keep_me.txt")
        with open(keep_me, "wb") as fh:
            fh.write(b"important")

        link_dir = os.path.join(allowed, "link_dir")
        os.symlink(outside, link_dir, target_is_directory=True)
        escaped_path = os.path.join(link_dir, "keep_me.txt")

        self.assertFalse(is_safe_target(escaped_path, [allowed]))
        desktop = os.path.expanduser("~/Desktop")
        if os.path.isdir(desktop):
            link_desk = os.path.join(allowed, "link_desk")
            os.symlink(desktop, link_desk, target_is_directory=True)
            self.assertFalse(is_safe_target(os.path.join(link_desk, "keep_me.txt"), [allowed]))

        rule = CleanRule(
            id="sym_test",
            name="sym_test",
            description="",
            group="Test",
            default_selected=True,
            get_bases=lambda: [allowed],
        )
        res = Scanner([rule]).scan()
        self.assertEqual(res[0].items, [])

        # Even if a CleanItem is fabricated pointing through the symlink, Cleaner must block it
        res[0].items = [CleanItem(escaped_path, 9, "sym_test")]
        with patch("core.cleaner.open_files", return_value=set()):
            summary = Cleaner().clean(res)
        self.assertEqual(summary["deleted_files"], 0)
        self.assertEqual(summary["skipped_files"], 1)
        self.assertTrue(os.path.exists(keep_me))

        self.assertFalse(disk_rules.can_delete(escaped_path, manual=True))

    def test_disk_scan_forget_with_trailing_slash_root(self):
        from core.disk_scan import forget, scan_disk

        root_dir = os.path.join(self.tmp, "root_dir")
        sub_dir = os.path.join(root_dir, "sub_dir")
        os.makedirs(sub_dir)
        with open(os.path.join(sub_dir, "file.bin"), "wb") as fh:
            fh.write(b"A" * 2048)
        with open(os.path.join(root_dir, "keep.bin"), "wb") as fh:
            fh.write(b"B" * 1024)

        tree = scan_disk(root_dir + os.sep, keep_min=0)
        before = tree.sizes[tree.root]
        sub_size = tree.sizes[sub_dir]
        self.assertGreaterEqual(sub_size, 2048)

        forget(tree, sub_dir)
        self.assertNotIn(sub_dir, tree.sizes)
        self.assertEqual(tree.sizes[tree.root], before - sub_size)

    def test_forbidden_self_junction_does_not_block_sibling_temp(self):
        from core import safety

        local_dir = os.path.join(self.tmp, "FakeLocalAppData")
        temp_dir = os.path.join(local_dir, "Temp")
        app_data_link = os.path.join(local_dir, "Application Data")
        sample_log = os.path.join(temp_dir, "foo.log")
        os.makedirs(temp_dir)
        with open(sample_log, "wb") as fh:
            fh.write(b"ok")
        os.symlink(local_dir, app_data_link, target_is_directory=True)

        self.assertNotEqual(safety.normalize_path(app_data_link), safety.normalize_path(local_dir))
        fake_forbidden = [safety.normalize_path(app_data_link)]
        with patch.object(safety, "NORM_FORBIDDEN_ROOTS", fake_forbidden):
            self.assertTrue(safety.is_safe_target(sample_log, [temp_dir]))
            self.assertFalse(safety.is_safe_target(app_data_link, [local_dir]))


if __name__ == "__main__":
    unittest.main()
