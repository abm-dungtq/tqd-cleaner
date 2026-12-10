import type { ReactNode } from "react";

type TooltipProps = {
  text: string;
  children: ReactNode;
};

/** Lightweight CSS-driven hover tooltip aligned to Swiss Industrial surface tokens. */
export default function Tooltip({ text, children }: TooltipProps) {
  return (
    <span className="group relative inline-flex items-center">
      {children}
      <span
        role="tooltip"
        className="pointer-events-none absolute bottom-full left-1/2 z-20 mb-2 -translate-x-1/2 rounded-lg border border-line bg-surface px-2.5 py-1.5 text-xs whitespace-nowrap text-foreground opacity-0 shadow-[var(--shadow-float)] transition-opacity duration-150 group-hover:opacity-100"
      >
        {text}
      </span>
    </span>
  );
}
