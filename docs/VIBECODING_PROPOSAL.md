# TQD-Cleaner — Vibecoding Cleanup Feature Proposal

> **Scope:** Standalone architecture and vibecoding cleanup specification for **TQD-Cleaner v1.0.0** (MIT License; core cross-platform scanning framework originally derived from `Kleaner v2.1.1` under MIT License).

---

## 1. Problem Statement

AI-assisted software engineering ("vibecoding") fundamentally changes how local disk space is consumed and abandoned compared to traditional single-IDE development:

1. **Multi-IDE & Multi-Agent Proliferation:** Developers routinely alternate between Claude Code, Codex CLI, Gemini CLI, Cursor, Windsurf, Antigravity, Zed, GitHub Copilot, and Aider. Each tool writes independent extension caches, Electron/Chromium runtime caches (`GPUCache`, `Code Cache`, `Crashpad`), debug logs, shell snapshots, and orphaned `workspaceStorage` databases.
2. **Rapid Throwaway Prototyping:** Spinning up multiple proofs-of-concept per week produces dozens of isolated `node_modules`, `.venv`, `.next`, `.nuxt`, `.svelte-kit`, `.turbo`, `target`, and Xcode `DerivedData` directories—often left untouched after a session ends.
3. **Duplicated Package & Browser Runtimes:** Modern toolchains (`uv`, `bun`, `pnpm`, `npm`, `pip`, `cargo`, `go-build`) and headless test runners (`Playwright`, `Puppeteer`, `Chromium`) silently accumulate tens of gigabytes across global stores and multi-version browser binaries.
4. **Local AI Weights & Ephemeral Containers:** Testing open-weight models via HuggingFace Hub, Ollama, LM Studio, MLX, or ComfyUI leaves multi-GB orphaned content-addressed blobs and partial downloads. Parallel Docker Compose stacks leave dangling images, buildx caches, and unreferenced volumes.
5. **Parallel Agent Worktrees & Scratch Artifacts:** Agentic workflows frequently create parallel `git worktree` checkouts, temporary sandboxes, and dev server trace/crash logs that remain on disk even after branches are merged or deleted.

Standard OS cleaners either miss developer paths entirely or risk breaking active toolchains (e.g., mistaking `~/.nvm/.git` for a user project repo or deleting cloud-synced/credential directories).

---

## 2. Current Baseline in TQD-Cleaner

TQD-Cleaner extends an MIT cross-platform foundation (`Windows` NTFS MFT fast scan + `macOS` sparse/hardlink-aware scan, Quick Clean, Deep Clean, Tree Explorer, Unused Apps, S.M.A.R.T. Disk Health, and strict safety invariants in `core/safety.py` and `core/disk_rules.py`) with:

### 2.1 Integrated Vibecoding Rules (`core/vibecoding.py`)
- **Quick Clean Group `"Vibecoding & AI"`**:
  - `ide_vsix_cache` *(default on)*: `.vsix` installers and `CachedData` across `Code`, `Code - Insiders`, `VSCodium`, `Cursor`, `Windsurf`, `Antigravity`, `Kiro`, `Trae`.
  - `ide_runtime_caches` *(24h min age)*: `Cache`, `Code Cache`, `GPUCache`, `Crashpad`, `logs` across those IDEs.
  - `ai_agent_caches` *(48h min age)*: safe ephemeral caches only (`~/.claude/debug`, `~/.claude/shell-snapshots`, `~/.codex/log`, `~/.gemini/tmp`, `~/.cursor/logs`, `~/.cache/prisma`, `~/.cache/turborepo`, `~/.cache/puppeteer`, `ms-playwright`, `claude-cli-nodejs`). Auth tokens, `.claude.json`, `.env`, and active chat transcripts are never targeted.
  - `vibecoding_toolchains`: `~/.cache/uv`, `~/.bun/install/cache`, `~/.pnpm-store`, `~/.cache/go-build`, `~/.cache/ruff`, `~/.cache/mypy`, `~/.cache/pip`, `~/.cargo/registry/cache` and OS-native counterparts (`%LOCALAPPDATA%\*`, `~/Library/Caches/*`).
  - Preserved baseline rules under `"Vibecoding & AI"`: `npm_pip_cache`, `docker_cache`, `huggingface_cache`.
- **Deep Clean Rules (`core/disk_rules.py`)**:
  - Expanded build-artifact matching for `.nuxt`, `.svelte-kit`, `.astro`, `.vite`, `.pytest_cache`, `.ruff_cache`, `.mypy_cache`, `__pycache__` (guarded by `_in_repo` and 30-day `_stale`).
  - Cross-platform cache matching for `bun\install\cache`, `ms-playwright`, `puppeteer`, `ruff`, `mypy`, `turbo`.

