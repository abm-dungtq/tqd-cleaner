"""
Rule Definitions for TQD-Cleaner — Cross-Platform (Windows & macOS)
Tập trung xóa:
- Các bản cài đặt / phiên bản cũ của phần mềm (CapCut, Chrome, Edge, Zalo, Discord, Figma, Electron Updaters / ShipIt...)
- Rác hệ thống (Temp, Thùng rác / ~/.Trash, Crash Dumps / Logs)
- Rác công cụ Lập trình & AI (NPM/PIP/Homebrew, Docker, HuggingFace)
Không đụng vào Cache hay Lịch sử trình duyệt hàng ngày.
"""

import os
from typing import List

from .common import IS_MAC, IS_WIN, CleanRule
from .old_versions import scan_old_app_versions
from .updaters import scan_app_updaters
from .paths import (
    get_capcut_junk_bases,
    get_browser_cache_bases,
    get_user_temp_bases,
    get_windows_temp_bases,
    get_crash_dump_bases,
    get_delivery_optimization_bases,
    get_npm_pip_cache_bases,
    scan_hf_models,
    scan_mac_trash,
    get_zalo_cache_bases,
    get_zalo_media_bases,
)
from .vibecoding import (
    VIBE_GROUP,
    get_ide_vsix_cache_bases,
    get_ide_runtime_cache_bases,
    get_ai_agent_cache_bases,
    get_vibecoding_toolchain_bases,
)
from .vibe_ai import (
    scan_agent_temp_sandboxes,
    scan_ephemeral_tool_envs,
    scan_orphaned_workspace_storage,
    scan_superseded_browsers,
)
from .vibe_blobs import scan_orphan_ai_blobs
from .vibe_guards import classify_rule_tier


SYS_GROUP_NAME = "Hệ thống macOS" if IS_MAC else "Hệ thống Windows"

