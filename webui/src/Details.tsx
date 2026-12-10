import { useEffect, useMemo, useState } from "react";
import { CircleNotch, FolderOpen, MagnifyingGlass, PushPin, WarningCircle, X } from "@phosphor-icons/react";
import { api, errorMessage, fmt, type Cat, type Item } from "./api";
import Modal from "./ui/Modal";
import Button from "./ui/Button";

const isMultiFileNote = (p: string) => /^\d+\s+file$/i.test(p.trim());
const isFsPath = (p: string) => /^([a-zA-Z]:[\\/]|\/|~[\\/])/.test(p.trim());

export default function Details({ cat, onClose }: { cat: Cat; onClose: () => void }) {
  const [items, setItems] = useState<Item[] | null>(null);
  const [pins, setPins] = useState<Set<string>>(new Set());
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");

  const load = () => {
    setItems(null);
    setError("");
    Promise.all([api.items(cat.id), api.pins_list().catch(() => [])])
      .then(([its, ps]) => {
        setItems(its);
        setPins(new Set(ps));
      })
      .catch((err) => {
        setError(errorMessage(err, "Không tải được danh sách chi tiết."));
        setItems([]);
      });
  };

  useEffect(() => {
    load();
  }, [cat.id]);

  const togglePin = async (path: string) => {
    const has = pins.has(path);
    try {
      const next = has ? await api.pin_remove(path) : await api.pin_add(path);
      setPins(new Set(next));
    } catch (err) {
      setError(errorMessage(err, "Không cập nhật được trạng thái ghim."));
    }
  };

  const filtered = useMemo(() => {
    if (!items) return [];
    const q = query.trim().toLowerCase();
    if (!q) return items;
    return items.filter((it) => it.name.toLowerCase().includes(q) || it.path.toLowerCase().includes(q));
  }, [items, query]);

  return (
    <Modal onClose={onClose} wide>
      <div className="flex items-start gap-4">
        <div className="min-w-0 flex-1">
          <h2 className="truncate text-[17px] font-semibold tracking-tight">{cat.name}</h2>
          <div className="mt-1 text-[13px] text-muted tabular-nums">
            {fmt(cat.size)} · {cat.count.toLocaleString("en-US")} mục
            {items && query.trim() && ` · khớp ${filtered.length}`}
          </div>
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

      <div className="relative mt-4">
        <MagnifyingGlass size={15} className="pointer-events-none absolute top-1/2 left-3.5 -translate-y-1/2 text-muted" />
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Lọc theo tên hoặc đường dẫn..."
          className="h-9 w-full rounded-lg border border-line bg-field pr-8 pl-9 text-[13px] text-foreground outline-none transition-[border-color] duration-150 focus:border-accent"
        />
        {query && (
          <button
            type="button"
            aria-label="Xoá tìm kiếm"
            onClick={() => setQuery("")}
            className="absolute top-1/2 right-2.5 -translate-y-1/2 cursor-pointer text-muted hover:text-foreground"
          >
            <X size={14} weight="bold" />
          </button>
        )}
      </div>

      {error && (
        <div className="mt-3 flex items-center justify-between gap-3 rounded-xl border border-bad/30 bg-bad/10 px-3.5 py-2.5 text-[14px] text-bad">
          <span className="flex items-center gap-2">
            <WarningCircle size={16} weight="fill" className="shrink-0" />
            {error}
          </span>
          <Button variant="ghost" className="h-7 px-2.5 text-[13px]" onClick={load}>
            Thử lại
          </Button>
        </div>
      )}

      <div className="mt-4 min-h-0 flex-1 overflow-y-auto pr-1">
        {!items ? (
          <CircleNotch size={20} className="mx-auto my-8 animate-spin text-accent" />
        ) : !filtered.length ? (
          <div className="py-8 text-center text-[14px] text-muted">Không có mục nào khớp bộ lọc.</div>
        ) : (
          <ul className="flex flex-col divide-y divide-line/50">
            {filtered.map((it) => {
              const canOpen = !!it.path && !isMultiFileNote(it.path) && isFsPath(it.path);
              const pinned = pins.has(it.path);
              return (
                <li key={it.name + it.path} className="flex items-center gap-3 px-2 py-2.5 hover:bg-field/50">
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-[14px] font-medium">{it.name}</div>
                    <div className="font-mono-path truncate text-[13px] text-muted" title={it.path}>
                      {it.path}
                    </div>
                  </div>
                  <span className="shrink-0 text-[14px] tabular-nums">{fmt(it.size)}</span>
                  {canOpen && (
                    <>
                      <button
                        type="button"
                        title={pinned ? "Bỏ ghim" : "Ghim giữ lại"}
                        onClick={() => togglePin(it.path)}
                        className={`flex size-7 shrink-0 cursor-pointer items-center justify-center rounded-lg transition-[background-color,color] duration-150 ${
                          pinned ? "bg-accent/15 text-accent" : "text-muted hover:bg-field-hi hover:text-foreground"
                        }`}
                      >
                        <PushPin size={15} weight={pinned ? "fill" : "regular"} />
                      </button>
                      <button
                        type="button"
                        title="Mở vị trí"
                        onClick={() => api.open_path(it.path, true).catch(() => {})}
                        className="flex size-7 shrink-0 cursor-pointer items-center justify-center rounded-lg text-muted transition-[background-color,color] duration-150 hover:bg-field-hi hover:text-foreground"
                      >
                        <FolderOpen size={16} weight="fill" />
                      </button>
                    </>
                  )}
                </li>
              );
            })}
          </ul>
        )}
        {items && cat.items > items.length && (
          <div className="px-2 pt-3 text-[13px] text-muted">
            Hiển thị {items.length} mục lớn nhất / {cat.items.toLocaleString("en-US")}
          </div>
        )}
      </div>
    </Modal>
  );
}
