"""Quét & quản lý vòng đời Git worktree (Pillar C)."""

import os
import subprocess
import time
from typing import List, Optional

from .common import NO_WINDOW, open_files
from .vibe_guards import dedup_dir_size, is_user_protected, load_pins

_SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "target", "dist", "build", "Library", ".nvm", ".cargo", ".cache", "__pycache__"}


def default_workspace_roots() -> List[str]:
    home = os.path.expanduser("~")
    cands = [os.path.join(home, d) for d in ("Projects", "Code", "Developer", "Dev", "workspace", "Work", "src")]
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if os.path.isdir(here) and os.path.realpath(here) != os.path.realpath(home):
        cands.append(here)
    out, seen = [], set()
    for p in cands:
        if os.path.isdir(p) and not os.path.islink(p):
            rp = os.path.normcase(os.path.realpath(p))
            if rp not in seen:
                seen.add(rp)
                out.append(p)
    return out


def discover_git_repos(roots: List[str], max_depth: int = 3, max_repos: int = 80) -> List[str]:
    repos, seen = [], set()
    for root in roots:
        if not root or not os.path.isdir(root):
            continue
        stack = [(os.path.abspath(root), 0)]
        while stack and len(repos) < max_repos:
            cur, depth = stack.pop()
            git_marker = os.path.join(cur, ".git")
            if os.path.exists(git_marker):
                rp = os.path.normcase(os.path.realpath(cur))
                if rp not in seen:
                    seen.add(rp)
                    repos.append(cur)
                if os.path.isdir(git_marker):
                    continue
            if depth >= max_depth:
                continue
            try:
                with os.scandir(cur) as it:
                    for e in it:
                        if e.name in _SKIP_DIRS or e.is_symlink() or not e.is_dir(follow_symlinks=False):
                            continue
                        stack.append((e.path, depth + 1))
            except OSError:
                continue
    return repos


def _git(cwd: str, *args: str, timeout: float = 5.0) -> Optional[subprocess.CompletedProcess]:
    try:
        return subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, timeout=timeout, **NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return None


def _parse_porcelain(text: str) -> List[dict]:
    blocks, cur = [], {}
    for line in (text or "").splitlines() + [""]:
        if not line.strip():
            if cur.get("path"):
                blocks.append(cur)
            cur = {}
            continue
        if line.startswith("worktree "):
            cur["path"] = line[9:].strip()
        elif line.startswith("branch "):
            cur["branch"] = line[7:].strip().replace("refs/heads/", "")
        elif line == "detached":
            cur["branch"] = "(detached)"
        elif line == "prunable" or line.startswith("prunable "):
            cur["prunable"] = True
        elif line == "locked" or line.startswith("locked "):
            cur["locked"] = True
    return blocks


def _wt_changes(repo: str, wt_path: str, main_branch: str) -> tuple[int, int, int]:
    """Trả (modified_count, untracked_count, unpushed_commits)."""
    st = _git(wt_path, "status", "--porcelain")
    mod = unt = 0
    if st and st.returncode == 0:
        for ln in st.stdout.splitlines():
            if ln.startswith("??"):
                unt += 1
            elif ln.strip():
                mod += 1
    up = _git(wt_path, "rev-list", "--count", "@{u}..HEAD")
    if up and up.returncode == 0 and up.stdout.strip().isdigit():
        return mod, unt, int(up.stdout.strip())
    if main_branch:
        mb = _git(repo, "rev-list", "--count", f"{main_branch}..HEAD")
        # Also check commits on worktree branch vs main_branch
        wt_head = _git(wt_path, "rev-parse", "HEAD")
        if wt_head and wt_head.returncode == 0:
            diff_c = _git(repo, "rev-list", "--count", f"{main_branch}..{wt_head.stdout.strip()}")
            if diff_c and diff_c.returncode == 0 and diff_c.stdout.strip().isdigit():
                return mod, unt, int(diff_c.stdout.strip())
        if mb and mb.returncode == 0 and mb.stdout.strip().isdigit():
            return mod, unt, int(mb.stdout.strip())
    return mod, unt, 1


