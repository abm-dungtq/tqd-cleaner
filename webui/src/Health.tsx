import { useEffect, useState } from "react";
import { ArrowsClockwise, CircleNotch, HardDrive, ShieldCheck, Warning, WarningCircle, X } from "@phosphor-icons/react";
import { api, errorMessage, fmt, num, type Disk, type DiskPressure, type Health as H } from "./api";
import Button from "./ui/Button";
import Checkbox from "./ui/Checkbox";

const LEVEL = {
  ok: { label: "Tốt", dot: "bg-ok", text: "text-ok" },
  warn: { label: "Cảnh báo", dot: "bg-warn", text: "text-warn" },
  bad: { label: "Nên thay ổ", dot: "bg-bad", text: "text-bad" },
  unknown: { label: "Không rõ", dot: "bg-muted", text: "text-muted" },
} as const;

function DiskCard({ d, h, asking, onElevate }: { d: Disk; h: H; asking: boolean; onElevate: () => void }) {
  const lvl = LEVEL[d.level] ?? LEVEL.unknown;
  const kind = [d.media && d.media !== "Unspecified" ? d.media : "Không rõ loại", d.bus, fmt(d.size)].filter(Boolean).join(" · ");
  const stats: [string, string][] = [];
  if (d.pct !== null) stats.push(["Sức khoẻ", `${d.pct}%`]);
  if (d.temp !== null) stats.push(["Nhiệt độ" + (d.temp_max ? ` · tối đa ${d.temp_max}°C` : ""), `${d.temp}°C`]);
  if (d.hours !== null) stats.push(["Giờ chạy", num(d.hours)]);
  if (d.smart) stats.push(["Lỗi đọc/ghi", String((d.read_err ?? 0) + (d.write_err ?? 0))]);
  const note =
    h.os === "darwin"
      ? "macOS chỉ cho biết ổ còn tốt hay đang hỏng."
      : h.admin
        ? "Ổ này không cung cấp % sức khoẻ, nhiệt độ."
        : "% sức khoẻ, nhiệt độ, lỗi đọc/ghi cần quyền admin.";

  return (
    <section className="panel rise rounded-2xl p-6">
      <div className="flex items-start justify-between gap-4">
        <div className="flex min-w-0 items-start gap-3">
          <div className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-field text-accent">
            <HardDrive size={20} weight="fill" />
          </div>
          <div className="min-w-0">
            <div className="truncate text-[17px] font-semibold tracking-tight">{d.name}</div>
            <div className="mt-1 text-[13px] text-muted">{kind}</div>
          </div>
        </div>
        <span className={`inline-flex shrink-0 items-center gap-2 text-[14px] font-semibold tabular-nums ${lvl.text}`}>
          <span className={`size-2 rounded-full ${lvl.dot}`} />
          {lvl.label}
          {d.pct !== null && ` · ${d.pct}%`}
        </span>
      </div>
      {d.smart ? (
        <div className="mt-5 grid grid-cols-2 divide-y divide-line border-t border-line pt-4 sm:grid-cols-4 sm:divide-x sm:divide-y-0">
          {stats.map(([label, value]) => (
            <div key={label} className="px-2 py-2 first:pl-0">
              <div className="text-[17px] font-semibold tracking-tight tabular-nums sm:text-[20px]">{value}</div>
              <div className="mt-0.5 truncate text-[13px] text-muted">{label}</div>
            </div>
          ))}
        </div>
      ) : (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-4 border-t border-line pt-4 text-[14px] text-muted">
          <span>{note}</span>
          {h.os === "win32" && !h.admin && (
            <Button variant="secondary" loading={asking} icon={<ShieldCheck size={16} weight="fill" />} onClick={onElevate}>
              Cấp quyền admin
            </Button>
          )}
        </div>
      )}
      {d.issues.length > 0 && (
        <div className={`mt-4 flex items-start gap-2 text-[14px] font-medium ${lvl.text}`}>
          <Warning size={18} weight="fill" className="mt-0.5 shrink-0" />
          <span>{d.issues.join("; ")}</span>
        </div>
      )}
    </section>
  );
}

