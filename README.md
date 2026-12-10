<p align="center">
  <img src="logo.png" width="112" alt="TQD-Cleaner">
</p>

<h1 align="center">TQD-Cleaner</h1>

<p align="center">
  <b>Công cụ dọn rác an toàn cho quy trình Vibecoding trên Windows và macOS.</b><br>
  Phát hành độc lập theo giấy phép mã nguồn mở MIT.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Windows%20%7C%20macOS-2b2b2b" alt="Windows | macOS">
  <a href="https://github.com/abm-dungtq/tqd-cleaner/releases/latest"><img src="https://img.shields.io/github/v/release/abm-dungtq/tqd-cleaner?color=0ea5a4&label=Release" alt="Release"></a>
  <a href="https://github.com/abm-dungtq/tqd-cleaner/actions/workflows/check.yml"><img src="https://github.com/abm-dungtq/tqd-cleaner/actions/workflows/check.yml/badge.svg" alt="CI Checks"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-0ea5a4" alt="MIT License"></a>
</p>

<p align="center">
  <img src="docs/images/tqd-quick-clean.png" width="100%" alt="Giao diện Dọn nhanh TQD-Cleaner (Dark Mode)">
</p>

## Vì sao có TQD-Cleaner?

Khi lập trình với các AI IDE và CLI như Claude Code, Codex CLI, Gemini CLI, Cursor, Windsurf, Antigravity hay Zed, ổ cứng nhanh chóng bị đầy bởi `node_modules`, `.venv`, `.next`, `.turbo`, `target`, `DerivedData`, bộ nhớ đệm của `uv`, `bun`, `pnpm`, trình duyệt `ms-playwright`/`puppeteer`, mô hình AI cục bộ (HuggingFace, Ollama, LM Studio) và các container Docker bị bỏ quên. **TQD-Cleaner** cung cấp bàn làm việc quản lý dung lượng chuyên biệt cho lập trình viên, ưu tiên bảo vệ dự án đang mở, khóa xác thực và dữ liệu cá nhân trước khi dọn dẹp.

## Tải về & Cài đặt nhanh

