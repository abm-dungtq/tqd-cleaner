<p align="center">
  <img src="logo.png" width="112" alt="TQD-Cleaner">
</p>

<h1 align="center">TQD-Cleaner</h1>

<p align="center">
  <b>Công cụ dọn rác an toàn cho quy trình Vibecoding trên Windows và macOS.</b><br>
  Phiên bản độc lập v1.0.0 · Giấy phép mã nguồn mở MIT.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Windows%20%7C%20macOS-2b2b2b" alt="Windows | macOS">
  <a href="https://github.com/abm-dungtq/tqd-cleaner/releases/latest"><img src="https://img.shields.io/github/v/release/abm-dungtq/tqd-cleaner?color=0ea5a4&label=Release" alt="Release"></a>
  <a href="https://github.com/abm-dungtq/tqd-cleaner/actions/workflows/check.yml"><img src="https://github.com/abm-dungtq/tqd-cleaner/actions/workflows/check.yml/badge.svg" alt="CI Checks"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-0ea5a4" alt="MIT License"></a>
</p>

## Tải về & Cài đặt

Tải bộ cài mới nhất tại [GitHub Releases](https://github.com/abm-dungtq/tqd-cleaner/releases/latest):

- **macOS (Apple Silicon M1/M2/M3/M4):** `TQD-Cleaner-macOS-arm64.dmg`
- **macOS (Intel x64):** `TQD-Cleaner-macOS-x64.dmg`
- **Windows (x64):** `TQD-Cleaner-Setup.exe`

> **Lưu ý trên macOS:** Nếu bản `.dmg` chưa được ký chứng chỉ Apple Developer ID và macOS Gatekeeper hiển thị cảnh báo, mở Terminal sau khi kéo vào `/Applications` và chạy:
> `xattr -cr /Applications/TQD-Cleaner.app`

## Vì sao có TQD-Cleaner?

Khi lập trình với AI IDE và CLI (Claude Code, Codex, Gemini CLI, Cursor, Windsurf, Antigravity, Zed), ổ cứng nhanh chóng bị chiếm dung lượng bởi `node_modules`, `.venv`, `.next`, `.turbo`, `target`, `DerivedData`, bộ nhớ đệm của `uv`, `bun`, `pnpm`, trình duyệt `ms-playwright`/`puppeteer`, mô hình AI cục bộ (HuggingFace, Ollama, LM Studio) và container Docker bỏ quên. **TQD-Cleaner** cung cấp bàn làm việc lưu trữ an toàn cho lập trình viên, ưu tiên bảo vệ dự án đang chạy, khóa xác thực và dữ liệu cá nhân.

## Tính năng chính

- **Dọn nhanh (`Vibecoding & AI` và Hệ thống):**
  - `ide_vsix_cache`, `ide_runtime_caches` (Cursor, Windsurf, Antigravity, VS Code, Kiro, Trae, VSCodium) và **`ide_workspace_orphans`** (dọn `workspaceStorage` mồ côi khi dự án cục bộ không còn tồn tại, bỏ qua remote SSH/WSL).
  - `ai_agent_caches` (`~/.claude/debug`, `~/.claude/shell-snapshots`, `~/.codex/log`, `~/.gemini/tmp`), **`ai_orphan_blobs`** (blob mồ côi HuggingFace/Ollama, tệp tải dở LM Studio/MLX), **`browser_revisions`** (giữ bản Playwright/Puppeteer mới nhất), **`ephemeral_tool_envs`** (`_npx` quá 14 ngày bỏ qua MCP đang dùng, `uv archive-v0`, `pipx`, Zed/Copilot) và **`agent_temp_sandboxes`** (`/tmp/claude-*`, `/tmp/playwright-*`, `file-history`, `todos`).
  - `vibecoding_toolchains` (`uv`, `bun`, `pnpm`, `go-build`, `ruff`, `mypy`, `pip`, `cargo/registry/cache`) cùng `npm_pip_cache`, `docker_cache` và `huggingface_cache`.
  - Hỗ trợ tìm tệp trùng có đối chiếu SHA-256 toàn phần, gán lại phiên bản app cũ, cache trình duyệt (không đụng mật khẩu/cookie), rác hệ thống và Zalo.
- **Vibecoding Lab & Bảo vệ 3 tầng:**
  - **Git Worktrees:** phân loại worktree `prunable` (Tier 1), sạch quá 14 ngày (Tier 2) và **khoá cứng** worktree đang có thay đổi hoặc commit chưa đẩy (Tier 3).
  - **Kho gói hardlink, Xcode DerivedData & Docker Compose:** đo đúng dung lượng vật lý khử hardlink (`pnpm`/`uv`/`bun`), hỗ trợ `pnpm store prune` / `uv cache prune --ci`, xoá chọn lọc `DerivedData` theo từng dự án.
  - **Dry-Run (`--dry-run --json`), Ghim giữ lại, `.tqdcleanerignore` và Cảnh báo dung lượng thấp:** xem trước danh sách sẽ dọn theo JSON/Markdown và bảo vệ thư mục quan trọng ở mọi chế độ.
- **Dọn chuyên sâu & Cây thư mục:**
  - Windows hỗ trợ đọc nhanh bảng MFT (quyền Admin); macOS xử lý chuẩn sparse file, hardlink và bảo vệ thư mục đồng bộ đám mây (`CloudStorage`, `Mobile Documents`).
  - Nhận diện build `.nuxt`, `.svelte-kit`, `.astro`, `.vite`, `.angular/cache`, `.pytest_cache`, `.ruff_cache`, `.mypy_cache`, `coverage`, `htmlcov`, `.eslintcache`, `__pycache__` kèm kiểm tra `.venv` mất Python gốc.
- **Ứng dụng & Tình trạng ổ cứng:** liệt kê app lâu không mở và theo dõi S.M.A.R.T / NVMe.

## Chạy từ mã nguồn hoặc gói `pyproject.toml`

Yêu cầu **Python 3.11+** và **Node.js 22+**.

```bash
uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt
cd webui && npm ci && npm run build && cd ..
.venv/bin/python main.py                  # Cửa sổ desktop (pywebview)
.venv/bin/python main.py --dry-run --json # Báo cáo xem thử không xoá tệp
.venv/bin/python main.py --web            # Mở giao diện web cục bộ (127.0.0.1:8765)
```

Hoặc cài trực tiếp dưới dạng gói Python chuẩn qua [`pyproject.toml`](pyproject.toml):

```bash
pip install .
tqd-cleaner --web
```

## Đóng góp và Ghi nhận bản quyền

- Phát hành dưới [`LICENSE`](LICENSE) (Giấy phép MIT, Copyright (c) 2026 TQD).
- Một phần nền tảng quét ban đầu được phát triển từ Kleaner v2.1.1 (giấy phép MIT, Copyright (c) 2026 SONBEAT).
- Tài liệu kỹ thuật: [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) và [`docs/VIBECODING_PROPOSAL.md`](docs/VIBECODING_PROPOSAL.md).
