"""Quét blob mồ côi HuggingFace, Ollama và tải dở LM Studio / MLX."""

import os
import json
import time
from typing import List, Set, Tuple

from .common import CleanItem, disk_bytes
from .vibecoding import dedup_existing


def _scan_hf_orphans(items: List[CleanItem], allowed: List[str], now: float):
    hub = os.environ.get("HF_HUB_CACHE") or os.path.join(os.path.expanduser("~"), ".cache", "huggingface", "hub")
    blobs_dir = os.path.join(hub, "blobs")
    if not os.path.isdir(blobs_dir) or os.path.islink(blobs_dir):
        return
    referenced: Set[str] = set()
    try:
        with os.scandir(hub) as it:
            repos = [e.path for e in it if e.is_dir(follow_symlinks=False)
                     and (e.name.startswith("models--") or e.name.startswith("datasets--"))]
        for repo_dir in repos:
            snap_root = os.path.join(repo_dir, "snapshots")
            if not os.path.isdir(snap_root):
                continue
            for dp, _, fns in os.walk(snap_root):
                for fn in fns:
                    fp = os.path.join(dp, fn)
                    if os.path.islink(fp):
                        referenced.add(os.path.normcase(os.path.realpath(fp)))
    except OSError:
        return  # Bảo vệ: lỗi đọc snapshot thì không đánh dấu blob mồ côi
    allowed.append(os.path.realpath(blobs_dir))
    for dp, _, fns in os.walk(blobs_dir):
        for fn in fns:
            if fn.startswith(".") or fn.endswith((".lock", ".refs")):
                continue
            fp = os.path.join(dp, fn)
            if os.path.islink(fp):
                continue
            try:
                st = os.stat(fp, follow_symlinks=False)
            except OSError:
                continue
            age = now - st.st_mtime
            if fn.endswith(".incomplete"):
                if age >= 86400:
                    items.append(CleanItem(fp, disk_bytes(st), "ai_orphan_blobs", False, f"HF tải dở: {fn}"))
            elif age >= 3600 and os.path.normcase(os.path.realpath(fp)) not in referenced:
                items.append(CleanItem(fp, disk_bytes(st), "ai_orphan_blobs", False, f"HF blob mồ côi: {fn[:16]}…"))


def _scan_ollama_orphans(items: List[CleanItem], allowed: List[str], now: float):
    root = os.environ.get("OLLAMA_MODELS") or os.path.join(os.path.expanduser("~"), ".ollama", "models")
    blobs_dir = os.path.join(root, "blobs")
    manifests_dir = os.path.join(root, "manifests")
    if not os.path.isdir(blobs_dir) or os.path.islink(blobs_dir) or not os.path.isdir(manifests_dir):
        return
    referenced: Set[str] = set()
    try:
        for dp, _, fns in os.walk(manifests_dir):
            for fn in fns:
                if fn.startswith("."):
                    continue
                with open(os.path.join(dp, fn), encoding="utf-8") as fh:
                    doc = json.load(fh)
                if not isinstance(doc, dict):
                    return
                cfg = (doc.get("config") or {}).get("digest")
                if isinstance(cfg, str) and cfg:
                    referenced.add(cfg.replace(":", "-"))
                for layer in doc.get("layers") or []:
                    dg = (layer or {}).get("digest")
                    if isinstance(dg, str) and dg:
                        referenced.add(dg.replace(":", "-"))
    except (OSError, ValueError, TypeError):
        return  # Hard guard: bất kỳ manifest lỗi parse nào -> huỷ quét Ollama
    allowed.append(os.path.realpath(blobs_dir))
    try:
        with os.scandir(blobs_dir) as it:
            for e in it:
                if not e.name.startswith("sha256-") or e.is_symlink() or not e.is_file(follow_symlinks=False):
                    continue
                if e.name in referenced:
                    continue
                st = e.stat(follow_symlinks=False)
                if now - st.st_mtime >= 3600:
                    items.append(CleanItem(e.path, disk_bytes(st), "ai_orphan_blobs", False, f"Ollama blob mồ côi: {e.name[:19]}…"))
    except OSError:
        pass


def scan_orphan_ai_blobs() -> Tuple[List[CleanItem], List[str]]:
    """Tìm blob mồ côi HuggingFace/Ollama và file tải dở LM Studio/MLX."""
    items: List[CleanItem] = []
    allowed: List[str] = []
    now = time.time()
    _scan_hf_orphans(items, allowed, now)
    _scan_ollama_orphans(items, allowed, now)
    home = os.path.expanduser("~")
    for md in dedup_existing([os.path.join(home, ".lmstudio", "models"), os.path.join(home, ".cache", "lm-studio"),
                              os.path.join(home, "Library", "Caches", "mlx")]):
        allowed.append(os.path.realpath(md))
        for dp, _, fns in os.walk(md):
            for fn in fns:
                if fn.endswith((".part", ".tmp", ".download")):
                    fp = os.path.join(dp, fn)
                    try:
                        st = os.stat(fp, follow_symlinks=False)
                        if now - st.st_mtime >= 86400:
                            items.append(CleanItem(fp, disk_bytes(st), "ai_orphan_blobs", False, f"Model tải dở: {fn}"))
                    except OSError:
                        pass
    return items, allowed
