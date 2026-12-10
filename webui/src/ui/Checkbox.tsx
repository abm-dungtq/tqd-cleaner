import { Check, Minus } from "@phosphor-icons/react";
import type { ReactNode } from "react";

export default function Checkbox({
  checked,
  mixed = false,
  onChange,
  children,
  disabled = false,
  className = "",
}: {
  checked: boolean;
  mixed?: boolean;
  onChange: (v: boolean) => void;
  children?: ReactNode;
  disabled?: boolean;
  className?: string;
}) {
  const on = checked || mixed;
  return (
    <button
      type="button"
      role="checkbox"
      aria-checked={mixed ? "mixed" : checked}
      disabled={disabled}
      onClick={(e) => {
        e.stopPropagation();
        onChange(!checked);
      }}
      className={`group inline-flex min-w-0 cursor-pointer items-center gap-3 text-left disabled:cursor-default disabled:opacity-40 ${className}`}
    >
      <span
        className={`flex size-[18px] shrink-0 items-center justify-center rounded-[5px] border-[1.5px] transition-[background-color,border-color] duration-150 ${
          on ? "border-accent bg-accent text-on-accent" : "border-tick bg-field group-hover:border-accent"
        }`}
      >
        {checked ? (
          <Check size={11} weight="bold" className="pop" />
        ) : (
          mixed && <Minus size={11} weight="bold" className="pop" />
        )}
      </span>
      {children}
    </button>
  );
}
