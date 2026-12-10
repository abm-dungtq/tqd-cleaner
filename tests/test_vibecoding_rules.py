"""Vibecoding rules, Deep Clean patterns, safety boundaries, and CI line-limit tests."""

import os
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core import disk_rules, rules
from core.safety import is_safe_target


class TestVibecodingRulesAndSafety(unittest.TestCase):
    """Verify 'Vibecoding & AI' group, rule attributes, Deep Clean rules, and sensitive path protection."""

    def test_vibecoding_group_and_required_rules_present(self):
        by_id = {r.id: r for r in rules.RULES}
        expected = {
            "ide_vsix_cache": {"default": True, "min_age": 0},
            "ide_runtime_caches": {"default": False, "min_age": 24},
            "ai_agent_caches": {"default": False, "min_age": 48},
            "vibecoding_toolchains": {"default": False, "min_age": 0},
            "npm_pip_cache": {"default": False, "min_age": 0},
            "docker_cache": {"default": False, "min_age": 0},
            "huggingface_cache": {"default": False, "min_age": 0},
        }
        for rid, spec in expected.items():
            self.assertIn(rid, by_id, f"Missing rule {rid}")
            r = by_id[rid]
            self.assertEqual(r.group, "Vibecoding & AI", f"{rid} must belong to 'Vibecoding & AI'")
            self.assertEqual(r.default_selected, spec["default"], f"{rid} default_selected mismatch")
            if spec["min_age"]:
                self.assertEqual(r.min_age_hours, spec["min_age"], f"{rid} min_age_hours mismatch")

    def test_sensitive_paths_never_targeted_by_rules_or_safety(self):
        home = os.path.expanduser("~")
        sensitive = [
            os.path.join(home, ".claude.json"),
            os.path.join(home, ".claude", "settings.json"),
            os.path.join(home, ".ssh", "id_ed25519"),
            os.path.join(home, ".gnupg", "secring.gpg"),
            os.path.join(home, ".aws", "credentials"),
            os.path.join(home, ".kube", "config"),
            os.path.join(home, "Library", "Keychains", "login.keychain-db"),
            os.path.join(home, "Documents", "secret.env"),
            os.path.join(home, "Desktop", ".env"),
        ]
        all_bases = []
        for r in rules.RULES:
            bases = r.get_bases()
            all_bases.extend(bases)
            for sp in sensitive:
                norm_sp = os.path.normcase(os.path.abspath(sp))
                for b in bases:
                    norm_b = os.path.normcase(os.path.abspath(b))
                    self.assertFalse(
                        norm_sp == norm_b or norm_sp.startswith(norm_b + os.sep),
                        f"Rule {r.id} base {b} covers sensitive path {sp}",
                    )
                self.assertFalse(is_safe_target(sp, bases), f"is_safe_target allowed {sp} in {r.id}")

        with patch("os.path.exists", return_value=True), \
             patch("os.path.ismount", return_value=False), \
             patch("os.path.islink", return_value=False):
            for sp in sensitive:
                self.assertFalse(disk_rules.can_delete(sp, manual=False), f"can_delete(manual=False) allowed {sp}")

        # Credentials & keychains must also remain blocked under manual delete
        for cred in sensitive[2:7]:
            with patch("os.path.exists", return_value=True), \
                 patch("os.path.ismount", return_value=False), \
                 patch("os.path.islink", return_value=False):
                self.assertFalse(disk_rules.can_delete(cred, manual=True), f"can_delete(manual=True) allowed {cred}")

    def test_deep_clean_vibecoding_build_and_cache_rules(self):
        tmp = tempfile.mkdtemp(prefix="tqd-vibe-deep-")
        try:
            repo = os.path.join(tmp, "vibe-app")
            os.makedirs(os.path.join(repo, ".git"))
            for artifact in (".nuxt", ".svelte-kit", ".astro", ".vite", ".pytest_cache", ".ruff_cache", ".mypy_cache", "__pycache__"):
                p = os.path.join(repo, artifact)
                os.makedirs(p)
                r = disk_rules.rule_for(p)
                self.assertIsNotNone(r, f"Expected Deep Clean rule for {artifact}")
                self.assertEqual(r.group, disk_rules.BUILD)
                self.assertTrue(r.deletable)

            home = os.path.expanduser("~")
            cache_samples = [
                os.path.join(home, ".bun", "install", "cache"),
                os.path.join(home, "Library", "Caches", "ms-playwright"),
                os.path.join(home, ".cache", "puppeteer"),
                os.path.join(home, ".cache", "ruff"),
                os.path.join(home, ".cache", "mypy"),
                os.path.join(home, ".cache", "turbo"),
            ]
            for cp in cache_samples:
                r = disk_rules.rule_for(cp)
                self.assertIsNotNone(r, f"Expected Deep Clean CACHE rule for {cp}")
                self.assertEqual(r.group, disk_rules.CACHE)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_python_files_under_300_lines_ci_invariant(self):
        targets = [os.path.join(ROOT, "main.py")]
        for sub in ("core", "web"):
            d = os.path.join(ROOT, sub)
            for fn in sorted(os.listdir(d)):
                if fn.endswith(".py"):
                    targets.append(os.path.join(d, fn))
        violations = []
        for path in targets:
            with open(path, encoding="utf-8") as fh:
                lines = sum(1 for _ in fh)
            if lines > 300:
                violations.append((os.path.relpath(path, ROOT), lines))
        self.assertEqual(violations, [], f"Files exceeding 300 lines: {violations}")


if __name__ == "__main__":
    unittest.main()
