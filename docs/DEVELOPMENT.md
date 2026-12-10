# Hướng dẫn phát triển TQD-Cleaner

Tài liệu kỹ thuật về kiến trúc, kiểm thử và đóng gói **TQD-Cleaner** (phát hành độc lập v1.0.0 theo giấy phép **MIT**, xem [`LICENSE`](../LICENSE)). Một phần nền tảng quét ban đầu được kế thừa từ Kleaner v2.1.1 (MIT License).

## 1. Cấu trúc mã nguồn

| Đường dẫn | Vai trò |
|---|---|
| `main.py` | Điểm khởi chạy desktop (`pywebview`), `--web`, hoặc `--dry-run`, lưu cấu hình tại `TQD-Cleaner/settings.json`. |
| `pyproject.toml` | Khai báo gói Python độc lập `tqd-cleaner` v1.0.0 (entry point `tqd-cleaner`). |
| `web/http_bridge.py` | Máy chủ HTTP/SSE cho `--web` (bind `127.0.0.1`, kiểm tra `Host`/`Origin` và `X-TQD-Token`). |
| `web/quick.py`, `web/disk.py`, `web/vibe.py`, `web/system.py` | API Quick Clean, Deep Clean, Tree, Vibecoding Lab, Apps, Health, Update, `app_info()`, `open_license()`. |
| `web/elevated.py` | Tiến trình Admin trên Windows đọc MFT và S.M.A.R.T. |
| `core/vibecoding.py`, `core/vibe_*.py` | Đường dẫn IDE/AI/toolchain, worktree, store hardlink, bảo vệ 3 tầng và báo cáo Dry-Run. |
| `core/workspace_age.py`, `core/path_risk.py` | Kiểm tra ranh giới repo Git, độ cũ dự án/venv, đánh giá rủi ro xoá tay và kiểm tra dung lượng Thùng rác. |
| `core/disk_scan.py`, `core/disk_rules.py`, `core/rules.py`, `core/paths.py` | Quét ổ đĩa, luật dọn chuyên sâu và dọn nhanh đa nền tảng. |
| `core/scanner.py`, `core/cleaner.py`, `core/duplicates.py` | Thực thi quét/xoá (`lsof`, đối chiếu SHA-256 toàn phần cho tệp trùng). |
| `core/safety.py`, `core/common.py`, `core/update.py` | Rào chắn hệ thống, cấu trúc dữ liệu dùng chung và cập nhật bản phát hành qua `TQD_CLEANER_UPDATE_REPO`. |
| `webui/src/` | Giao diện React 19, TypeScript, Vite, Tailwind v4. |
| `tests/` | Kiểm thử tự động `unittest` cho lõi dọn rác, HTTP bridge, Vibecoding Lab và kiểm tra tách mã nguồn. |
| `tools/generate_notices.py` | Xuất `notices/LICENSE.txt` và `notices/THIRD_PARTY_NOTICES.txt`. |

## 2. Thiết lập & Chạy thử

Yêu cầu **Python 3.11+** và **Node.js 22+**.

```bash
uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt
cd webui && npm ci && npm run build && cd ..
.venv/bin/python main.py                  # Desktop pywebview
.venv/bin/python main.py --web --port 8765  # HTTP/SSE cục bộ tại 127.0.0.1:8765
```

Để sửa giao diện nóng, chạy `cd webui && npm run dev` rồi chạy `.venv/bin/python main.py --dev`. Ở chế độ `--web`, mọi lệnh `POST /api/<method>` cần `X-TQD-Token` cùng origin và nhận tiến trình qua SSE `GET /api/events`.

## 3. Quy tắc CI & Kiểm thử

Mọi tệp trong `main.py`, `web/*.py`, `core/*.py` tối đa **300 dòng** (`.github/workflows/check.yml`). Khi mở rộng tính năng, tách theo từng module gọn trong `core/` và bổ sung test tại `tests/`.

```bash
big=$(wc -l main.py web/*.py core/*.py | awk '$2 != "total" && $1 > 300')
[ -z "$big" ] || { echo "$big"; exit 1; }

.venv/bin/python tools/generate_notices.py
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -c "from core.disk_rules import _selfcheck_delete; _selfcheck_delete()"
.venv/bin/python -c "from core.duplicates import _selfcheck; _selfcheck()"
.venv/bin/python -c "from core.apps_mac import _selfcheck; _selfcheck()"
.venv/bin/python -m core.path_risk && .venv/bin/python -m core.workspace_age
.venv/bin/python -m core.health && .venv/bin/python -m core.icons && .venv/bin/python -m core.update
.venv/bin/python -c "import main"
```

Giữ nguyên rào chắn ở `core/safety.py` và `_NO_DELETE`, `_KEEP`, `_CLOUD` trong `core/disk_rules.py`. Không xóa `~/.ssh`, `~/.gnupg`, `~/.aws`, `~/.kube`, `Library/Keychains`, `CloudStorage`, `.env` hay auth token của AI CLI.

## 4. Đóng gói phát hành (Windows & macOS)

- **Windows:** Theo `.github/workflows/build.yml`, build `webui`, chạy `tools/generate_notices.py`, đóng gói PyInstaller (`--name TQD-Cleaner`), copy `dist\TQD-Cleaner.exe` ra gốc rồi chạy `iscc.exe /DMyAppVersion=<ver> installer.iss` để xuất `TQD-Cleaner-Setup.exe`.
- **macOS (Apple Silicon & Intel):** Chạy `bash build_mac.sh` (hỗ trợ biến `DMG_NAME`) để tạo `TQD-Cleaner.app` và file `.dmg`. Quy trình CI tự build cả `macos-latest` (`arm64`) lẫn `macos-15-intel` (`x64`), hỗ trợ ký Developer ID và Apple Notarize khi cấu hình secrets.
