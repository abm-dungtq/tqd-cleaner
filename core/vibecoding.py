"""Quy tắc và đường dẫn dọn rác Vibecoding & AI (Windows & macOS)."""

import os
from typing import List

from .common import IS_MAC, IS_WIN

VIBE_GROUP = "Vibecoding & AI"

_IDES = (
    "Code",
    "Code - Insiders",
    "VSCodium",
    "Cursor",
    "Windsurf",
    "Antigravity",
    "Kiro",
    "Trae",
)

VIBE_BUILD_PATTERN = (
    r"\\(\.next|\.nuxt|\.svelte-kit|\.astro|\.vite|\.turbo|\.parcel-cache|\.angular\\cache|"
    r"\.dart_tool|\.pytest_cache|\.ruff_cache|\.mypy_cache|__pycache__|coverage|htmlcov|\.eslintcache)$"
)

VIBE_CACHE_PATTERN = (
    r"\\(\.cache\\(bun\\install\\cache|ms-playwright|puppeteer|ruff|mypy|turbo|turborepo)|"
    r"library\\caches\\(ms-playwright|puppeteer|ruff|mypy|turbo|turborepo)|"
    r"appdata\\local\\(ms-playwright|bun\\install\\cache|ruff\\cache|mypy)|"
    r"\.bun\\install\\cache)$"
)


def dedup_existing(candidates: List[str]) -> List[str]:
    """Lọc đường dẫn tồn tại (bỏ qua symlink) và khử trùng lặp theo đường dẫn chuẩn hoá."""
    out: List[str] = []
    seen = set()
    for p in candidates:
        if not p:
            continue
        cleaned = p.rstrip("\\/") or p
        if os.path.islink(cleaned) or not os.path.exists(cleaned):
            continue
        norm = os.path.normcase(os.path.realpath(cleaned))
        if norm not in seen:
            seen.add(norm)
            out.append(os.path.abspath(cleaned) if len(cleaned) > 3 else cleaned)
    return out


def _ide_app_root() -> str:
    if IS_WIN:
        return os.environ.get("APPDATA", "")
    return os.path.join(os.path.expanduser("~"), "Library", "Application Support")


def get_ide_vsix_cache_bases() -> List[str]:
    root = _ide_app_root()
    if not root:
        return []
    targets = [
        os.path.join(root, ide, sub)
        for ide in _IDES
        for sub in ("CachedExtensionVSIXs", "CachedData")
    ]
    return dedup_existing(targets)


def get_ide_runtime_cache_bases() -> List[str]:
    root = _ide_app_root()
    if not root:
        return []
    targets = [
        os.path.join(root, ide, sub)
        for ide in _IDES
        for sub in ("Cache", "Code Cache", "GPUCache", "Crashpad", "logs")
    ]
    return dedup_existing(targets)


def get_ai_agent_cache_bases() -> List[str]:
    home = os.path.expanduser("~")
    targets = [
        os.path.join(home, ".claude", "debug"),
        os.path.join(home, ".claude", "shell-snapshots"),
        os.path.join(home, ".codex", "log"),
        os.path.join(home, ".gemini", "tmp"),
        os.path.join(home, ".cursor", "logs"),
        os.path.join(home, ".cache", "prisma"),
        os.path.join(home, ".cache", "turborepo"),
        os.path.join(home, ".cache", "puppeteer"),
    ]
    if IS_WIN:
        local = os.environ.get("LOCALAPPDATA", "")
        appdata = os.environ.get("APPDATA", "")
        if local:
            targets.extend([
                os.path.join(local, "ms-playwright"),
                os.path.join(local, "claude-cli-nodejs", "Cache"),
            ])
        if appdata:
            targets.append(os.path.join(appdata, "Cursor", "logs"))
    elif IS_MAC:
        caches = os.path.join(home, "Library", "Caches")
        targets.extend([
            os.path.join(caches, "ms-playwright"),
            os.path.join(caches, "claude-cli-nodejs"),
        ])
    return dedup_existing(targets)


def get_vibecoding_toolchain_bases() -> List[str]:
    home = os.path.expanduser("~")
    targets = [
        os.path.join(home, ".cache", "uv"),
        os.path.join(home, ".bun", "install", "cache"),
        os.path.join(home, ".pnpm-store"),
        os.path.join(home, ".cache", "go-build"),
        os.path.join(home, ".cache", "ruff"),
        os.path.join(home, ".cache", "mypy"),
        os.path.join(home, ".cache", "pip"),
        os.path.join(home, ".cargo", "registry", "cache"),
    ]
    if IS_WIN:
        local = os.environ.get("LOCALAPPDATA", "")
        if local:
            targets.extend([
                os.path.join(local, "uv", "cache"),
                os.path.join(local, "pnpm", "store"),
                os.path.join(local, "bun", "install", "cache"),
                os.path.join(local, "go-build"),
                os.path.join(local, "ruff", "cache"),
                os.path.join(local, "mypy"),
            ])
    elif IS_MAC:
        caches = os.path.join(home, "Library", "Caches")
        targets.extend([
            os.path.join(caches, "uv"),
            os.path.join(caches, "pnpm"),
            os.path.join(caches, "go-build"),
            os.path.join(caches, "ruff"),
            os.path.join(caches, "mypy"),
        ])
    return dedup_existing(targets)


_HOME = os.path.realpath(os.path.expanduser("~"))
_APPLE_PREFIXES = (
    os.path.normcase(os.path.join(_HOME, "Library", "Application Support")) + os.sep + "com.apple.",
    os.path.normcase(os.path.join(_HOME, "Library", "Caches")) + os.sep + "com.apple.",
)
_APP_CACHE_PREFIXES = (
    os.path.normcase(os.path.join(_HOME, "Library", "Caches")) + os.sep,
    os.path.normcase(os.path.join(_HOME, "Library", "Application Support", "Caches")) + os.sep,
)


def is_apple_protected_cache(path: str) -> bool:
    """Bỏ qua dữ liệu hệ thống com.apple.* trong ~/Library/Application Support và ~/Library/Caches."""
    if not IS_MAC or not path:
        return False
    norm = os.path.normcase(os.path.realpath(path))
    return any(norm.startswith(pref) for pref in _APPLE_PREFIXES)


def is_excluded_media_or_archive(path: str) -> bool:
    """Bỏ qua com.apple.* và dữ liệu app/updater trong Library/Caches khỏi luật xoá media/archive tự động."""
    if not IS_MAC or not path:
        return False
    norm = os.path.normcase(os.path.realpath(path))
    return any(norm.startswith(pref) for pref in _APPLE_PREFIXES + _APP_CACHE_PREFIXES)
