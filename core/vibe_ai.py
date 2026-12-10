"""Quét rác Vibecoding & AI (Pillar A & C): workspaceStorage, blob mồ côi, browser cũ, _npx/uvx, sandbox."""

import json
import os
import re
import tempfile
import time
from typing import List, Set, Tuple
from urllib.parse import unquote, urlparse

from .common import IS_MAC, IS_WIN, CleanItem, disk_bytes, make_open_checker, open_files
from .vibe_guards import dedup_dir_size
from .vibecoding import dedup_existing

_IDES = ("Code", "Code - Insiders", "VSCodium", "Cursor", "Windsurf", "Antigravity", "Kiro", "Trae")
_SANDBOX_PREFIXES = ("claude-", "codex-", "playwright-", "puppeteer_dev_profile-", "tsx-", "vite-")
_VER_TAIL = re.compile(r"^([a-zA-Z0-9_.-]+?)[-_]v?(\d+(?:\.\d+)*)$")


def _file_uri_to_path(uri: str) -> str:
    if not isinstance(uri, str) or not uri.lower().startswith("file://"):
        return ""
    parsed = urlparse(uri)
    path = unquote(parsed.path or "")
    if IS_WIN and len(path) >= 3 and path[0] == "/" and path[2] == ":":
        path = path[1:].replace("/", "\\")
    elif parsed.netloc and IS_WIN:
        path = f"\\\\{parsed.netloc}{path}".replace("/", "\\")
    return path


def _workspace_storage_roots() -> List[str]:
    base = os.environ.get("APPDATA", "") if IS_WIN else os.path.join(os.path.expanduser("~"), "Library", "Application Support")
    if not base:
        return []
    return dedup_existing([os.path.join(base, ide, "User", "workspaceStorage") for ide in _IDES])


def scan_orphaned_workspace_storage() -> Tuple[List[CleanItem], List[str]]:
    """Quét workspaceStorage của IDE có target folder cục bộ không còn tồn tại (bỏ qua remote/SSH/WSL)."""
    roots = _workspace_storage_roots()
    items: List[CleanItem] = []
    for root in roots:
        ide = os.path.basename(os.path.dirname(os.path.dirname(root)))
        try:
            with os.scandir(root) as it:
                entries = list(it)
        except OSError:
            continue
        for e in entries:
            if e.is_symlink() or not e.is_dir(follow_symlinks=False):
                continue
            ws_json = os.path.join(e.path, "workspace.json")
            if not os.path.isfile(ws_json):
                continue
            try:
                with open(ws_json, encoding="utf-8") as fh:
                    meta = json.load(fh)
            except (OSError, ValueError):
                continue
            raw_uri = meta.get("folder") or meta.get("workspace") or ""
            if isinstance(raw_uri, dict):
                raw_uri = raw_uri.get("configPath") or raw_uri.get("uri") or ""
            target = _file_uri_to_path(raw_uri)
            if not target or os.path.exists(target):
                continue
            sz, _ = dedup_dir_size(e.path)
            name = os.path.basename(target.rstrip("\\/")) or target
            items.append(CleanItem(
                path=e.path, size=sz, category_id="ide_workspace_orphans",
                is_dir=True, display_name=f"{ide} · {name} (thư mục đã xoá)",
            ))
    return items, roots


def scan_superseded_browsers() -> Tuple[List[CleanItem], List[str]]:
    """Giữ bản mới nhất mỗi engine trong Playwright/Puppeteer/Selenium, gợi ý bản cũ hơn."""
    home = os.path.expanduser("~")
    candidates = [os.path.join(home, ".cache", "puppeteer"), os.path.join(home, ".cache", "selenium")]
    if IS_WIN:
        local = os.environ.get("LOCALAPPDATA", "")
        if local:
            candidates.append(os.path.join(local, "ms-playwright"))
    elif IS_MAC:
        candidates.append(os.path.join(home, "Library", "Caches", "ms-playwright"))
    roots = [os.path.realpath(r) for r in dedup_existing(candidates)]
    opened = open_files()
    items: List[CleanItem] = []
    for root in roots:
        buckets = {}
        try:
            with os.scandir(root) as it:
                for e in it:
                    if e.is_symlink() or not e.is_dir(follow_symlinks=False):
                        continue
                    m = _VER_TAIL.match(e.name)
                    if not m:
                        continue
                    eng, ver = m.group(1).lower(), tuple(int(x) for x in m.group(2).split("."))
                    buckets.setdefault(eng, []).append((ver, e.path, e.name))
        except OSError:
            continue
        for eng_list in buckets.values():
            if len(eng_list) <= 1:
                continue
            eng_list.sort(key=lambda x: x[0], reverse=True)
            for _, p, name in eng_list[1:]:
                rp = os.path.realpath(p) + os.sep
                if opened and any(op.startswith(rp) for op in opened):
                    continue
                sz, _ = dedup_dir_size(p)
                items.append(CleanItem(p, sz, "browser_revisions", True, f"Browser cũ: {name}"))
    return items, roots


def _pinned_mcp_names(home: str) -> Set[str]:
    blob = ""
    for cfg in (os.path.join(home, ".claude.json"), os.path.join(home, ".codex", "config.toml"),
                os.path.join(home, ".cursor", "mcp.json")):
        try:
            with open(cfg, encoding="utf-8", errors="ignore") as fh:
                blob += "\n" + fh.read(512_000)
        except OSError:
            continue
    return set(re.findall(r"@[a-z0-9_.-]+/[a-z0-9_.-]+|[a-z0-9_.-]*mcp[a-z0-9_.-]*", blob.lower()))


