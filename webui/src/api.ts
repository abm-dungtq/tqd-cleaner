export type Tier = 1 | 2 | 3;

export type Cat = {
  id: string;
  name: string;
  group: string;
  def: boolean;
  size: number;
  count: number;
  items: number;
  done: boolean;
  error: string;
  tier?: Tier;
};
export type Item = { path: string; name: string; size: number };
export type Summary = { freed_bytes: number; deleted_files: number; skipped_files: number };

export type Drive = { root: string; free: number; total: number; sys: boolean };
export type ScanDone = { root: string; scanned: number; used: number; secs: number; stopped: boolean; sel: Sel };
export type Sel = Record<string, number>;
export type Row = {
  path: string;
  name: string;
  size: number;
  note?: string;
  deletable?: boolean;
  kids?: boolean;
  file?: boolean;
  tier?: Tier;
  pinned?: boolean;
};
export type Group = { group: string; total: number; can: number; rows: Row[] };
export type Dir = { path: string; name: string; total: number; parent: string; rows: Row[] };

export type App = { i: number; name: string; size: number; last: number | null };
export type AppAuthor = { name: string; phone: string; website: string; url: string };
export type AppInfo = {
  name: string;
  version: string;
  os: string;
  repo_url: string;
  license?: string;
  author?: AppAuthor;
};
export type Disk = {
  name: string;
  media: string;
  bus: string;
  size: number;
  temp: number | null;
  temp_max: number | null;
  wear: number | null;
  hours: number | null;
  read_err: number | null;
  write_err: number | null;
  pct: number | null;
  smart: boolean;
  level: "ok" | "warn" | "bad" | "unknown";
  issues: string[];
};
export type Health = { disks: Disk[]; vols: { root: string; total: number; free: number }[]; os: string; admin: boolean };

export type WorktreeItem = {
  repo: string;
  repo_name: string;
  path: string;
  branch: string;
  state: "prunable" | "clean_stale" | "dirty" | "active";
  tier: Tier;
  can_remove: boolean;
  size: number;
  age_days: number;
  modified: number;
  untracked: number;
  unpushed: number;
  pinned: boolean;
  reason: string;
};

export type XcodeItem = {
  path: string;
  name: string;
  workspace: string;
  missing_workspace: boolean;
  age_days: number;
  size: number;
  tier: Tier;
  pinned: boolean;
};

export type DockerOrphans = {
  available: boolean;
  containers: { id: string; name: string; image: string; project: string; working_dir: string; status: string; tier: Tier }[];
  volumes: { name: string; driver: string; tier: Tier }[];
};

export type StoreInfo = {
  tool: string;
  path: string;
  physical_bytes: number;
  logical_bytes: number;
  installed: boolean;
  can_prune: boolean;
  cmd: string;
};

export type VibeWorkbench = {
  roots: string[];
  worktrees: WorktreeItem[];
  xcode: XcodeItem[];
  docker: DockerOrphans;
  stores: StoreInfo[];
  pins: string[];
};

export type DryRunItem = {
  path: string;
  name: string;
  group: string;
  source: string;
  tier: Tier;
  size: number;
  reason: string;
  pinned: boolean;
};

export type DryRunReport = {
  generated_at: string;
  items: DryRunItem[];
  tier_totals: { "1": number; "2": number; "3": number };
  total_reclaimable: number;
  volume_root: string;
  volume_free_before: number;
  volume_free_after: number;
  volume_total: number;
  markdown: string;
};

export type DiskPressure = {
  enabled: boolean;
  alert: boolean;
  level: "ok" | "warn" | "critical";
  root: string;
  free: number;
  total: number;
  free_pct: number;
  threshold_pct: number;
  threshold_gb: number;
};

export type ActionResult = { ok: boolean; msg: string; freed_bytes?: number };

export type Evt =
  | { t: "cat"; cat: Cat }
  | { t: "status"; text: string }
  | { t: "progress"; ratio: number; text: string }
  | { t: "disk"; text: string }
  | { t: "update"; ratio: number };

