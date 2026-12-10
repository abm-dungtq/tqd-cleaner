import type { ButtonHTMLAttributes, ReactNode } from "react";
import { CircleNotch } from "@phosphor-icons/react";

type Variant = "primary" | "secondary" | "ghost" | "danger";

const VARIANTS: Record<Variant, string> = {
  primary: "bg-accent text-on-accent shadow-[inset_0_1px_0_rgba(248,250,251,0.22)] hover:brightness-110",
  secondary: "border border-line bg-field text-foreground hover:border-accent hover:bg-field-hi",
  ghost: "text-muted hover:bg-field hover:text-foreground",
  danger: "bg-[#c81e1e] text-[#f8fafb] shadow-[inset_0_1px_0_rgba(248,250,251,0.18)] hover:bg-[#b91c1c] disabled:bg-field disabled:text-muted disabled:opacity-100",
};

export default function Button({
  variant = "primary",
  loading = false,
  icon,
  className = "",
  children,
  disabled,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; loading?: boolean; icon?: ReactNode }) {
  return (
    <button
      type="button"
      {...rest}
      disabled={disabled || loading}
      className={`inline-flex h-9 shrink-0 cursor-pointer items-center justify-center gap-2 rounded-lg px-3.5 text-[14px] font-medium transition-[background-color,border-color,color,transform,opacity] duration-150 ease-[cubic-bezier(0.22,1,0.36,1)] enabled:active:scale-[0.98] disabled:cursor-default disabled:opacity-45 ${VARIANTS[variant]} ${className}`}
    >
      {loading ? <CircleNotch size={16} className="animate-spin" /> : icon}
      {children}
    </button>
  );
}
