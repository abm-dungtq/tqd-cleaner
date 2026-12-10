import { useEffect, useMemo, useState } from "react";
import { Check, CircleNotch, Copy, DownloadSimple, WarningCircle, X } from "@phosphor-icons/react";
import { api, errorMessage, fmt, type DryRunReport, type Tier } from "./api";
import Button from "./ui/Button";
import Modal from "./ui/Modal";

const TIER_DOT: Record<Tier, string> = {
  1: "bg-ok",
  2: "bg-warn",
  3: "bg-bad",
};

const TIER_TEXT: Record<Tier, string> = {
  1: "text-ok",
  2: "text-warn",
  3: "text-bad",
};

export default function DryRunModal({ onClose }: { onClose: () => void }) {
  const [report, setReport] = useState<DryRunReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [tierFilter, setTierFilter] = useState<0 | Tier>(0);
  const [copied, setCopied] = useState(false);

  const load = () => {
    setLoading(true);
    setError("");
    api
      .dry_run_report("json")
      .then(setReport)
      .catch((err) => setError(errorMessage(err, "Không tạo được báo cáo Dry-Run.")))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const items = useMemo(() => {
    if (!report) return [];
    if (!tierFilter) return report.items;
    return report.items.filter((it) => it.tier === tierFilter);
  }, [report, tierFilter]);

  const copyMd = async () => {
    if (!report) return;
    try {
      await navigator.clipboard.writeText(report.markdown);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setError("Không thể sao chép vào clipboard.");
    }
  };

  const downloadJson = () => {
    if (!report) return;
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "tqd-cleaner-dry-run.json";
    a.click();
    URL.revokeObjectURL(url);
  };

  const beforePct = report && report.volume_total > 0 ? Math.min(100, ((report.volume_total - report.volume_free_before) / report.volume_total) * 100) : 0;
  const freedPct = report && report.volume_total > 0 ? Math.min(beforePct, (report.total_reclaimable / report.volume_total) * 100) : 0;

  return (
    <Modal wide onClose={onClose}>
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 className="text-[17px] font-semibold tracking-[-0.01em]">Xem thử trước khi xoá (Dry-Run)</h2>
          <p className="mt-1 text-[13px] text-muted">
            Mô phỏng toàn bộ dung lượng thu hồi thực tế mà không chỉnh sửa bất kỳ tệp nào.
          </p>
        </div>
        <button
          type="button"
          aria-label="Đóng"
          onClick={onClose}
          className="flex size-8 cursor-pointer items-center justify-center rounded-lg text-muted hover:bg-field hover:text-foreground"
        >
          <X size={18} weight="bold" />
        </button>
      </div>

      {loading ? (
        <div className="my-12 flex flex-col items-center gap-3 text-[14px] text-muted">
          <CircleNotch size={22} className="animate-spin text-accent" />
          <span>Đang tổng hợp báo cáo...</span>
        </div>
      ) : error ? (
        <div className="my-6 flex items-center justify-between gap-3 rounded-xl border border-bad/30 bg-bad/10 px-4 py-3 text-[14px] text-bad">
          <span className="flex items-center gap-2">
            <WarningCircle size={18} weight="fill" />
            {error}
          </span>
          <Button variant="secondary" onClick={load}>
            Thử lại
          </Button>
        </div>
      ) : (
        report && (
          <>
            <div className="mt-4 grid grid-cols-1 divide-y divide-line border-y border-line sm:grid-cols-3 sm:divide-x sm:divide-y-0">
              <div className="py-3 sm:pr-4">
                <div className="text-[13px] text-muted">Tier 1 · An toàn tự động</div>
                <div className="mt-0.5 text-[17px] font-semibold tabular-nums text-ok">{fmt(report.tier_totals["1"])}</div>
              </div>
              <div className="py-3 sm:px-4">
                <div className="text-[13px] text-muted">Tier 2 · Build &amp; Cache cũ</div>
                <div className="mt-0.5 text-[17px] font-semibold tabular-nums text-warn">{fmt(report.tier_totals["2"])}</div>
              </div>
              <div className="py-3 sm:pl-4">
                <div className="text-[13px] text-muted">Tier 3 · Xem xét thủ công</div>
                <div className="mt-0.5 text-[17px] font-semibold tabular-nums text-bad">{fmt(report.tier_totals["3"])}</div>
              </div>
            </div>

            <div className="mt-4">
              <div className="flex flex-wrap items-baseline justify-between gap-2 text-[13px] tabular-nums">
                <span className="text-muted">
                  Ổ <span className="font-mono-path text-foreground">{report.volume_root}</span> trống{" "}
                  <b className="text-foreground">{fmt(report.volume_free_before)}</b>
                </span>
                <span className="font-medium text-ok">
                  Dự kiến sau dọn: {fmt(report.volume_free_after)} (+{fmt(report.total_reclaimable)})
                </span>
              </div>
              <div className="mt-2 flex h-2.5 w-full overflow-hidden rounded-full bg-field">
                <div className="h-full bg-foreground/25" style={{ width: `${Math.max(0, beforePct - freedPct)}%` }} />
                <div className="h-full bg-ok" style={{ width: `${freedPct}%` }} />
              </div>
            </div>

            <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
              <div role="tablist" aria-label="Lọc theo tầng rủi ro" className="inline-flex rounded-xl border border-line bg-field p-1">
                {([
                  [0, "Tất cả"],
                  [1, "Tier 1"],
                  [2, "Tier 2"],
                  [3, "Tier 3"],
                ] as const).map(([t, label]) => (
                  <button
                    key={t}
                    type="button"
                    role="tab"
                    aria-selected={tierFilter === t}
                    onClick={() => setTierFilter(t)}
                    className={`cursor-pointer rounded-lg px-3 py-1 text-[13px] font-medium transition-[background-color,color] duration-150 ${
                      tierFilter === t ? "bg-surface text-foreground shadow-sm" : "text-muted hover:text-foreground"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
              <span className="text-[13px] tabular-nums text-muted">{items.length} mục</span>
            </div>

            <div className="mt-3 min-h-0 flex-1 overflow-y-auto divide-y divide-line/60 border-t border-line pr-1">
              {!items.length ? (
                <div className="py-8 text-center text-[14px] text-muted">Không có mục nào trong tầng này.</div>
              ) : (
                items.map((it, idx) => (
                  <div key={`${it.path}-${idx}`} className="flex items-center gap-3 py-2.5">
                    <span className="flex w-11 shrink-0 items-center gap-1.5 text-[13px] font-medium tabular-nums">
                      <span className={`size-1.5 rounded-full ${TIER_DOT[it.tier]}`} />
                      <span className={TIER_TEXT[it.tier]}>T{it.tier}</span>
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-[14px] font-medium">{it.name}</div>
                      <div className="font-mono-path truncate text-[13px] text-muted" title={it.path}>
                        {it.path}
                      </div>
                      <div className="truncate text-[13px] text-muted/80">{it.reason}</div>
                    </div>
                    <span className="shrink-0 text-[14px] font-medium tabular-nums">{fmt(it.size)}</span>
                  </div>
                ))
              )}
            </div>

            <div className="mt-4 flex flex-wrap items-center justify-end gap-2 border-t border-line pt-4">
              <Button variant="secondary" icon={copied ? <Check size={16} weight="bold" /> : <Copy size={16} />} onClick={copyMd}>
                {copied ? "Đã chép Markdown" : "Sao chép Markdown"}
              </Button>
              <Button variant="secondary" icon={<DownloadSimple size={16} />} onClick={downloadJson}>
                Tải JSON
              </Button>
              <Button onClick={onClose}>Đóng</Button>
            </div>
          </>
        )
      )}
    </Modal>
  );
}