Tải bộ cài sẵn cho từng hệ điều hành tại [GitHub Releases](https://github.com/abm-dungtq/tqd-cleaner/releases/latest):

| Hệ điều hành | Tệp cài đặt | Cách cài đặt nhanh |
|---|---|---|
| **macOS (Apple Silicon M1–M4)** | `TQD-Cleaner-macOS-arm64.dmg` | Mở `.dmg`, kéo `TQD-Cleaner.app` vào `/Applications` |
| **macOS (Intel x64)** | `TQD-Cleaner-macOS-x64.dmg` | Mở `.dmg`, kéo `TQD-Cleaner.app` vào `/Applications` |
| **Windows (x64)** | `TQD-Cleaner-Setup.exe` | Chạy bộ cài tiêu chuẩn (không đòi quyền Admin bắt buộc) |

### Lưu ý khi chạy lần đầu trên macOS và Windows

- **macOS Gatekeeper (bản chưa ký Developer ID):** Nếu macOS hiển thị cảnh báo không xác minh được nhà phát triển sau khi kéo vào `/Applications`, mở Terminal và chạy:
  ```bash
  xattr -cr /Applications/TQD-Cleaner.app
  ```
- **Quyền Full Disk Access trên macOS (khuyến nghị):** Vào `System Settings -> Privacy & Security -> Full Disk Access` và bật cho `TQD-Cleaner` để ứng dụng đọc đủ `~/.Trash` cùng nhật ký hệ thống.
- **Windows SmartScreen:** Khi chạy `TQD-Cleaner-Setup.exe` lần đầu, chọn `More info -> Run anyway`. Trong tab **Dọn chuyên sâu**, có thể tích mục **Tăng tốc** (yêu cầu Admin) để quét siêu nhanh qua bảng NTFS MFT.

### Chạy từ mã nguồn hoặc gói Python

Yêu cầu **Python 3.11+** và **Node.js 22+**:

```bash
uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt
cd webui && npm ci && npm run build && cd ..
.venv/bin/python main.py                  # Cửa sổ desktop (pywebview)
.venv/bin/python main.py --dry-run --json # Báo cáo xem thử không xoá tệp
.venv/bin/python main.py --web            # Giao diện web cục bộ (127.0.0.1:8765)
```

Hoặc cài trực tiếp qua [`pyproject.toml`](pyproject.toml):

```bash
pip install .
tqd-cleaner --web
```

---

## Hướng dẫn sử dụng

### 1. Dọn nhanh (`Quick Clean`) & Xem thử `Dry-Run`

Ngay khi mở ứng dụng, tab **Dọn nhanh** tự động quét các nhóm rác **Vibecoding & AI** (`ide_vsix_cache`, `ide_runtime_caches`, `ide_workspace_orphans`, `ai_agent_caches`, `ai_orphan_blobs`, `browser_revisions`, `ephemeral_tool_envs`, `agent_temp_sandboxes`, `vibecoding_toolchains`) cùng file trùng, bộ cài app cũ, cache trình duyệt, Zalo và rác hệ thống.

Mỗi danh mục được gắn tầng rủi ro rõ ràng:
- **T1 (Xanh ngọc):** Rác và cache an toàn để dọn tự động (`log`, tệp tạm, workspace IDE mồ côi, sandbox cũ).
- **T2 (Vàng hổ phách):** Bộ nhớ đệm gói/build có thể tải hoặc tạo lại (`uv`, `bun`, `pnpm`, `DerivedData`).
- **T3 (Đỏ cảnh báo):** Mục nhạy cảm dung lượng lớn cần tự kiểm tra (`HuggingFace`, `Docker`, dữ liệu app).

Trước khi dọn thật, hãy nhấn **Xem thử Dry-Run** để kiểm tra toàn bộ danh sách mục sẽ xử lý, tổng dung lượng ước tính cho từng tầng `T1`/`T2`/`T3`, mức trống ổ cứng trước và sau khi dọn, hoặc xuất báo cáo JSON/Markdown.

<p align="center">
  <img src="docs/images/tqd-dry-run.png" width="100%" alt="Hộp thoại Xem thử trước khi xoá (Dry-Run)">
</p>

### 2. Vibecoding Lab

Chuyển sang tab **Vibecoding Lab** để xử lý các tài nguyên đặc thù theo dự án, gồm 3 công cụ:
- **Git Worktrees:** Theo dõi các thư mục dự án (VD: `~/Projects`, `~/Code`), phân loại worktree `Prunable` (`T1`), worktree sạch không sửa quá 14 ngày (`T2`), và **khoá cứng** mọi worktree đang có thay đổi chưa commit hoặc commit chưa push (`T3`).
- **Store & Môi trường:** Đo đúng dung lượng vật lý đã khử trùng hardlink của `pnpm`, `uv`, `bun`, chạy lệnh dọn an toàn (`pnpm store prune`, `uv cache prune --ci`), xoá chọn lọc từng thư mục `Xcode DerivedData` theo dự án và kiểm tra container/volume Docker Compose mồ côi.
- **Ghim & Loại trừ:** Nhập đường dẫn cần giữ vĩnh viễn hoặc sao chép nhanh mẫu tệp `.tqdcleanerignore` đặt tại thư mục gốc dự án.

<p align="center">
  <img src="docs/images/tqd-vibe-lab.png" width="100%" alt="Vibecoding Lab - Store và Môi trường">
</p>

### 3. Dọn chuyên sâu & Cây thư mục

- **Dọn chuyên sâu:** Quét toàn bộ thư mục người dùng (macOS) hoặc ổ đĩa NTFS (Windows), gom nhóm `Build code`, `Cache lập trình`, `AI & model`, `Video` và `Tải về`. Chỉ tự tích các dự án không đụng tới trên 30 ngày (luôn giữ lại dự án đang có tiến trình chạy hoặc kho dùng chung). Hỗ trợ tìm nhanh theo đường dẫn và ghim giữ lại từng dòng.
- **Cây thư mục:** Duyệt dung lượng theo cây thư mục kèm danh sách **File lớn nhất**. Thao tác xoá mặc định chuyển vào **Thùng rác** để có thể khôi phục; chỉ xoá trực tiếp khi bạn tự tích **Xoá vĩnh viễn** và xác nhận.

### 4. Ứng dụng, Tình trạng ổ cứng & Giao diện Sáng/Tối

- **Ứng dụng:** Liệt kê ứng dụng lâu chưa mở để rà soát và gỡ cài đặt sạch sẽ.
- **Tình trạng:** Đọc thông số S.M.A.R.T / NVMe theo thời gian thực, hiển thị phân vùng và cung cấp mục **Cảnh báo áp lực dung lượng** (chỉ bật cảnh báo theo ngưỡng `%` hoặc `GB` trống, tuyệt đối không tự động xoá tệp).
- **Giao diện Sáng / Tối:** Chuyển đổi tức thì ở góc dưới thanh điều hướng giữa chế độ Tối (Carbon Graphite) và Sáng (Architectural Stone).

<p align="center">
  <img src="docs/images/tqd-health-light.png" width="100%" alt="Tình trạng ổ cứng và Cảnh báo áp lực dung lượng - Giao diện Sáng">
</p>

### 5. Chế độ CLI & Trình duyệt (`--dry-run`, `--web`)

Có thể gọi trực tiếp tệp thực thi đã cài đặt hoặc chạy qua Python để tích hợp vào workflow cá nhân:

```bash
# Kiểm tra báo cáo JSON không xoá tệp bằng app đã cài trên macOS
/Applications/TQD-Cleaner.app/Contents/MacOS/TQD-Cleaner --dry-run --json

# Mở giao diện web cục bộ (chỉ lắng nghe 127.0.0.1, bảo vệ Host/Origin và X-TQD-Token)
.venv/bin/python main.py --web --port 8765
```

---

## Cơ chế bảo vệ an toàn

| Lớp bảo vệ | Phạm vi áp dụng |
|---|---|
| **Thư mục nhạy cảm bị khoá cứng** | `~/.ssh`, `~/.gnupg`, `~/.aws`, `~/.kube`, `Library/Keychains`, tệp `.env`, hồ sơ mật khẩu/cookie trình duyệt, vùng đồng bộ `CloudStorage` / `OneDrive` / `iCloud Drive`. |
| **Ghim & `.tqdcleanerignore`** | Đường dẫn đã ghim (và mọi thư mục con/cha liên quan) cùng mẫu khớp trong `.tqdcleanerignore` bị chặn ở cả `Quick Clean`, `Deep Clean`, `Tree Explorer`, `Dry-Run` và `Vibecoding Lab`. |
| **Kiểm tra trước khi xoá (Preflight)** | Chặn xoá khi phát hiện `.git/index.lock`, tệp lockfile vừa sửa dưới 120 giây, tệp đang bị tiến trình giữ qua `lsof`/Windows handle hoặc symlink thoát whitelist. |

---

## Người phát triển & Liên hệ

- **Tác giả:** DũngTQ
- **Điện thoại / Zalo:** `0976202028`
- **Website:** [Tqd.me](https://tqd.me)

---

## Đóng góp và Giấy phép MIT

- Phát hành dưới [`LICENSE`](LICENSE) (Giấy phép MIT, Copyright (c) 2026 TQD).
- Một phần nền tảng quét ban đầu được phát triển từ `Kleaner v2.1.1` (giấy phép MIT, Copyright (c) 2026 SONBEAT).
- Tài liệu kỹ thuật: [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) và [`docs/VIBECODING_PROPOSAL.md`](docs/VIBECODING_PROPOSAL.md).
