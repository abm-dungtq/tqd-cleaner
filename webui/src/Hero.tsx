import { ArrowsClockwise, Broom, CheckCircle, CircleNotch, FileText, Stop, WarningCircle, X } from "@phosphor-icons/react";
import { COLORS, fmt, type Cat, type Summary } from "./api";
import Button from "./ui/Button";
import BigNum from "./ui/BigNum";
import type { Mode } from "./QuickClean";

type Segment = {
  id: string;
  label: string;
  size: number;
  color: string;
  active: boolean;
};

const SEG_PALETTE = [
  "#0ea5a4",
  "#f59e0b",
  "#3b82f6",
  "#ec4899",
  "#10b981",
  "#8b5cf6",
  "#f97316",
  "#06b6d4",
  "#84cc16",
  "#6366f1",
];

const SHORT_LABELS: Record<string, string> = {
  duplicates: "File trùng",
  app_old_versions: "Bản app cũ",
  app_updaters: "Bộ cài cập nhật",
  capcut_junk: "Cache CapCut",
  browser_cache: "Cache trình duyệt",
  zalo_cache: "Cache Zalo",
  zalo_media: "Media Zalo",
  user_temp: "Tệp tạm",
  recycle_bin: "Thùng rác",
  windows_temp: "Nhật ký app",
  crash_dumps: "Báo cáo lỗi",
  delivery_opt: "Xcode Build",
  ide_vsix_cache: "Extension IDE",
  ide_runtime_caches: "Cache IDE AI",
  ai_agent_caches: "Log AI Agent",
  vibecoding_toolchains: "Toolchain Vibe",
  npm_pip_cache: "NPM / PIP Cache",
  docker_cache: "Rác Docker",
  huggingface_cache: "HuggingFace",
  ide_workspace_orphans: "Workspace cũ",
  ai_orphan_blobs: "Model tải dở",
  browser_revisions: "Browser cũ",
  ephemeral_tool_envs: "Env _npx / uv",
  agent_temp_sandboxes: "Sandbox AI",
};

function buildSegments(cats: Cat[], sel: Set<string>, found: number): Segment[] {
  if (found <= 0) return [];
  const nonZero = cats
    .filter((c) => c.size > 0)
    .sort((a, b) => b.size - a.size);
  if (!nonZero.length) return [];

  const primary: Cat[] = [];
  const tail: Cat[] = [];
  for (const c of nonZero) {
    if (primary.length < 10 && (c.size / found >= 0.005 || nonZero.length <= 10)) {
      primary.push(c);
    } else {
      tail.push(c);
    }
  }

  const usedColors = new Set<string>();
  const out: Segment[] = primary.map((c, idx) => {
    const base = COLORS[c.group] ?? SEG_PALETTE[idx % SEG_PALETTE.length];
    const color = usedColors.has(base) ? SEG_PALETTE.find((p) => !usedColors.has(p)) ?? SEG_PALETTE[idx % SEG_PALETTE.length] : base;
    usedColors.add(color);
    return {
      id: c.id,
      label: c.name,
      size: c.size,
      color,
      active: sel.has(c.id),
    };
  });

  if (tail.length > 0) {
    const tailSize = tail.reduce((s, c) => s + c.size, 0);
    const anyActive = tail.some((c) => sel.has(c.id));
    out.push({
      id: "__other__",
      label: `${tail.length} mục khác`,
      size: tailSize,
      color: "var(--tick)",
      active: anyActive,
    });
  }
  return out;
}