def scan_ephemeral_tool_envs() -> Tuple[List[CleanItem], List[str]]:
    """Quét _npx quá hạn (>14d, bỏ qua MCP đã pin), uv archive-v0, pipx, Zed/Copilot cache."""
    home, now = os.path.expanduser("~"), time.time()
    items: List[CleanItem] = []
    allowed: List[str] = []
    pinned_mcps = _pinned_mcp_names(home)
    npx_roots = [os.path.join(home, ".npm", "_npx")]
    if IS_WIN and os.environ.get("LOCALAPPDATA"):
        npx_roots.append(os.path.join(os.environ["LOCALAPPDATA"], "npm-cache", "_npx"))
    for nr in [os.path.realpath(r) for r in dedup_existing(npx_roots)]:
        allowed.append(nr)
        try:
            with os.scandir(nr) as it:
                for e in it:
                    if e.is_symlink() or not e.is_dir(follow_symlinks=False):
                        continue
                    st = e.stat(follow_symlinks=False)
                    if now - st.st_mtime < 14 * 86400:
                        continue
                    pkg = os.path.join(e.path, "package.json")
                    label = e.name
                    try:
                        with open(pkg, encoding="utf-8") as fh:
                            deps = list((json.load(fh).get("dependencies") or {}).keys())
                        if deps:
                            if any(d.lower() in pinned_mcps for d in deps):
                                continue
                            label = f"npx · {', '.join(deps[:2])}"
                    except (OSError, ValueError):
                        pass
                    sz, _ = dedup_dir_size(e.path)
                    items.append(CleanItem(e.path, sz, "ephemeral_tool_envs", True, label))
        except OSError:
            continue
    extras = [(os.path.join(home, ".cache", "uv", "archive-v0"), 14 * 86400, "uv archive"),
              (os.path.join(home, ".cache", "pipx"), 14 * 86400, "pipx cache")]
    if IS_MAC:
        extras += [(os.path.join(home, "Library", "Caches", "Zed"), 86400, "Zed cache"),
                   (os.path.join(home, "Library", "Logs", "Zed"), 86400, "Zed logs"),
                   (os.path.join(home, "Library", "Caches", "github-copilot"), 86400, "Copilot cache")]
    elif IS_WIN and os.environ.get("LOCALAPPDATA"):
        lc = os.environ["LOCALAPPDATA"]
        extras += [(os.path.join(lc, "uv", "cache", "archive-v0"), 14 * 86400, "uv archive"),
                   (os.path.join(lc, "Zed", "cache"), 86400, "Zed cache"),
                   (os.path.join(lc, "Zed", "logs"), 86400, "Zed logs"),
                   (os.path.join(lc, "github-copilot"), 86400, "Copilot cache")]
    for base, min_age, tag in extras:
        if os.path.islink(base) or not os.path.isdir(base):
            continue
        rb = os.path.realpath(base)
        allowed.append(rb)
        try:
            with os.scandir(rb) as it:
                for e in it:
                    if e.is_symlink():
                        continue
                    st = e.stat(follow_symlinks=False)
                    if now - st.st_mtime < min_age:
                        continue
                    is_d = e.is_dir(follow_symlinks=False)
                    sz = dedup_dir_size(e.path)[0] if is_d else disk_bytes(st)
                    items.append(CleanItem(e.path, sz, "ephemeral_tool_envs", is_d, f"{tag}: {e.name}"))
        except OSError:
            continue
    return items, allowed


def _sandbox_tmp_dirs() -> List[str]:
    return dedup_existing([os.path.realpath(p) for p in (tempfile.gettempdir(), "/tmp", os.environ.get("TEMP", "")) if p and os.path.exists(p)])


def scan_agent_temp_sandboxes() -> Tuple[List[CleanItem], List[str]]:
    """Quét sandbox tạm (/tmp/claude-*, playwright-* >48h) và file-history/todos cũ (>7d)."""
    home, now = os.path.expanduser("~"), time.time()
    items: List[CleanItem] = []
    allowed: List[str] = []
    opened = open_files()
    check_open = make_open_checker(opened)
    tmp_dirs = _sandbox_tmp_dirs()
    for td in tmp_dirs:
        allowed.append(td)
        try:
            with os.scandir(td) as it:
                for e in it:
                    if e.is_symlink() or not e.name.lower().startswith(_SANDBOX_PREFIXES):
                        continue
                    st = e.stat(follow_symlinks=False)
                    if now - st.st_mtime < 48 * 3600 or check_open(e.path):
                        continue
                    is_d = e.is_dir(follow_symlinks=False)
                    sz = dedup_dir_size(e.path)[0] if is_d else disk_bytes(st)
                    items.append(CleanItem(e.path, sz, "agent_temp_sandboxes", is_d, f"Temp sandbox: {e.name}"))
        except OSError:
            continue
    for sub, age in ((os.path.join(home, ".claude", "file-history"), 7 * 86400),
                     (os.path.join(home, ".claude", "todos"), 7 * 86400),
                     (os.path.join(home, ".codex", "tmp"), 7 * 86400)):
        if os.path.islink(sub) or not os.path.isdir(sub):
            continue
        rb = os.path.realpath(sub)
        allowed.append(rb)
        try:
            with os.scandir(rb) as it:
                for e in it:
                    if e.is_symlink():
                        continue
                    st = e.stat(follow_symlinks=False)
                    if now - st.st_mtime < age or check_open(e.path):
                        continue
                    is_d = e.is_dir(follow_symlinks=False)
                    sz = dedup_dir_size(e.path)[0] if is_d else disk_bytes(st)
                    items.append(CleanItem(e.path, sz, "agent_temp_sandboxes", is_d, f"{os.path.basename(rb)}: {e.name}"))
        except OSError:
            continue
    return items, allowed