export type Api = {
  rules(): Promise<Cat[]>;
  scan(): Promise<boolean>;
  clean(ids: string[]): Promise<Summary>;
  cancel(): Promise<void>;
  items(id: string): Promise<Item[]>;
  drives(): Promise<Drive[]>;
  fast_info(): Promise<{ win: boolean; admin: boolean }>;
  elevate(): Promise<boolean>;
  fast_pref(value?: boolean): Promise<boolean>;
  open_path(path: string, select?: boolean): Promise<void>;
  disk_scan(root: string, fast: boolean): Promise<ScanDone | null>;
  disk_cancel(): Promise<void>;
  disk_sugg(): Promise<Group[]>;
  disk_dir(path: string): Promise<Dir>;
  disk_big(): Promise<Row[]>;
  disk_risk(sizes: Sel, trash: boolean): Promise<Record<string, string>>;
  disk_delete(paths: string[], manual: boolean, trash: boolean): Promise<{ done: string[]; failed: string[]; stopped: boolean }>;
  apps_list(): Promise<App[]>;
  app_icons(): Promise<string[]>;
  apps_uninstall(i: number): Promise<{ ok: boolean; msg: string; reload?: boolean }>;
  health(): Promise<Health>;
  theme(value?: string): Promise<string>;
  open_license(): Promise<string | void>;
  docker(): Promise<boolean>;
  docker_compact(): Promise<void>;
  update_check(): Promise<string | null>;
  update_install(): Promise<string | undefined>;
  app_info(): Promise<AppInfo>;
  vibe_workbench(roots?: string[], force?: boolean): Promise<VibeWorkbench>;
  vibe_roots(roots?: string[]): Promise<string[]>;
  worktree_prune(repo: string): Promise<ActionResult>;
  worktree_remove(repo: string, wt_path: string, trash?: boolean): Promise<ActionResult>;
  xcode_delete(path: string, trash?: boolean): Promise<ActionResult>;
  store_prune(tool: string): Promise<ActionResult>;
  pins_list(): Promise<string[]>;
  pin_add(path: string): Promise<string[]>;
  pin_remove(path: string): Promise<string[]>;
  dry_run_report(fmt?: "json" | "markdown"): Promise<DryRunReport>;
  disk_pressure(config?: { enabled?: boolean; threshold_pct?: number; threshold_gb?: number }): Promise<DiskPressure>;
};

declare global {
  interface Window {
    pywebview?: { api: Api };
    tqdCleaner?: (e: Evt) => void;
  }
}

const listeners = new Set<(e: Evt) => void>();
const dispatch = (e: Evt) => listeners.forEach((f) => f(e));
window.tqdCleaner = dispatch;

export function listen(f: (e: Evt) => void) {
  listeners.add(f);
  return () => void listeners.delete(f);
}

let sessionToken = document.querySelector('meta[name="tqd-token"]')?.getAttribute("content") ?? "";
let sseStarted = false;

function startSSE() {
  if (sseStarted || typeof EventSource === "undefined") return;
  sseStarted = true;
  try {
    const es = new EventSource("/api/events");
    es.onmessage = (msg) => {
      if (!msg.data) return;
      try {
        dispatch(JSON.parse(msg.data) as Evt);
      } catch {
        // Ignore malformed SSE payload
      }
    };
  } catch {
    sseStarted = false;
  }
}

async function fetchSessionToken(force = false): Promise<string> {
  if (sessionToken && !force) return sessionToken;
  const res = await fetch("/api/session", { credentials: "same-origin" });
  if (!res.ok) throw new Error(`Không thể kết nối backend (HTTP ${res.status})`);
  const data = (await res.json()) as { token?: string };
  if (!data.token) throw new Error("Thiếu phiên xác thực backend");
  sessionToken = data.token;
  return sessionToken;
}

const IGNORED_PROXY_KEYS = new Set<PropertyKey>(["then", "catch", "finally", "toJSON"]);
let httpBridge: Api | null = null;