### 2.2 Baseline Safety & Accuracy Fixes
- **Toolchain boundary guard (`core/workspace_age.py`):** Stops upward `.git` traversal at `~/.nvm`, `~/.pyenv`, `~/.rbenv`, `~/.rustup`, `~/.cargo`, `node_modules`, `site-packages`, and `Cellar`, preventing global CLI packages from being flagged as project build folders.
- **HuggingFace Hub blob accounting (`core/paths.py`):** Resolves `models--*/snapshots` & `blobs` symlinks accurately and ignores standalone `.lock`/`.refs` metadata files.
- **System & Apple protection (`core/disk_rules.py`, `core/old_versions.py`):** Excludes `com.apple.*` caches/support folders, `/Applications/*.app/...`, `~/.aws`, `~/.kube`, `/private/etc`, `/private/var/db`, and `/cores`.
- **Accurate deletion & local `--web` mode (`core/cleaner.py`, `web/http_bridge.py`):** Prevents double-counting missing files, verifies Docker CLI exit codes, preserves `lsof` open-file checks, and supports local browser execution (`127.0.0.1` + `Host`/`Origin` + `X-TQD-Token`).

---

## 3. Proposed Additional Feature Ideas

The following roadmap expands TQD-Cleaner across four pillars while preserving its zero-heavy-dependency Python core, strict `<= 300` lines-per-module CI discipline, and non-destructive defaults.

### Pillar A: AI Tool Caches & Artifacts

| Target / Feature | Concrete Paths (macOS & Windows) | Detection Heuristic | Risk Tier | Safety Guards |
|---|---|---|---|---|
| **Orphaned IDE `workspaceStorage`** | macOS: `~/Library/Application Support/{Code,Cursor,Windsurf,Antigravity,Kiro,Trae}/User/workspaceStorage/*`<br>Win: `%APPDATA%\{Code,Cursor,Windsurf,Antigravity,Kiro,Trae}\User\workspaceStorage\*` | Parse `workspace.json` (`folder` / `workspace` URI); flag entries whose local target path no longer exists on disk (`!os.path.exists`). | Tier 1 (Safe) if target missing; Tier 2 if target idle > 60d | Skip remote URIs (`vscode-remote://`, `ssh-remote://`, `wsl://`) since remote targets are unreachable offline; never delete `globalStorage/state.vscdb`. |
| **Claude Code & Codex Ephemeral History** | `~/.claude/debug`, `~/.claude/shell-snapshots`, `~/.claude/file-history`, `~/.claude/todos`<br>`~/.codex/log`, `~/.codex/tmp`<br>Win: `%LOCALAPPDATA%\claude-cli-nodejs\Cache` | Age-based pruning (`mtime > 7d` for `file-history`/`todos`, `> 48h` for `debug`/`shell-snapshots`/`log`). | Tier 1 (Safe) for debug/logs; Tier 2 for `file-history` | Hard-exclude `~/.claude.json`, `~/.claude/settings*.json`, `~/.claude/projects/`, `~/.codex/auth.json`, `~/.codex/config.toml`, and any `.env` or credential file. |
| **Zed, Copilot & Aider Caches** | macOS: `~/Library/Caches/Zed`, `~/Library/Logs/Zed`, `~/Library/Caches/github-copilot`<br>Win: `%LOCALAPPDATA%\Zed\{cache,logs}`, `%LOCALAPPDATA%\github-copilot`<br>Per-repo: `.aider.tags.cache.v*` | Scan cache/log dirs by age (`> 24h`); detect `.aider.tags.cache.v*` only inside idle repos (`_idle_days >= 30`). | Tier 1 (Zed/Copilot cache); Tier 3 (`.aider*` in repos) | Never touch Zed `settings.json`, `keymap.json`, or `db/`; never auto-select `.aider.chat.history.md`. |
| **Ephemeral `npx` / `uvx` / `pipx` Tool Envs** | `~/.npm/_npx/*`, `~/.cache/uv/archive-v0`, `~/.local/share/uv/tools/*`, `~/.cache/pipx`<br>Win: `%LOCALAPPDATA%\npm-cache\_npx`, `%LOCALAPPDATA%\uv\cache\archive-v0` | Compare `atime`/`mtime` of `_npx` subdirs and `uv` tool venvs (`> 14d` unused); inspect `package.json` inside `_npx/*` to display human-readable MCP server name (e.g. `@modelcontextprotocol/*`). | Tier 1 (`_npx` > 14d); Tier 2 (`uv/tools` > 30d) | Exclude global MCP servers pinned in `~/.claude.json`, `~/.codex/config.toml`, or Cursor `mcp.json` (read-only path matching). |
| **HuggingFace & Ollama Orphaned Blobs** | HF: `~/.cache/huggingface/hub/blobs/*`<br>Ollama: `~/.ollama/models/blobs/sha256-*` & `%USERPROFILE%\.ollama\models\blobs\sha256-*` | **HF:** Find `blobs/*` not referenced by any `models--*/snapshots/*` symlink and `*.incomplete` files > 24h.<br>**Ollama:** Parse JSON `layers[].digest` & `config.digest` across `models/manifests/**`; any `sha256-*` blob unreferenced by any manifest is orphaned. | Tier 1 (unreferenced orphans & `.incomplete`); Tier 3 (referenced whole models) | Never delete referenced blobs when removing only orphans; verify manifest JSON parse succeeds with 0 errors before marking any Ollama blob as orphaned. |
| **LM Studio, MLX & ComfyUI Models** | `~/.lmstudio/models`, `~/.cache/lm-studio`, `~/Library/Caches/mlx`, user-configured `ComfyUI/models/**` | Detect partial `.part`/`.tmp` downloads (> 24h) and duplicate `.safetensors`/`.gguf` files via SHA-256 prefix + size hash across model directories. | Tier 1 (partial downloads); Tier 3 (complete weights & duplicates) | Display model quantization/architecture metadata and last `atime`/`mtime`; require explicit user confirmation (`ok`) before trashing weights. |
| **Playwright & Puppeteer Browser Revisions** | macOS: `~/Library/Caches/ms-playwright`, `~/.cache/puppeteer`, `~/.cache/selenium`<br>Win: `%LOCALAPPDATA%\ms-playwright`, `%USERPROFILE%\.cache\puppeteer` | Parse revision numbers (`chromium-1140`, `chromium-1161`, `firefox-*`). Cross-check active repos' `node_modules/playwright-core/browsers.json` if present; flag superseded revisions. | Tier 1 (superseded revisions); Tier 2 (latest revision if unused > 30d) | Always keep the newest installed revision per browser engine unless user explicitly selects all; check `lsof` for running headless browser processes. |

