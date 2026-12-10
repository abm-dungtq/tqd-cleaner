import { useEffect, useMemo, useRef, useState } from "react";
import { AppWindow, ArrowsClockwise, CheckCircle, CircleNotch, MagnifyingGlass, WarningCircle, X } from "@phosphor-icons/react";
import { api, errorMessage, fmt, type App } from "./api";
import { confirmAction } from "./ui/confirm";
import BigNum from "./ui/BigNum";
import Button from "./ui/Button";

const ago = (t: number | null) =>
  t
    ? `Mở lần cuối ${new Date(t * 1000).toLocaleDateString("vi-VN")} (${Math.floor((Date.now() / 1000 - t) / 86400)} ngày)`
    : "Chưa thấy mở";

export default function Apps() {
  const [list, setList] = useState<App[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState<{ ok: boolean; msg: string } | null>(null);
  const [icons, setIcons] = useState<string[]>([]);
  const [win, setWin] = useState(true);
  const [query, setQuery] = useState("");
  const [removingIdx, setRemovingIdx] = useState<number | null>(null);
  const reqIdRef = useRef(0);

  const load = async () => {
    const id = ++reqIdRef.current;
    setLoading(true);
    setList(null);
    setIcons([]);
    try {
      const l = await api.apps_list();
      if (id !== reqIdRef.current) return;
      setList(l);
      try {
        const ic = await api.app_icons();
        if (id === reqIdRef.current) setIcons(ic);
      } catch {
        // Ignore non-fatal icon load errors
      }
    } catch (err) {
      if (id !== reqIdRef.current) return;
      setNotice({ ok: false, msg: errorMessage(err, "Không đọc được danh sách ứng dụng.") });
      setList([]);
    } finally {
      if (id === reqIdRef.current) setLoading(false);
    }
  };

  useEffect(() => {
    load();
    api.fast_info().then((o) => setWin(o.win)).catch(() => {});
  }, []);

  const remove = async (a: App) => {
    const ok = await confirmAction({
      title: `Gỡ ${a.name}?`,
      ok: win ? "Gỡ cài đặt" : "Chuyển vào Thùng rác",
      body: (
        <p className="text-[14px] text-muted">
          {win
            ? "TQD-Cleaner sẽ mở trình gỡ cài đặt của chính app này. Làm theo hướng dẫn trong đó."
            : "Chuyển app vào Thùng rác. Dữ liệu của app trong ~/Library vẫn giữ."}
        </p>
      ),
    });
    if (!ok) return;
    setRemovingIdx(a.i);
    try {
      const r = await api.apps_uninstall(a.i);
      setNotice({ ok: r.ok, msg: r.msg });
      if (r.reload) await load();
    } catch (err) {
      setNotice({ ok: false, msg: errorMessage(err, `Không gỡ được ${a.name}.`) });
    } finally {
      setRemovingIdx(null);
    }
  };

  const filtered = useMemo(() => {
    if (!list) return [];
    const q = query.trim().toLowerCase();
    if (!q) return list;
    return list.filter((a) => a.name.toLowerCase().includes(q));
  }, [list, query]);

  const total = list?.reduce((s, a) => s + a.size, 0) ?? 0;

  return (
    <div className="mx-auto flex max-w-5xl flex-col gap-5 px-5 py-6 sm:px-8 sm:py-7">
      <section className="panel rounded-2xl p-6">
        <div className="flex flex-wrap items-end justify-between gap-4 sm:gap-6">
          <div className="min-w-0">
            <BigNum label="App lâu không dùng" bytes={total} />
            <div className="mt-2.5 text-[13px] text-muted tabular-nums">
              {loading ? "Đang đọc danh sách app..." : `${list?.length ?? 0} app trên 60 ngày chưa mở`}
            </div>
          </div>
          <Button variant="secondary" icon={<ArrowsClockwise size={16} weight="bold" />} disabled={loading} onClick={load}>
            Làm mới
          </Button>
        </div>

        {notice && (
          <div
            className={`mt-4 flex items-start gap-2.5 rounded-xl border px-4 py-3 text-[14px] ${
              notice.ok ? "border-ok/30 bg-ok/10 text-ok" : "border-bad/30 bg-bad/10 text-bad"
            }`}
          >
            {notice.ok ? (
              <CheckCircle size={18} weight="fill" className="mt-0.5 shrink-0" />
            ) : (
              <WarningCircle size={18} weight="fill" className="mt-0.5 shrink-0" />
            )}
            <span className="flex-1 text-foreground">{notice.msg}</span>
            <button
              type="button"
              aria-label="Đóng thông báo"
              onClick={() => setNotice(null)}
              className="cursor-pointer rounded-md p-0.5 text-muted hover:text-foreground"
            >
              <X size={15} weight="bold" />
            </button>
          </div>
        )}
      </section>

      {list && list.length > 0 && (
        <div className="relative">
          <MagnifyingGlass size={15} className="pointer-events-none absolute top-1/2 left-3.5 -translate-y-1/2 text-muted" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Tìm ứng dụng theo tên..."
            className="h-10 w-full rounded-xl border border-line bg-surface pr-9 pl-10 text-[14px] text-foreground outline-none transition-[border-color] duration-150 focus:border-accent"
          />
          {query && (
            <button
              type="button"
              aria-label="Xoá tìm kiếm"
              onClick={() => setQuery("")}
              className="absolute top-1/2 right-3 -translate-y-1/2 cursor-pointer text-muted hover:text-foreground"
            >
              <X size={14} weight="bold" />
            </button>
          )}
        </div>
      )}

      {loading || !list ? (
        <CircleNotch size={22} className="mx-auto my-6 animate-spin text-accent" />
      ) : !list.length ? (
        <div className="panel rounded-xl px-5 py-4 text-[14px] text-muted">Không thấy app nào lâu không dùng.</div>
      ) : !filtered.length ? (
        <div className="panel rounded-xl px-5 py-4 text-center text-[14px] text-muted">
          Không tìm thấy ứng dụng khớp "{query}".
        </div>
      ) : (
        <div className="panel rise flex flex-col divide-y divide-line/60 rounded-2xl p-1.5">
          {filtered.map((a) => (
            <div key={a.i} className="flex items-center gap-4 rounded-lg px-4 py-2.5 transition-[background-color] duration-150 hover:bg-field/60">
              {icons[a.i] ? (
                <img src={icons[a.i]} alt="" className="pop size-8 shrink-0 rounded-lg object-contain" />
              ) : (
                <AppWindow size={32} weight="fill" className="shrink-0 text-muted/40" />
              )}
              <div className="min-w-0 flex-1">
                <div className="truncate text-[14px] font-medium">{a.name}</div>
                <div className="truncate text-[13px] text-muted">{ago(a.last)}</div>
              </div>
              <span className="w-24 text-right text-[14px] font-medium tabular-nums">{a.size ? fmt(a.size) : "-"}</span>
              <Button variant="secondary" loading={removingIdx === a.i} disabled={removingIdx !== null} onClick={() => remove(a)}>
                Gỡ
              </Button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
