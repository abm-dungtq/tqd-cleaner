"""Audit tests verifying clean-room MIT standalone separation for TQD-Cleaner."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


class TestStandaloneSeparationAudit(unittest.TestCase):
    def test_license_is_pure_mit_without_proprietary_clauses(self):
        lic_path = os.path.join(ROOT, "LICENSE")
        with open(lic_path, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("MIT License", text)
        self.assertIn("Copyright (c) 2026 TQD (TQD-Cleaner)", text)
        self.assertIn("Kleaner v2.1.1", text)
        for forbidden in ("GIẤY PHÉP SỬ DỤNG KLEANER", "sonbeat@kick.vn", "KLEANER LICENSE", "2.1.2"):
            self.assertNotIn(forbidden, text)

    def test_replaced_legacy_files_removed(self):
        removed = [
            "core/disk_risk.py",
            "core/projects.py",
            "tools/third-party-notices.py",
            "webui/src/ui/Tip.tsx",
            "docs/images/deep.png",
            "docs/images/health.png",
            "docs/images/quick.png",
            "docs/images/social-preview.png",
        ]
        for rel in removed:
            self.assertFalse(os.path.exists(os.path.join(ROOT, rel)), f"Expected removed: {rel}")

    def test_new_brand_assets_and_standalone_files_exist(self):
        required = [
            "assets/logo.svg",
            "logo.png",
            "webui/public/logo.png",
            "icon.ico",
            "pyproject.toml",
            "core/path_risk.py",
            "core/workspace_age.py",
            "tools/generate_notices.py",
            "webui/src/ui/Tooltip.tsx",
        ]
        for rel in required:
            p = os.path.join(ROOT, rel)
            self.assertTrue(os.path.isfile(p), f"Missing required standalone file: {rel}")
            self.assertGreater(os.path.getsize(p), 0, f"Empty file: {rel}")

    def test_update_version_and_arch_asset_matching(self):
        from core import update

        self.assertEqual(update.VERSION, "1.1.0")
        self.assertEqual(update.REPO, "abm-dungtq/tqd-cleaner")
        assets = [
            {"name": "TQD-Cleaner-Setup.exe"},
            {"name": "TQD-Cleaner-macOS-arm64.dmg"},
            {"name": "TQD-Cleaner-macOS-x64.dmg"},
        ]
        self.assertEqual(update._pick_asset(assets, "darwin", "arm64")["name"], "TQD-Cleaner-macOS-arm64.dmg")
        self.assertEqual(update._pick_asset(assets, "darwin", "x86_64")["name"], "TQD-Cleaner-macOS-x64.dmg")
        self.assertEqual(update._pick_asset(assets, "win32", "AMD64")["name"], "TQD-Cleaner-Setup.exe")

    def test_app_info_and_vibe_guards_settings_path(self):
        from core import vibe_guards
        from main import Api

        info = Api().app_info()
        self.assertEqual(info["name"], "TQD-Cleaner")
        self.assertEqual(info["version"], "1.1.0")
        self.assertEqual(info["license"], "MIT")
        self.assertEqual(info["repo_url"], "https://github.com/abm-dungtq/tqd-cleaner")
        self.assertEqual(info["author"]["name"], "DũngTQ")
        self.assertEqual(info["author"]["phone"], "0976202028")
        self.assertEqual(info["author"]["website"], "Tqd.me")
        self.assertEqual(info["author"]["url"], "https://tqd.me")
        self.assertNotIn("sonbeat/kleaner", info["repo_url"])
        self.assertFalse(hasattr(vibe_guards, "LEGACY_SETTINGS_PATH"))


if __name__ == "__main__":
    unittest.main()
