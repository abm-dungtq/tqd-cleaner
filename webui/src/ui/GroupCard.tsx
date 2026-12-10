import { useState, type ReactNode } from "react";
import { CaretDown } from "@phosphor-icons/react";
import { COLORS } from "../api";
import { groupIcon } from "./icons";
import Checkbox from "./Checkbox";

export default function GroupCard({
  group,
  right,
  check,
  children,
  index = 0,
  defaultOpen = false,
}: {
  group: string;
  right: ReactNode;
  check?: { checked: boolean; mixed: boolean; onChange: (v: boolean) => void };
  children: ReactNode;
  index?: number;
  defaultOpen?: boolean;
}) {
  const [open, setOpen] = useState(defaultOpen);
  const I = groupIcon(group);
  return (
    <section className="panel rise overflow-hidden rounded-xl" style={{ animationDelay: `${index * 30}ms` }}>
      <div
        onClick={() => setOpen(!open)}
        className={`flex cursor-pointer items-center gap-3 px-4 py-3 transition-[background-color] duration-150 hover:bg-field/70 ${
          open ? "bg-field/45" : ""
        }`}
      >
        {check ? <Checkbox {...check} /> : <span className="w-5 shrink-0" />}
        <I size={20} weight="fill" className="shrink-0" style={{ color: COLORS[group] ?? "var(--accent)" }} />
        <span className="flex-1 truncate text-[15px] font-semibold tracking-[-0.01em]">{group}</span>
        <div className="flex items-baseline gap-2 text-[14px] tabular-nums">{right}</div>
        <CaretDown
          size={15}
          weight="bold"
          className={`shrink-0 text-muted transition-transform duration-150 ${open ? "rotate-180" : ""}`}
        />
      </div>
      {open && <div className="divide-y divide-line/60 border-t border-line bg-surface p-1.5">{children}</div>}
    </section>
  );
}
