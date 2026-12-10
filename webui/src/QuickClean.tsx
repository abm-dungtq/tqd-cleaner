import { useEffect, useMemo, useState } from "react";
import { MagnifyingGlass, ShieldWarning, X } from "@phosphor-icons/react";
import { markBusy, setReclaimable } from "./busy";
import { api, COLORS, errorMessage, fmt, listen, type Cat, type Summary } from "./api";
import { confirmAction } from "./ui/confirm";
import Button from "./ui/Button";
import Checkbox from "./ui/Checkbox";
import Hero from "./Hero";
import CatList from "./CatList";
import Details from "./Details";
import DryRunModal from "./DryRunModal";

export type Mode = "idle" | "scan" | "clean";
type Filter = "all" | "vibe" | "tier1" | "nonempty" | "selected";

const isVibeGroup = (g: string) => g === "Vibecoding & AI" || g === "Lập trình & AI";

export default function QuickClean() {
  const [cats, setCats] = useState<Cat[]>([]);
  const [sel, setSel] = useState<Set<string>>(new Set());
  const [mode, setMode] = useState<Mode>("idle");
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [ratio, setRatio] = useState(0);
  const [result, setResult] = useState<Summary | null>(null);
  const [details, setDetails] = useState<Cat | null>(null);
  const [dryRunOpen, setDryRunOpen] = useState(false);
  const [docker, setDocker] = useState(false);
  const [filter, setFilter] = useState<Filter>("all");
  const [query, setQuery] = useState("");

  const defaults = (cs: Cat[]) => new Set(cs.filter((c) => c.def).map((c) => c.id));

  const scan = async (keepResult = false) => {
    if (!keepResult) setResult(null);
    setError("");
    setMode("scan");
    setStatus("Đang quét...");
    setCats((cs) => cs.map((c) => ({ ...c, done: false })));
    try {
      const stopped = await api.scan();
      setStatus(stopped ? "Đã dừng quét." : "");
    } catch (err) {
      setError(errorMessage(err, "Quét rác thất bại."));
      setStatus("");
    } finally {
      setMode("idle");
    }
  };

  useEffect(() => {
    const off = listen((e) => {
      if (e.t === "cat") setCats((cs) => cs.map((c) => (c.id === e.cat.id ? e.cat : c)));
      else if (e.t === "status") setStatus(e.text);
      else if (e.t === "progress") {
        setRatio(e.ratio);
        setStatus(e.text);
      }
    });
    api.docker().then(setDocker).catch(() => {});
    api
      .rules()
      .then((cs) => {
        setCats(cs);
        setSel(defaults(cs));
        scan();
      })
      .catch((err) => {
        setError(errorMessage(err, "Không tải được danh sách quy tắc dọn dẹp."));
      });
    return off;
  }, []);

  useEffect(() => markBusy("quick", mode !== "idle"), [mode]);

  useEffect(() => {
    if (!cats.length) return;
    const anyDone = cats.some((c) => c.done);
    const total = cats.reduce((s, c) => s + c.size, 0);
    if (anyDone) setReclaimable(total, true);
  }, [cats]);

  const chosen = useMemo(() => cats.filter((c) => sel.has(c.id) && (c.size > 0 || c.count > 0)), [cats, sel]);
  const selSize = chosen.reduce((s, c) => s + c.size, 0);
  const allOn = cats.length > 0 && cats.every((c) => sel.has(c.id));
  const warnCats = useMemo(() => cats.filter((c) => !!c.error), [cats]);

  const filteredCats = useMemo(() => {
    const q = query.trim().toLowerCase();
    return cats.filter((c) => {
      if (filter === "vibe" && !isVibeGroup(c.group)) return false;
      if (filter === "tier1" && (c.tier ?? 1) !== 1) return false;
      if (filter === "nonempty" && c.size === 0 && c.count === 0) return false;
      if (filter === "selected" && !sel.has(c.id)) return false;
      if (q && !c.name.toLowerCase().includes(q) && !c.group.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [cats, filter, sel, query]);

  const toggle = (ids: string[], on: boolean) =>
    setSel((s) => {
      const n = new Set(s);
      for (const id of ids)
        if (on) n.add(id);
        else n.delete(id);
      return n;
    });

  const stop = async () => {
    try {
      await api.cancel();
    } catch (err) {
      setError(errorMessage(err, "Không thể dừng tác vụ hiện tại."));
    }
  };

  const clean = async () => {
    const ok = await confirmAction({
      title: `Xoá vĩnh viễn ${fmt(selSize)}?`,
      danger: true,
      ok: "Xoá",
      body: (
        <ul className="flex flex-col gap-2 text-[14px]">
          {chosen.map((c) => (
            <li key={c.id} className="flex items-center gap-2.5">
              <span className="size-2 shrink-0 rounded-full" style={{ background: COLORS[c.group] ?? "var(--accent)" }} />
              <span className="flex-1 truncate text-foreground">{c.name}</span>
              <span className="tabular-nums text-muted">{fmt(c.size)}</span>
            </li>
          ))}
        </ul>
      ),
    });
    if (!ok) return;
    setError("");
    setMode("clean");
    setRatio(0);
    setStatus("Đang dọn...");
    let cleaned = false;
    try {
      const sum = await api.clean(chosen.map((c) => c.id));
      setResult(sum);
      cleaned = true;
    } catch (err) {
      setError(errorMessage(err, "Dọn dẹp thất bại."));
      setMode("idle");
      setStatus("");
    }
    if (cleaned) {
      await scan(true);
    }
  };

  const compactDocker = async () => {
    const ok = await confirmAction({
      title: "Thu nhỏ ổ ảo Docker?",
      body: "Docker Desktop và WSL sẽ bị tắt trong lúc thu nhỏ.",
      ok: "Thu nhỏ",
    });
    if (!ok) return;
    try {
      await api.docker_compact();
    } catch (err) {
      setError(errorMessage(err, "Không thể chạy lệnh thu nhỏ Docker."));
    }
  };

  const tabs: { id: Filter; label: string; count: number }[] = [
    { id: "all", label: "Tất cả", count: cats.length },
    { id: "vibe", label: "Vibecoding & AI", count: cats.filter((c) => isVibeGroup(c.group)).length },
    { id: "tier1", label: "An toàn T1", count: cats.filter((c) => (c.tier ?? 1) === 1).length },
    { id: "nonempty", label: "Có rác", count: cats.filter((c) => c.size > 0 || c.count > 0).length },
    { id: "selected", label: "Đã chọn", count: cats.filter((c) => sel.has(c.id)).length },
  ];

  return (
    <div className="mx-auto flex max-w-5xl flex-col gap-5 px-5 py-6 sm:px-8 sm:py-7">
      <div className="flex items-baseline justify-between gap-4">
        <h1 className="text-[17px] font-semibold tracking-[-0.01em]">Dọn nhanh hệ thống &amp; Vibecoding</h1>
        <span className="hidden text-[13px] text-muted sm:inline">An toàn 3 tầng · giữ token &amp; lịch sử</span>
      </div>

      <Hero
        cats={cats}
        sel={sel}
        mode={mode}
        status={status}
        error={error}
        onDismissError={() => setError("")}
        ratio={ratio}
        result={result}
        selSize={selSize}
        onScan={() => scan()}
        onStop={stop}
        onClean={clean}
        onDryRun={() => setDryRunOpen(true)}
      />

      {warnCats.length > 0 && mode === "idle" && (
        <div className="flex items-start gap-2.5 rounded-xl border border-warn/30 bg-warn/10 px-4 py-3 text-[13px] text-foreground">
          <ShieldWarning size={18} weight="fill" className="mt-0.5 shrink-0 text-warn" />
          <div className="min-w-0 flex-1">
            <span className="font-semibold text-warn">{warnCats.length} mục cần quyền hoặc dịch vụ đang tắt:</span>{" "}
            {warnCats.map((c) => c.name).join(", ")}.
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div role="tablist" aria-label="Lọc danh mục dọn nhanh" className="inline-flex max-w-full flex-wrap rounded-xl border border-line bg-field p-1">
          {tabs.map((ch) => (
            <button
              key={ch.id}
              type="button"
              role="tab"
              aria-selected={filter === ch.id}
              onClick={() => setFilter(ch.id)}
              className={`inline-flex h-7 cursor-pointer items-center gap-1.5 rounded-lg px-3 text-[13px] font-medium transition-[background-color,color] duration-150 ${
                filter === ch.id ? "bg-surface text-foreground shadow-sm" : "text-muted hover:text-foreground"
              }`}
            >
              <span>{ch.label}</span>
              <span className={`tabular-nums ${filter === ch.id ? "text-muted" : ""}`}>{ch.count}</span>
            </button>
          ))}
        </div>

        <div className="flex w-full flex-col gap-3 sm:w-auto sm:flex-row sm:items-center">
          <div className="relative w-full sm:w-52">
            <MagnifyingGlass size={14} className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-muted" />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Lọc quy tắc..."
              className="h-9 w-full rounded-lg border border-line bg-field pr-7 pl-8 text-[13px] text-foreground outline-none transition-[border-color] duration-150 focus:border-accent"
            />
            {query && (
              <button
                type="button"
                aria-label="Xoá tìm kiếm"
                onClick={() => setQuery("")}
                className="absolute top-1/2 right-2 -translate-y-1/2 cursor-pointer text-muted hover:text-foreground"
              >
                <X size={13} weight="bold" />
              </button>
            )}
          </div>
          <div className="flex items-center justify-between gap-3 sm:justify-start">
            <Checkbox checked={allOn} onChange={(v) => setSel(v ? new Set(cats.map((c) => c.id)) : new Set())}>
              <span className="text-[14px] font-medium">Chọn tất cả</span>
            </Checkbox>
            <div className="flex items-center gap-2">
              {docker && (
                <Button variant="secondary" className="h-8 px-2.5 text-[13px]" onClick={compactDocker}>
                  Thu nhỏ Docker
                </Button>
              )}
              <Button variant="secondary" className="h-8 px-2.5 text-[13px]" onClick={() => setSel(defaults(cats))}>
                Mặc định
              </Button>
            </div>
          </div>
        </div>
      </div>

      <CatList cats={filteredCats} sel={sel} scanning={mode === "scan"} onToggle={toggle} onDetails={setDetails} />
      {details && <Details cat={details} onClose={() => setDetails(null)} />}
      {dryRunOpen && <DryRunModal onClose={() => setDryRunOpen(false)} />}
    </div>
  );
}