export default function Hero(p: {
  cats: Cat[];
  sel: Set<string>;
  mode: Mode;
  status: string;
  error: string;
  onDismissError: () => void;
  ratio: number;
  result: Summary | null;
  selSize: number;
  onScan: () => void;
  onStop: () => void;
  onClean: () => void;
  onDryRun: () => void;
}) {
  const found = p.cats.reduce((s, c) => s + c.size, 0);
  const count = p.cats.reduce((s, c) => s + c.count, 0);
  const label = { scan: "Đang quét hệ thống", clean: "Đang giải phóng dung lượng", idle: "Đã chọn để dọn" }[p.mode];
  const busy = p.mode !== "idle";
  const segments = buildSegments(p.cats, p.sel, found);

  return (
    <section className="panel hero-panel rise rounded-2xl p-6">
      <div className="flex flex-wrap items-end justify-between gap-4 sm:gap-6">
        <div className="min-w-0">
          <BigNum label={label} bytes={p.mode === "scan" ? found : p.selSize} />
          <div className="mt-2.5 text-[13px] text-muted tabular-nums">
            Phát hiện <b className="font-semibold text-foreground">{fmt(found)}</b> · {count.toLocaleString("en-US")} mục
          </div>
        </div>
        <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto">
          <Button variant="ghost" className="flex-1 whitespace-nowrap sm:flex-none" disabled={busy} icon={<FileText size={16} />} onClick={p.onDryRun}>
            Xem thử Dry-Run
          </Button>
          {busy ? (
            <Button variant="secondary" className="flex-1 whitespace-nowrap sm:flex-none" icon={<Stop size={16} weight="fill" />} onClick={p.onStop}>
              Dừng
            </Button>
          ) : (
            <Button variant="secondary" className="flex-1 whitespace-nowrap sm:flex-none" icon={<ArrowsClockwise size={16} weight="bold" />} onClick={p.onScan}>
              Quét lại
            </Button>
          )}
          <Button className="basis-full whitespace-nowrap sm:basis-auto" icon={<Broom size={16} weight="fill" />} disabled={busy || !p.selSize} onClick={p.onClean}>
            Dọn dẹp
          </Button>
        </div>
      </div>

      <div className="mt-5 flex h-3 w-full gap-[2px] overflow-hidden rounded-full bg-field">
        {p.mode === "clean" ? (
          <div
            className="h-full rounded-full bg-accent transition-[width] duration-300"
            style={{ width: `${Math.min(100, Math.max(0, p.ratio * 100))}%` }}
          />
        ) : (
          segments.map((seg) => (
            <div
              key={seg.id}
              title={`${seg.label}: ${fmt(seg.size)}`}
              className="h-full min-w-[2px] rounded-full transition-[flex-grow,opacity] duration-300"
              style={{
                flexGrow: seg.size,
                flexShrink: 1,
                flexBasis: 0,
                background: seg.color,
                opacity: seg.active ? 1 : 0.42,
              }}
            />
          ))
        )}
      </div>

      {segments.length > 0 && p.mode !== "clean" && (
        <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 text-[13px] text-muted">
          {segments.slice(0, 5).map((seg) => (
            <span key={seg.id} className="inline-flex min-w-0 items-center gap-1.5">
              <span
                className="size-2 shrink-0 rounded-full"
                style={{ background: seg.color, opacity: seg.active ? 1 : 0.35 }}
              />
              <span className="whitespace-nowrap" title={seg.label}>
                {SHORT_LABELS[seg.id] ?? seg.label}
              </span>
              <span className="tabular-nums text-foreground/75">{fmt(seg.size)}</span>
            </span>
          ))}
        </div>
      )}

      {p.error && (
        <div className="mt-4 flex items-start gap-2.5 rounded-xl border border-bad/30 bg-bad/10 px-4 py-3 text-[14px] text-bad">
          <WarningCircle size={18} weight="fill" className="mt-0.5 shrink-0" />
          <span className="flex-1">{p.error}</span>
          <button
            type="button"
            aria-label="Ẩn thông báo lỗi"
            onClick={p.onDismissError}
            className="cursor-pointer rounded-md p-0.5 text-bad/80 hover:bg-bad/15 hover:text-bad"
          >
            <X size={15} weight="bold" />
          </button>
        </div>
      )}

      {(busy || p.result || p.status) && (
        <div className="mt-3.5 flex min-h-5 items-center gap-2 text-[13px] text-muted">
          {busy ? (
            <>
              <CircleNotch size={15} className="shrink-0 animate-spin text-accent" />
              <span className="truncate">{p.status}</span>
            </>
          ) : p.result ? (
            <div className="flex w-full items-center gap-2.5 rounded-xl border border-ok/30 bg-ok/10 px-3.5 py-2 text-[14px] text-foreground">
              <CheckCircle size={17} weight="fill" className="shrink-0 text-ok" />
              <span className="truncate">
                Đã giải phóng <b>{fmt(p.result.freed_bytes)}</b> · xoá {p.result.deleted_files.toLocaleString("en-US")} mục
                {p.result.skipped_files > 0 && ` · bỏ qua ${p.result.skipped_files.toLocaleString("en-US")} mục đang dùng`}
              </span>
            </div>
          ) : (
            <span className="truncate">{p.status}</span>
          )}
        </div>
      )}
    </section>
  );
}