export default function Health({ onPressureChange }: { onPressureChange?: (p: DiskPressure) => void }) {
  const [h, setH] = useState<H | null>(null);
  const [pressure, setPressure] = useState<DiskPressure | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [asking, setAsking] = useState(false);

  const load = async () => {
    setLoading(true);
    setError("");
    setH(null);
    try {
      const [data, p] = await Promise.all([api.health(), api.disk_pressure().catch(() => null)]);
      setH(data);
      if (p) {
        setPressure(p);
        onPressureChange?.(p);
      }
    } catch (err) {
      setError(errorMessage(err, "Không đọc được thông tin sức khoẻ ổ cứng."));
    } finally {
      setLoading(false);
    }
  };

  const updatePressure = async (patch: { enabled?: boolean; threshold_pct?: number; threshold_gb?: number }) => {
    try {
      const next = await api.disk_pressure(patch);
      setPressure(next);
      onPressureChange?.(next);
    } catch (err) {
      setError(errorMessage(err, "Không lưu được cài đặt cảnh báo dung lượng."));
    }
  };

  const elevate = async () => {
    setAsking(true);
    setError("");
    try {
      const ok = await api.elevate();
      if (ok) await load();
    } catch (err) {
      setError(errorMessage(err, "Không thể cấp quyền admin."));
    } finally {
      setAsking(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  return (
    <div className="mx-auto flex max-w-5xl flex-col gap-5 px-5 py-6 sm:px-8 sm:py-7">
      <div className="flex items-center justify-between">
        <h1 className="text-[17px] font-semibold">Ổ cứng &amp; S.M.A.R.T.</h1>
        <Button variant="secondary" icon={<ArrowsClockwise size={16} weight="bold" />} disabled={loading} onClick={load}>
          Làm mới
        </Button>
      </div>

      {error && (
        <div className="flex items-start gap-2.5 rounded-xl border border-bad/30 bg-bad/10 px-4 py-3 text-[14px] text-bad">
          <WarningCircle size={18} weight="fill" className="mt-0.5 shrink-0" />
          <span className="flex-1">{error}</span>
          <button
            type="button"
            aria-label="Ẩn lỗi"
            onClick={() => setError("")}
            className="cursor-pointer rounded-md p-0.5 text-bad/80 hover:text-bad"
          >
            <X size={15} weight="bold" />
          </button>
        </div>
      )}

      {loading ? (
        <CircleNotch size={22} className="mx-auto my-6 animate-spin text-accent" />
      ) : !h ? (
        <div className="panel rounded-xl px-5 py-4 text-[14px] text-muted">Không có dữ liệu ổ cứng.</div>
      ) : (
        <>
          {h.disks.map((d, i) => (
            <DiskCard key={`${d.name}-${i}`} d={d} h={h} asking={asking} onElevate={elevate} />
          ))}
          {!h.disks.length && (
            <div className="panel rounded-xl px-5 py-4 text-[14px] text-muted">Không đọc được thông tin ổ cứng vật lý.</div>
          )}

          <h2 className="mt-2 text-[15px] font-semibold">Phân vùng &amp; Dung lượng</h2>
          <div className="panel rise flex flex-col divide-y divide-line/60 rounded-2xl p-2">
            {h.vols.map((v, i) => {
              const low = v.total > 0 && v.free < v.total * 0.1;
              const pct = v.total > 0 ? Math.min(100, Math.max(0, ((v.total - v.free) / v.total) * 100)) : 0;
              return (
                <div key={`${v.root}-${i}`} className="flex flex-wrap items-center gap-3 px-3 py-3 sm:flex-nowrap sm:gap-4">
                  <span
                    className="font-mono-path min-w-16 max-w-44 shrink-0 truncate rounded-lg border border-line bg-field px-2.5 py-1 text-[13px] font-semibold"
                    title={v.root}
                  >
                    {v.root}
                  </span>
                  <div className="h-2.5 min-w-24 flex-1 overflow-hidden rounded-full bg-field">
                    <div
                      className={`h-full rounded-full transition-[width] duration-300 ${low ? "bg-bad" : "bg-accent"}`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                  <span className={`shrink-0 text-right text-[13px] tabular-nums sm:w-64 ${low ? "font-medium text-bad" : "text-muted"}`}>
                    trống {fmt(v.free)} / {fmt(v.total)}
                    {low && ` · còn ${Math.floor((v.free * 100) / v.total)}%`}
                  </span>
                </div>
              );
            })}
          </div>

          {pressure && (
            <section className="panel rounded-2xl p-5">
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div>
                  <h2 className="text-[15px] font-semibold">Cảnh báo áp lực dung lượng (không tự động xoá)</h2>
                  <p className="mt-0.5 text-[13px] text-muted">
                    Hiển thị nhắc nhở khi ổ hệ thống ({pressure.root}) xuống dưới ngưỡng dung lượng trống.
                  </p>
                </div>
                <Checkbox checked={pressure.enabled} onChange={(v) => updatePressure({ enabled: v })}>
                  <span className="text-[14px] font-medium">Bật cảnh báo</span>
                </Checkbox>
              </div>
              <div className="mt-4 flex flex-wrap items-center gap-4 border-t border-line pt-4 text-[13px]">
                <label className="flex items-center gap-2 text-muted">
                  Ngưỡng phần trăm tối thiểu
                  <select
                    value={pressure.threshold_pct}
                    disabled={!pressure.enabled}
                    onChange={(e) => updatePressure({ threshold_pct: Number(e.target.value) })}
                    className="h-8 rounded-lg border border-line bg-field px-2.5 text-foreground outline-none focus:border-accent"
                  >
                    {[10, 15, 20, 25].map((n) => (
                      <option key={n} value={n}>
                        {n}%
                      </option>
                    ))}
                  </select>
                </label>
                <label className="flex items-center gap-2 text-muted">
                  Ngưỡng dung lượng trống tối thiểu
                  <select
                    value={pressure.threshold_gb}
                    disabled={!pressure.enabled}
                    onChange={(e) => updatePressure({ threshold_gb: Number(e.target.value) })}
                    className="h-8 rounded-lg border border-line bg-field px-2.5 text-foreground outline-none focus:border-accent"
                  >
                    {[15, 30, 50, 100].map((n) => (
                      <option key={n} value={n}>
                        {n} GB
                      </option>
                    ))}
                  </select>
                </label>
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