---

### Pillar B: Temporary Dependencies & Build Outputs

1. **Multi-Signal Project Activity & Stacked Virtualenv Detection**
   - Upgrade `_idle_days()` in `core/projects.py` to combine `.git/index` / `.git/logs/HEAD`, shallow source mtime, and active process checks (`lsof` on macOS for running `vite`, `next-server`, `uvicorn`, `cargo`) so an open dev server never gets its `node_modules` or `.venv` flagged as idle.
   - Inspect `pyvenv.cfg` inside `.venv` / `venv` / `.uv` folders; if the parent project directory has no source changes in >= `STALE_DAYS` (or `home =` points to a deleted Python interpreter), classify as rebuildable Tier 2 (`_stale`).

2. **Package Store Deduplication & Orphan Pruning**
   - **`pnpm` store pruning:** Detect `~/Library/pnpm/store` / `%LOCALAPPDATA%\pnpm\store` / `~/.pnpm-store`. Offer a safe **"Prune unreferenced store blobs"** action (invoking `pnpm store prune` when `pnpm` is installed, with exit-code verification) rather than deleting the entire content-addressable store, preserving hardlinked packages in active projects.
   - **`uv` & `bun` hardlink-aware accounting:** Account for `st_nlink > 1` (`_once` inode deduplication already used for HF) when reporting `uv` and `bun` cache sizes so users are not misled by inflated logical totals, and expose `uv cache prune --ci` as a safe maintenance action.
   - **Invariant:** Global toolchain managers (`~/.nvm`, `~/.pyenv`, `~/.rbenv`, `~/.rustup`, `~/.volta`) remain strictly excluded from project build deletion.

3. **Expanded Framework & Compiler Build Outputs**
   - Add deep-clean rules (guarded by `_in_repo` + manifest presence + `_stale`) for `.angular/cache`, `.svelte-kit`, `.nuxt`, `.astro`, `.vite`, `.turbo`, `.pytest_cache`, `.ruff_cache`, `.mypy_cache`, `coverage/`, `htmlcov/`, `.eslintcache`, and `*.tsbuildinfo`.
   - On macOS, surface per-project `~/Library/Developer/Xcode/DerivedData/<Project>-<hash>` entries by reading `info.plist` (`WorkspacePath`) so users can delete DerivedData selectively for deleted or stale projects rather than wiping shared Xcode build caches globally.

