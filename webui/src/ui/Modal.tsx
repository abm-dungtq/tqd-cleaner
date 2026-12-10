import { useEffect, type ReactNode } from "react";
import { createPortal } from "react-dom";

export default function Modal({
  onClose,
  children,
  wide = false,
}: {
  onClose?: () => void;
  children: ReactNode;
  wide?: boolean;
}) {
  useEffect(() => {
    if (!onClose) return;
    const k = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", k);
    return () => document.removeEventListener("keydown", k);
  }, [onClose]);

  const node = (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[var(--overlay)] px-5 backdrop-blur-[2px]"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal
        onClick={(e) => e.stopPropagation()}
        className={`rise flex max-h-[86vh] w-full flex-col rounded-2xl border border-line bg-surface p-6 shadow-[var(--shadow-modal)] ${
          wide ? "max-w-3xl" : "max-w-md"
        }`}
      >
        {children}
      </div>
    </div>
  );

  return typeof document !== "undefined" ? createPortal(node, document.body) : node;
}