def scan_git_worktrees(roots: Optional[List[str]] = None, stale_days: int = 14) -> List[dict]:
    roots = roots if roots is not None else default_workspace_roots()
    repos = discover_git_repos(roots)
    pins = load_pins()
    opened = open_files()
    out, seen_wt = [], set()
    now = time.time()
    for repo in repos:
        proc = _git(repo, "worktree", "list", "--porcelain")
        if not proc or proc.returncode != 0:
            continue
        blocks = _parse_porcelain(proc.stdout)
        if len(blocks) <= 1:
            continue
        main_branch = blocks[0].get("branch", "main")
        repo_name = os.path.basename(repo.rstrip("\\/")) or repo
        for blk in blocks[1:]:
            wtp = blk["path"]
            key = os.path.normcase(os.path.realpath(wtp)) if os.path.exists(wtp) else os.path.normcase(wtp)
            if key in seen_wt:
                continue
            seen_wt.add(key)
            branch = blk.get("branch", "(unknown)")
            pinned, _ = is_user_protected(wtp, pins)
            if blk.get("prunable") or not os.path.exists(wtp):
                out.append({"repo": repo, "repo_name": repo_name, "path": wtp, "branch": branch, "state": "prunable",
                            "tier": 1, "can_remove": not pinned, "size": 0, "age_days": 0, "modified": 0, "untracked": 0,
                            "unpushed": 0, "pinned": pinned,
                            "reason": "Thư mục đã xoá bên ngoài, có thể cắt tỉa metadata"})
                continue
            try:
                age_days = max(0, int((now - os.stat(wtp).st_mtime) / 86400))
            except OSError:
                age_days = 0
            sz, _ = dedup_dir_size(wtp)
            mod, unt, unp = _wt_changes(repo, wtp, main_branch)
            rp_pref = os.path.realpath(wtp) + os.sep
            is_used = bool(opened and any(op.startswith(rp_pref) for op in opened))
            if pinned:
                state, tier, can_rm, reason = "dirty", 3, False, "Đã ghim giữ lại / .tqdcleanerignore"
            elif blk.get("locked") or mod > 0 or unt > 0 or unp > 0 or is_used:
                parts = []
                if mod:
                    parts.append(f"{mod} file sửa")
                if unt:
                    parts.append(f"{unt} file mới")
                if unp:
                    parts.append(f"{unp} commit chưa đẩy/gộp")
                if blk.get("locked"):
                    parts.append("đang lock")
                if is_used:
                    parts.append("đang có file mở")
                state, tier, can_rm = "dirty", 3, False
                reason = "Khoá cứng: " + ", ".join(parts)
            elif age_days >= stale_days:
                state, tier, can_rm = "clean_stale", 2, True
                reason = f"Sạch & không sửa {age_days} ngày"
            else:
                state, tier, can_rm = "active", 3, False
                reason = f"Mới dùng {age_days} ngày trước (< {stale_days} ngày)"
            out.append({"repo": repo, "repo_name": repo_name, "path": wtp, "branch": branch, "state": state,
                        "tier": tier, "can_remove": can_rm, "size": sz, "age_days": age_days, "modified": mod,
                        "untracked": unt, "unpushed": unp, "pinned": pinned, "reason": reason})
    return out


def prune_worktree_metadata(repo: str) -> dict:
    if not repo or not os.path.exists(os.path.join(repo, ".git")):
        return {"ok": False, "msg": "Không tìm thấy repo Git hợp lệ."}
    proc = _git(repo, "worktree", "prune")
    if not proc or proc.returncode != 0:
        return {"ok": False, "msg": (proc.stderr if proc else "") or "git worktree prune thất bại."}
    return {"ok": True, "msg": f"Đã cắt tỉa metadata worktree cho {os.path.basename(repo)}."}


def remove_clean_worktree(repo: str, wt_path: str, trash: bool = True) -> dict:
    if not repo or not wt_path or not os.path.exists(os.path.join(repo, ".git")):
        return {"ok": False, "msg": "Thiếu repo Git hợp lệ."}
    prot, why = is_user_protected(wt_path)
    if prot:
        return {"ok": False, "msg": f"Bị chặn: {why}"}
    proc = _git(repo, "worktree", "list", "--porcelain")
    blocks = _parse_porcelain(proc.stdout if proc else "")
    if len(blocks) <= 1:
        return {"ok": False, "msg": "Không tìm thấy worktree phụ."}
    target_norm = os.path.normcase(os.path.realpath(wt_path))
    if not any(os.path.normcase(os.path.realpath(b["path"])) == target_norm for b in blocks[1:] if os.path.exists(b["path"])):
        return {"ok": False, "msg": "Đường dẫn không phải worktree phụ của repo này."}
    mod, unt, unp = _wt_changes(repo, wt_path, blocks[0].get("branch", "main"))
    if mod or unt or unp:
        return {"ok": False, "msg": f"Từ chối xoá: còn {mod} sửa, {unt} file mới, {unp} commit chưa gộp/đẩy."}
    opened = open_files()
    rp = os.path.realpath(wt_path) + os.sep
    if opened and any(op.startswith(rp) for op in opened):
        return {"ok": False, "msg": "Từ chối xoá: worktree đang có tiến trình mở tệp."}
    if trash:
        from send2trash import send2trash
        send2trash(wt_path)
        _git(repo, "worktree", "prune")
        return {"ok": True, "msg": f"Đã chuyển worktree {os.path.basename(wt_path)} vào Thùng rác và prune metadata."}
    rm = _git(repo, "worktree", "remove", wt_path, timeout=15.0)
    if not rm or rm.returncode != 0:
        return {"ok": False, "msg": (rm.stderr if rm else "") or "git worktree remove thất bại."}
    return {"ok": True, "msg": f"Đã gỡ worktree {os.path.basename(wt_path)}."}
