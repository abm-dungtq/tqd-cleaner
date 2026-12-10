import { useCallback, useEffect, useRef, useState } from "react";
import { CaretDown, Check, MagnifyingGlass } from "@phosphor-icons/react";

export type Option = { value: string; label: string; meta?: string };

const normalize = (s: string) =>
  s.normalize("NFD").replace(/\p{Diacritic}/gu, "").replace(/đ/gi, "d").replace(/\s+/g, "").toLowerCase();

export default function Select({
  value,
  onChange,
  options,
  disabled = false,
  className = "",
}: {
  value: string;
  onChange: (v: string) => void;
  options: Option[];
  disabled?: boolean;
  className?: string;
}) {
  const searchable = options.length > 6;
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [pos, setPos] = useState<{ left: number; width: number; top?: number; bottom?: number }>();
  const ref = useRef<HTMLDivElement>(null);
  const btnRef = useRef<HTMLButtonElement>(null);
  const current = options.find((o) => o.value === value);

  const place = useCallback(() => {
    const r = btnRef.current?.getBoundingClientRect();
    if (!r) return;
    const below = window.innerHeight - r.bottom;
    setPos({
      left: r.left,
      width: r.width,
      ...(below < 300 && r.top > below ? { bottom: window.innerHeight - r.top + 8 } : { top: r.bottom + 8 }),
    });
  }, []);

  const close = () => {
    setOpen(false);
    setQuery("");
  };

  useEffect(() => {
    const out = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && close();
    document.addEventListener("mousedown", out);
    return () => document.removeEventListener("mousedown", out);
  }, []);

  useEffect(() => {
    if (!open) return;
    place();
    window.addEventListener("scroll", place, true);
    window.addEventListener("resize", place);
    return () => {
      window.removeEventListener("scroll", place, true);
      window.removeEventListener("resize", place);
    };
  }, [open, place]);

  const q = normalize(query);
  const list = q ? options.filter((o) => normalize(o.label).includes(q)) : options;
  const choose = (v: string) => {
    onChange(v);
    close();
  };

  return (
    <div className={`relative ${className}`} ref={ref}>
      <button
        ref={btnRef}
        type="button"
        disabled={disabled}
        onClick={() => (open ? close() : setOpen(true))}
        className="flex h-10 w-full cursor-pointer items-center justify-between gap-2 rounded-xl border border-line bg-field pr-3 pl-4 text-sm transition-colors enabled:hover:border-accent disabled:cursor-default disabled:opacity-40"
      >
        <span className="truncate">{current?.label}</span>
        <CaretDown size={14} className={`shrink-0 text-foreground/40 transition-transform ${open ? "rotate-180" : ""}`} />
      </button>
      {open && pos && (
        <div
          style={{ left: pos.left, top: pos.top, bottom: pos.bottom, minWidth: Math.max(pos.width, 200) }}
          className="rise fixed z-[60] flex flex-col overflow-hidden rounded-xl border border-line bg-surface p-1.5 shadow-xl shadow-black/40"
        >
          {searchable && (
            <div className="relative mb-1">
              <MagnifyingGlass size={15} className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-foreground/40" />
              <input
                autoFocus
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && list[0]) choose(list[0].value);
                  if (e.key === "Escape") close();
                }}
                placeholder="Tìm"
                className="h-9 w-full rounded-lg border border-line bg-field pr-4 pl-9 text-sm outline-none focus:border-accent"
              />
            </div>
          )}
          <div className="max-h-64 overflow-y-auto">
            {list.map((o) => (
              <button
                key={o.value}
                type="button"
                onClick={() => choose(o.value)}
                className={`flex w-full cursor-pointer items-center justify-between gap-3 rounded-lg px-3 py-2 text-left text-sm transition-colors hover:bg-field-hi ${
                  o.value === value ? "text-accent" : "text-foreground/75"
                }`}
              >
                <span className="truncate">{o.label}</span>
                <span className="flex shrink-0 items-center gap-2">
                  {o.meta && <span className="text-xs tabular-nums text-foreground/40">{o.meta}</span>}
                  {o.value === value && <Check size={15} />}
                </span>
              </button>
            ))}
            {!list.length && <p className="px-3 py-3 text-center text-sm text-foreground/40">Không có kết quả</p>}
          </div>
        </div>
      )}
    </div>
  );
}
