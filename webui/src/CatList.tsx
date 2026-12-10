import { CaretRight, CircleNotch, Warning } from "@phosphor-icons/react";
import { fmt, num, type Cat, type Tier } from "./api";
import Checkbox from "./ui/Checkbox";
import GroupCard from "./ui/GroupCard";

const TIER_DOT: Record<Tier, string> = {
  1: "bg-ok",
  2: "bg-warn",
  3: "bg-bad",
};

const TIER_LABEL: Record<Tier, string> = {
  1: "T1 · An toàn",
  2: "T2 · Tạo lại",
  3: "T3 · Thủ công",
};

const GROUP_ORDER = [
  "Vibecoding & AI",
  "Trình duyệt",
  "Zalo",
  "Bản cập nhật & Bộ cài cũ",
  "Hệ thống macOS",
  "Hệ thống Windows",
  "File trùng",
];

export default function CatList(p: {
  cats: Cat[];
  sel: Set<string>;
  scanning: boolean;
  onToggle: (ids: string[], on: boolean) => void;
  onDetails: (c: Cat) => void;
}) {
  const byGroup = new Map<string, Cat[]>();
  for (const c of p.cats) byGroup.set(c.group, [...(byGroup.get(c.group) ?? []), c]);
  const orderedKeys = [...byGroup.keys()].sort((a, b) => {
    const ia = GROUP_ORDER.indexOf(a);
    const ib = GROUP_ORDER.indexOf(b);
    return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib);
  });
  const groups = new Map<string, Cat[]>(orderedKeys.map((k) => [k, byGroup.get(k)!]));

  if (!groups.size) {
    return (
      <div className="panel rounded-xl px-5 py-6 text-center text-[14px] text-muted">
        Không có danh mục nào khớp bộ lọc hiện tại.
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-3 pb-6">
      {[...groups].map(([g, items], gi) => {
        const on = items.filter((c) => p.sel.has(c.id));
        const onSize = on.reduce((s, c) => s + c.size, 0);
        const total = items.reduce((s, c) => s + c.size, 0);
        const busy = p.scanning && items.some((c) => !c.done);
        const defaultOpen = g === "Vibecoding & AI" || groups.size <= 2;
        return (
          <GroupCard
            key={g}
            group={g}
            index={gi}
            defaultOpen={defaultOpen}
            check={{
              checked: items.length > 0 && on.length === items.length,
              mixed: on.length > 0 && on.length < items.length,
              onChange: (v) => p.onToggle(items.map((c) => c.id), v),
            }}
            right={
              busy ? (
                <CircleNotch size={16} className="animate-spin text-muted" />
              ) : onSize > 0 ? (
                <>
                  <span className="font-semibold text-foreground">{fmt(onSize)}</span>
                  {onSize < total && <span className="text-[13px] text-muted">/ {fmt(total)}</span>}
                </>
              ) : (
                <span className={total ? "text-foreground/75" : "text-muted"}>{fmt(total)}</span>
              )
            }
          >
            {items.map((c) => (
              <Row key={c.id} c={c} on={p.sel.has(c.id)} scanning={p.scanning} onToggle={p.onToggle} onDetails={p.onDetails} />
            ))}
          </GroupCard>
        );
      })}
    </div>
  );
}

function Row({
  c,
  on,
  scanning,
  onToggle,
  onDetails,
}: {
  c: Cat;
  on: boolean;
  scanning: boolean;
  onToggle: (ids: string[], on: boolean) => void;
  onDetails: (c: Cat) => void;
}) {
  const empty = c.done && c.size === 0 && c.count === 0;
  const tier: Tier = c.tier ?? 1;
  return (
    <div className="flex items-center gap-3 rounded-lg py-2 pr-2 pl-4 transition-[background-color] duration-150 hover:bg-field/60 sm:pl-12">
      <Checkbox checked={on} onChange={(v) => onToggle([c.id], v)} className="min-w-0 flex-1">
        <span className={`truncate text-[14px] ${empty ? "text-muted" : "text-foreground"}`}>{c.name}</span>
      </Checkbox>
      {c.error && (
        <span title={c.error} className="shrink-0">
          <Warning size={17} weight="fill" className="text-warn" />
        </span>
      )}
      <span title={TIER_LABEL[tier]} className="hidden w-11 shrink-0 items-center gap-1.5 text-[13px] tabular-nums text-muted sm:inline-flex">
        <span className={`size-1.5 rounded-full ${TIER_DOT[tier]}`} />
        T{tier}
      </span>
      <div className="flex w-28 shrink-0 items-baseline justify-end gap-2 text-[14px] tabular-nums sm:w-36">
        {!c.done && scanning ? (
          <CircleNotch size={15} className="animate-spin text-muted" />
        ) : (
          <>
            {c.count > 0 && <span className="text-[13px] text-muted">{num(c.count)}</span>}
            <span className={c.size > 0 ? "font-medium text-foreground" : "text-muted"}>{fmt(c.size)}</span>
          </>
        )}
      </div>
      <button
        type="button"
        disabled={!c.items}
        onClick={() => onDetails(c)}
        title="Xem chi tiết"
        className="flex size-8 shrink-0 cursor-pointer items-center justify-center rounded-lg text-muted transition-[background-color,color] duration-150 enabled:hover:bg-field-hi enabled:hover:text-foreground disabled:cursor-default disabled:opacity-20"
      >
        <CaretRight size={15} weight="bold" />
      </button>
    </div>
  );
}