4. **Orphaned Docker Compose Images, Volumes & Buildx Cache**
   - Query `docker ps -a --format json` and `docker volume ls --format json` (guarded by daemon availability and `returncode == 0`).
   - Inspect `com.docker.compose.project.working_dir` labels: highlight stopped Compose containers, dangling `<none>` images, and `buildx` cache older than `14d` whose source working directory no longer exists on disk.
   - Keep **named** Docker volumes in **Tier 3 (Manual Review)** even if the Compose folder was deleted, showing volume size and mount metadata before removal.

---

### Pillar C: Leftover Logs, Snapshots & Git Worktrees

1. **Stale & Prunable `git worktree` Lifecycle Detection**
   - When scanning project roots, detect main `.git` directories and execute `git -C <repo> worktree list --porcelain` (read-only).
   - Classify each secondary worktree (never the main checkout) into three strict states:
     - **State 1 — Prunable Metadata (`prunable`):** Directory was already deleted externally; offer safe `git worktree prune`. *(Tier 1)*
     - **State 2 — Clean Stale Worktree:** Directory exists, `mtime > 14d`, `git -C <wt> status --porcelain` is empty, `git -C <wt> log @{u}..HEAD` has 0 unpushed commits (or branch is already merged into `main`/`master`), and no open handles exist. *(Tier 2 — requires confirmation, removes via `git worktree remove` or Trash).*
     - **State 3 — Dirty or Unpushed Worktree (HARD GUARD):** Any uncommitted change, untracked non-ignored file, stash, or unpushed commit. **Never auto-selected and blocked from bulk clean**; surfaced in **Tier 3 (Manual Review)** with exact counts (e.g., `3 modified, 2 unpushed commits`).

2. **Dev Server Debug Logs, Traces & Crash Dumps**
   - Scan inside repos and system log dirs for `npm-debug.log*`, `yarn-debug.log*`, `yarn-error.log*`, `pnpm-debug.log*`, `.next/trace`, `.vite/deps_temp_*`, `hs_err_pid*.log`, macOS `~/Library/Logs/DiagnosticReports/*.ips`, and Windows `%LOCALAPPDATA%\CrashDumps` (`min_age_hours=24`).

3. **Temporary Agent Sandboxes & Runner Temp Dirs**
   - Scan OS temp dirs (`/tmp`, `$TMPDIR`, `%TEMP%`) for stale agent/tooling prefixes (`claude-*`, `codex-*`, `playwright-*`, `puppeteer_dev_profile-*`, `tsx-*`, `vite-*`) older than `48h` and not currently open.

---

### Pillar D: Safety Guards, UX & Automation Architecture

1. **3-Tier Risk Classification Across Quick Clean & Deep Clean**
   - **Tier 1 — Safe Rebuildable (Auto-selectable):** Pure caches, superseded browser revisions, unreferenced HF/Ollama blobs, prunable worktree metadata, old debug logs (`min_age_hours` enforced).
   - **Tier 2 — Stale Project Artifact (Reviewable, age-gated):** Idle `node_modules`, `.venv`, `DerivedData`, `target`, clean merged `git worktree` (`>= STALE_DAYS`, default `30d`).
   - **Tier 3 — Manual Review (Never auto-selected):** Local AI weights (`.safetensors`, `.gguf`), dirty/unpushed git worktrees, named Docker volumes, ComfyUI models, `Downloads`, large videos. Requires explicit `ok` confirmation.

2. **Dry-Run Preview & Reclaimable-Space Estimator**
   - Add a **Dry-Run Report** action (exportable JSON/Markdown from the UI or `--dry-run --json` CLI flag) listing each candidate path, risk tier, detection reason, age in days, inode-deduplicated physical disk footprint (`st_blocks * 512` on macOS, NTFS allocated size on Windows), and projected post-clean free disk space.

3. **Active-Process, Git-Dirty & Open-File Locks**
   - Combine `lsof` open-file verification (macOS), share-mode file lock probes (Windows), `.git/index.lock` / package-manager lockfile checks, and git dirty/unpushed verification into a unified `preflight_guard(path)` check before deletion.

4. **`.tqdcleanerignore` & Project Pinning**
   - Honor per-repository `.tqdcleanerignore` files (gitignore-style glob patterns) and a global pin list stored in `settings.json` (plus a **Pin / Keep Forever** button in `Disk` / `Details` rows) so critical local models, offline sandboxes, or pinned Playwright revisions are never flagged again.

5. **Optional Scheduled Disk-Pressure Alerts (Zero Auto-Delete)**
   - Provide an opt-in lightweight threshold check (e.g., alert when system volume free space drops below `15%` or `30 GB` via native OS notification / UI badge) that triggers a read-only Quick Scan summary and never deletes files unattended.
   - Keep all new logic modular in `core/` (`<= 300` lines per `.py` file) with stdlib + `send2trash` only, preserving offline privacy and `LICENSE` compliance.
