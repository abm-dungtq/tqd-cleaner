import { useEffect, useState, type ReactNode } from "react";
import {
  Broom,
  ChartPieSlice,
  CircleNotch,
  Flask,
  HardDrives,
  List,
  Moon,
  SquaresFour,
  Sun,
  TreeStructure,
  Warning,
  X,
  type Icon,
} from "@phosphor-icons/react";
import { api, fmt, type DiskPressure } from "./api";
import QuickClean from "./QuickClean";
import VibeLab from "./VibeLab";
import Disk from "./Disk";
import Apps from "./Apps";
import Health from "./Health";
import Update from "./Update";
import About from "./About";
import { useBusy, useReclaimable } from "./busy";
import { ConfirmHost } from "./ui/confirm";

type Page = "quick" | "vibe" | "deep" | "tree" | "apps" | "health";

const NAV: [Page, string, Icon][] = [
  ["quick", "Dọn nhanh", Broom],
  ["vibe", "Vibecoding Lab", Flask],
  ["deep", "Dọn chuyên sâu", ChartPieSlice],
  ["tree", "Cây thư mục", TreeStructure],
  ["apps", "Ứng dụng", SquaresFour],
  ["health", "Tình trạng", HardDrives],
];

export default function App() {
  const [page, setPage] = useState<Page>("quick");
  const [seen, setSeen] = useState<Set<Page>>(new Set(["quick"]));
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme || "dark");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [pressure, setPressure] = useState<DiskPressure | null>(null);
  const [alertDismissed, setAlertDismissed] = useState(false);
  const busy = useBusy().split(",");
  const reclaim = useReclaimable();

  const pick = (t: string) => {
    const next = t === "light" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    setTheme(next);
  };

  useEffect(() => {
    api
      .theme()
      .then(pick)
      .catch(() => pick(document.documentElement.dataset.theme || "dark"));
    api
      .disk_pressure()
      .then(setPressure)
      .catch(() => {});
  }, []);

  const changeTheme = (next: "light" | "dark") => {
    pick(next);
    api.theme(next).then(pick).catch(() => {});
  };

  const go = (p: Page) => {
    setPage(p);
    setSeen((s) => new Set(s).add(p));
    setSidebarOpen(false);
  };

  const pane = (show: boolean, el: ReactNode) => (
    <div className="h-full overflow-y-auto" hidden={!show}>
      {el}
    </div>
  );
  const disk = page === "deep" || page === "tree";
  const usedPct = pressure && pressure.total > 0 ? Math.min(100, ((pressure.total - pressure.free) / pressure.total) * 100) : 0;

  const sidebarContent = (
    <>
      <div className="flex items-center justify-between gap-2 px-2.5 pt-2 pb-4">
        <div className="flex min-w-0 items-center gap-3">
          <img src="./logo.png" alt="TQD-Cleaner" className="size-10 shrink-0 rounded-xl shadow-sm" />
          <div className="min-w-0">
            <div className="truncate text-[17px] font-semibold tracking-[-0.02em]">TQD-Cleaner</div>
            <div className="truncate text-[13px] text-muted">Storage Workbench</div>
          </div>
        </div>
        <button
          type="button"
          aria-label="Đóng thanh điều hướng"
          onClick={() => setSidebarOpen(false)}
          className="flex size-8 items-center justify-center rounded-lg text-muted hover:bg-field hover:text-foreground md:hidden"
        >
          <X size={18} weight="bold" />
        </button>
      </div>

      <nav aria-label="Điều hướng chính" className="flex flex-col gap-1">
        {NAV.map(([key, name, I]) => {
          const active = page === key;
          return (
            <button
              key={key}
              type="button"
              aria-current={active ? "page" : undefined}
              onClick={() => go(key)}
              className={`relative flex cursor-pointer items-center gap-3 rounded-lg px-3.5 py-2 text-left text-[14px] font-medium transition-[background-color,color] duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent ${
                active
                  ? "bg-[var(--nav)] text-foreground shadow-[var(--nav-shadow)] before:absolute before:inset-y-2 before:left-1 before:w-[3px] before:rounded-full before:bg-accent"
                  : "text-muted hover:bg-field hover:text-foreground"
              }`}
            >
              <I size={19} weight={active ? "fill" : "regular"} className={active ? "text-accent" : ""} />
              <span className="whitespace-nowrap">{name}</span>
              {busy.includes(key) && !active && <CircleNotch size={14} weight="bold" className="ml-auto animate-spin text-accent" />}
            </button>
          );
        })}
      </nav>

      <div className="mt-auto flex flex-col gap-2.5 pt-4">
        {(pressure?.total || reclaim.scanned) && (
          <div className="rounded-xl border border-line bg-field/70 px-3 py-2.5 text-[13px] tabular-nums">
            {pressure && pressure.total > 0 && (
              <>
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono-path truncate text-muted">{pressure.root}</span>
                  <span className={pressure.alert ? "font-semibold text-warn" : "font-medium text-foreground"}>
                    trống {fmt(pressure.free)}
                  </span>
                </div>
                <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-background">
                  <div
                    className={`h-full rounded-full transition-[width] duration-300 ${pressure.alert ? "bg-warn" : "bg-accent"}`}
                    style={{ width: `${usedPct}%` }}
                  />
                </div>
              </>
            )}
            {reclaim.scanned && (
              <div className={`flex items-center justify-between ${pressure && pressure.total > 0 ? "mt-2 border-t border-line pt-2" : ""}`}>
                <span className="text-muted">Thu hồi dự kiến</span>
                <span className="font-semibold text-ok">{fmt(reclaim.bytes)}</span>
              </div>
            )}
          </div>
        )}

        <Update />
        <About />

        <div role="tablist" aria-label="Giao diện sáng tối" className="flex rounded-xl border border-line bg-field p-1">
          {([
            ["light", "Sáng", Sun],
            ["dark", "Tối", Moon],
          ] as const).map(([k, text, I]) => (
            <button
              key={k}
              type="button"
              role="tab"
              aria-selected={theme === k}
              onClick={() => changeTheme(k)}
              className={`flex h-8 flex-1 cursor-pointer items-center justify-center gap-1.5 rounded-lg text-[13px] font-medium transition-[background-color,color] duration-150 ${
                theme === k ? "bg-surface text-foreground shadow-sm" : "text-muted hover:text-foreground"
              }`}
            >
              <I size={15} weight="fill" />
              {text}
            </button>
          ))}
        </div>

        <div className="flex items-center justify-between px-2 pt-0.5 text-[13px] text-muted">
          <span>
            Dev: <b className="font-medium text-foreground">DũngTQ</b>
          </span>
          <a
            href="https://tqd.me"
            target="_blank"
            rel="noreferrer"
            className="font-mono-path text-accent hover:underline"
          >
            Tqd.me
          </a>
        </div>
      </div>
    </>
  );

  return (
    <div className="flex h-full flex-col md:flex-row">
      <header className="flex items-center justify-between border-b border-line bg-surface px-4 py-2.5 md:hidden">
        <button
          type="button"
          aria-label="Mở thanh điều hướng"
          onClick={() => setSidebarOpen(true)}
          className="flex size-9 items-center justify-center rounded-lg border border-line bg-field text-foreground"
        >
          <List size={20} weight="bold" />
        </button>
        <div className="flex items-center gap-2">
          <img src="./logo.png" alt="TQD-Cleaner" className="size-7 rounded-lg" />
          <span className="text-[15px] font-semibold tracking-tight">TQD-Cleaner</span>
        </div>
        <div className="text-[13px] font-semibold tabular-nums text-ok">{reclaim.scanned ? fmt(reclaim.bytes) : ""}</div>
      </header>

      {sidebarOpen && (
        <div className="fixed inset-0 z-40 bg-[var(--overlay)] backdrop-blur-[2px] md:hidden" onClick={() => setSidebarOpen(false)} />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-50 flex w-64 shrink-0 flex-col border-r border-line bg-surface p-3 transition-transform duration-200 md:static md:w-64 md:translate-x-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        {sidebarContent}
      </aside>

      <main className="flex min-w-0 flex-1 flex-col overflow-hidden">
        {pressure?.alert && pressure.enabled && !alertDismissed && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-warn/30 bg-warn/10 px-5 py-2.5 text-[13px]">
            <div className="flex min-w-0 items-center gap-2 text-foreground">
              <Warning size={17} weight="fill" className="shrink-0 text-warn" />
              <span>
                Ổ <b className="font-mono-path">{pressure.root}</b> còn trống <b>{fmt(pressure.free)}</b> ({pressure.free_pct}%). Chỉ cảnh báo, không tự động xoá.
              </span>
            </div>
            <div className="flex items-center gap-3">
              <button type="button" onClick={() => go("quick")} className="cursor-pointer font-medium text-accent hover:underline">
                Mở Dọn nhanh
              </button>
              <button type="button" onClick={() => go("vibe")} className="cursor-pointer font-medium text-accent hover:underline">
                Vibecoding Lab
              </button>
              <button
                type="button"
                aria-label="Ẩn cảnh báo dung lượng"
                onClick={() => setAlertDismissed(true)}
                className="cursor-pointer rounded p-0.5 text-muted hover:text-foreground"
              >
                <X size={14} weight="bold" />
              </button>
            </div>
          </div>
        )}
        <div className="min-h-0 flex-1 overflow-hidden">
          {pane(page === "quick", <QuickClean />)}
          {seen.has("vibe") && pane(page === "vibe", <VibeLab />)}
          {(seen.has("deep") || seen.has("tree")) && pane(disk, <Disk mode={page === "tree" ? "tree" : "deep"} />)}
          {seen.has("apps") && pane(page === "apps", <Apps />)}
          {seen.has("health") && pane(page === "health", <Health onPressureChange={setPressure} />)}
        </div>
      </main>
      <ConfirmHost />
    </div>
  );
}