# ================== DANH MỤC QUY TẮC RÁC MỤC TIÊU ==================
RULES: List[CleanRule] = [
    CleanRule(
        id="duplicates",
        name="File trùng trong Downloads, Desktop (giữ bản trong thư mục khác)",
        description="",
        group="File trùng",
        default_selected=True,
        get_bases=lambda: [],
        is_special=True,
    ),
    # 1. Bản cập nhật & Bộ cài cũ
    CleanRule(
        id="app_old_versions",
        name="Phiên bản phần mềm cũ (CapCut, Chrome, Zalo, Discord, Figma...)",
        description="",
        group="Bản cập nhật & Bộ cài cũ",
        default_selected=True,
        get_bases=lambda: [],
        custom_scanner=scan_old_app_versions,
    ),
    CleanRule(
        id="app_updaters",
        name="Bộ cài cập nhật bỏ quên (Updaters, installer.exe, .nupkg, ShipIt)",
        description="",
        group="Bản cập nhật & Bộ cài cũ",
        default_selected=True,
        get_bases=lambda: [],
        custom_scanner=scan_app_updaters,
    ),
    CleanRule(
        id="capcut_junk",
        name="Bộ đệm & tài nguyên tải thừa CapCut",
        description="",
        group="Bản cập nhật & Bộ cài cũ",
        default_selected=True,
        get_bases=get_capcut_junk_bases,
    ),

    CleanRule(
        id="browser_cache",
        name="Cache trình duyệt (giữ lịch sử, cookie, đăng nhập)",
        description="",
        group="Trình duyệt",
        default_selected=True,
        get_bases=get_browser_cache_bases,
    ),

    CleanRule(
        id="zalo_cache",
        name="Cache Zalo & gói cập nhật đã cài",
        description="",
        group="Zalo",
        default_selected=False,
        get_bases=get_zalo_cache_bases,
    ),
    CleanRule(
        id="zalo_media",
        name="Ảnh, video đã xem trong chat Zalo (mở lại sẽ tải lại, tin quá cũ có thể mất)",
        description="",
        group="Zalo",
        default_selected=False,
        get_bases=get_zalo_media_bases,
    ),

    # 2. Hệ thống
    CleanRule(
        id="user_temp",
        name="Tệp tạm người dùng (%TEMP%)" if IS_WIN else "Tệp tạm người dùng (System Temp)",
        description="",
        group=SYS_GROUP_NAME,
        default_selected=True,
        get_bases=get_user_temp_bases,
        min_age_hours=24 if IS_MAC else 0,
    ),
    CleanRule(
        id="recycle_bin",
        name="Thùng rác (Recycle Bin / Trash)",
        description="",
        group=SYS_GROUP_NAME,
        default_selected=True,
        get_bases=lambda: [],
        is_special=IS_WIN,
        custom_scanner=scan_mac_trash if IS_MAC else None,
    ),
    CleanRule(
        id="windows_temp",
        name="Tệp tạm hệ thống (Windows\\Temp)" if IS_WIN else "Nhật ký ứng dụng (~/Library/Logs)",
        description="",
        group=SYS_GROUP_NAME,
        default_selected=True,
        get_bases=get_windows_temp_bases,
        min_age_hours=24 if IS_MAC else 0,
    ),
    CleanRule(
        id="crash_dumps",
        name="Báo cáo lỗi & Crash Dumps",
        description="",
        group=SYS_GROUP_NAME,
        default_selected=True,
        get_bases=get_crash_dump_bases,
    ),
    CleanRule(
        id="delivery_opt",
        name="Gói cập nhật Windows cũ & Logs" if IS_WIN else "Xcode DerivedData & Build Cache",
        description="",
        group=SYS_GROUP_NAME,
        default_selected=IS_WIN,  # mac: Xcode DerivedData dùng chung mọi dự án, không tick sẵn
        get_bases=get_delivery_optimization_bases,
        file_patterns=["*.log", "*.bak", "*.cab", "*.esd"] if IS_WIN else None,
    ),

    # 3. Vibecoding & AI
    CleanRule(
        id="ide_vsix_cache",
        name="Bộ cài Extension & CachedData của IDE AI",
        description="",
        group=VIBE_GROUP,
        default_selected=True,
        get_bases=get_ide_vsix_cache_bases,
    ),
    CleanRule(
        id="ide_runtime_caches",
        name="Cache & log chạy của IDE AI (Cursor, Windsurf, VS Code...)",
        description="",
        group=VIBE_GROUP,
        default_selected=False,
        get_bases=get_ide_runtime_cache_bases,
        min_age_hours=24,
    ),
    CleanRule(
        id="ai_agent_caches",
        name="Log & tệp tạm AI Agent / Playwright (Claude, Codex, Gemini...)",
        description="",
        group=VIBE_GROUP,
        default_selected=False,
        get_bases=get_ai_agent_cache_bases,
        min_age_hours=48,
    ),
    CleanRule(
        id="vibecoding_toolchains",
        name="Cache toolchain Vibecoding (uv, bun, pnpm, go-build, ruff, cargo)",
        description="",
        group=VIBE_GROUP,
        default_selected=False,
        get_bases=get_vibecoding_toolchain_bases,
    ),
    CleanRule(
        id="npm_pip_cache",
        name="Bộ đệm tải về NPM / PIP / NuGet (cài mới sẽ tải lại)",
        description="",
        group=VIBE_GROUP,
        default_selected=False,
        get_bases=get_npm_pip_cache_bases,
    ),
    CleanRule(
        id="docker_cache",
        name="Dữ liệu rác Docker (build cache, container đã tắt, volume không tên)",
        description="",
        group=VIBE_GROUP,
        default_selected=False,
        get_bases=lambda: [],
        is_special=True,
    ),
    CleanRule(
        id="huggingface_cache",
        name="Model AI tải về (HuggingFace Hub)",
        description="",
        group=VIBE_GROUP,
        default_selected=False,
        get_bases=lambda: [],
        custom_scanner=scan_hf_models,
    ),
    CleanRule(
        id="ide_workspace_orphans",
        name="Workspace IDE mồ côi (thư mục dự án không còn tồn tại)",
        description="",
        group=VIBE_GROUP,
        default_selected=True,
        get_bases=lambda: [],
        custom_scanner=scan_orphaned_workspace_storage,
    ),
    CleanRule(
        id="ai_orphan_blobs",
        name="Blob model AI mồ côi & file tải dở (HuggingFace, Ollama, LM Studio)",
        description="",
        group=VIBE_GROUP,
        default_selected=False,
        get_bases=lambda: [],
        custom_scanner=scan_orphan_ai_blobs,
    ),
    CleanRule(
        id="browser_revisions",
        name="Phiên bản trình duyệt cũ thừa (Playwright, Puppeteer, Selenium)",
        description="",
        group=VIBE_GROUP,
        default_selected=False,
        get_bases=lambda: [],
        custom_scanner=scan_superseded_browsers,
    ),
    CleanRule(
        id="ephemeral_tool_envs",
        name="Môi trường tạm _npx / uv archive / pipx & cache Zed, Copilot",
        description="",
        group=VIBE_GROUP,
        default_selected=False,
        get_bases=lambda: [],
        custom_scanner=scan_ephemeral_tool_envs,
    ),
    CleanRule(
        id="agent_temp_sandboxes",
        name="Sandbox tạm AI Agent (/tmp/claude-*, file-history, codex tmp)",
        description="",
        group=VIBE_GROUP,
        default_selected=False,
        get_bases=lambda: [],
        custom_scanner=scan_agent_temp_sandboxes,
    ),
]

for _r in RULES:
    _r.tier = classify_rule_tier(_r.id)