function createHttpBridge(): Api {
  startSSE();
  if (httpBridge) return httpBridge;
  httpBridge = new Proxy({} as Api, {
    get: (_, k) => {
      if (typeof k !== "string" || IGNORED_PROXY_KEYS.has(k)) return undefined;
      return async (...args: unknown[]) => {
        let token = await fetchSessionToken();
        const post = (t: string) =>
          fetch(`/api/${k}`, {
            method: "POST",
            credentials: "same-origin",
            headers: {
              "Content-Type": "application/json",
              "X-TQD-Token": t,
            },
            body: JSON.stringify({ args }),
          });

        let res = await post(token);
        if (res.status === 403) {
          token = await fetchSessionToken(true);
          res = await post(token);
        }
        if (!res.ok) {
          let msg = `Lỗi gọi ${k} (HTTP ${res.status})`;
          try {
            const errJson = (await res.json()) as { error?: string; detail?: string };
            msg = errJson.error || errJson.detail || msg;
          } catch {
            const txt = await res.text().catch(() => "");
            if (txt) msg = txt;
          }
          throw new Error(msg);
        }
        const text = await res.text();
        if (!text) return undefined;
        return JSON.parse(text);
      };
    },
  });
  return httpBridge;
}

let bridgePromise: Promise<Api> | null = null;

function resolveBackend(): Promise<Api> {
  if (window.pywebview?.api) return Promise.resolve(window.pywebview.api);
  if (sessionToken) return Promise.resolve(createHttpBridge());
  if (!bridgePromise) {
    bridgePromise = new Promise<Api>((ok) => {
      let settled = false;
      const done = (impl: Api) => {
        if (settled) return;
        settled = true;
        ok(impl);
      };
      const onReady = () => {
        if (window.pywebview?.api) done(window.pywebview.api);
      };
      window.addEventListener("pywebviewready", onReady, { once: true });
      setTimeout(() => {
        window.removeEventListener("pywebviewready", onReady);
        if (window.pywebview?.api) done(window.pywebview.api);
        else done(createHttpBridge());
      }, 150);
    });
  }
  return bridgePromise;
}

export const api = new Proxy({} as Api, {
  get: (_, k) => {
    if (typeof k !== "string" || IGNORED_PROXY_KEYS.has(k)) return undefined;
    const method = k as keyof Api;
    return (...a: never[]) => {
      if (window.pywebview?.api) {
        const fn = window.pywebview.api[method] as ((...args: never[]) => unknown) | undefined;
        if (typeof fn !== "function") return Promise.reject(new Error(`API không hỗ trợ phương thức ${k}`));
        return Promise.resolve(fn(...a));
      }
      return resolveBackend().then((x) => {
        const fn = x[method] as ((...args: never[]) => unknown) | undefined;
        if (typeof fn !== "function") return Promise.reject(new Error(`API không hỗ trợ phương thức ${k}`));
        return fn(...a);
      });
    };
  },
});

export function errorMessage(err: unknown, fallback = "Đã xảy ra lỗi không xác định.") {
  if (err instanceof Error && err.message) return err.message;
  if (typeof err === "string" && err) return err;
  return fallback;
}

export function fmt(b: number) {
  if (b < 1024) return `${b} B`;
  if (b < 1024 ** 2) return `${(b / 1024).toFixed(1)} KB`;
  if (b < 1024 ** 3) return `${(b / 1024 ** 2).toFixed(1)} MB`;
  return `${(b / 1024 ** 3).toFixed(2)} GB`;
}

export const num = (n: number) => n.toLocaleString("en-US");

export function topLevel(paths: string[]) {
  const out: string[] = [];
  for (const p of [...new Set(paths)].sort((a, b) => a.length - b.length))
    if (!out.some((q) => p.startsWith(q + "\\") || p.startsWith(q + "/"))) out.push(p);
  return out;
}

export const COLORS: Record<string, string> = {
  "Vibecoding & AI": "#0ea5a4",
  "File trùng": "#f59e0b",
  "Bản cập nhật & Bộ cài cũ": "#3b82f6",
  Zalo: "#0284c7",
  "Trình duyệt": "#06b6d4",
  "Hệ thống Windows": "#64748b",
  "Hệ thống macOS": "#64748b",
  "Lập trình & AI": "#10b981",
  "Build code": "#f97316",
  "Cache lập trình": "#10b981",
  "AI & model": "#14b8a6",
  "Docker / máy ảo": "#0ea5e9",
  "Tải về & bộ cài": "#6366f1",
  Video: "#e11d48",
  Game: "#22c55e",
  "Hệ thống": "#64748b",
};
