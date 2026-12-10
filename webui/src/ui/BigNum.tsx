import { useEffect, useRef, useState } from "react";
import { fmt } from "../api";

function useAnimatedValue(target: number): number {
  const [displayValue, setDisplayValue] = useState(target);
  const currentRef = useRef(target);

  useEffect(() => {
    const startVal = currentRef.current;
    const startTime = performance.now();
    let frameId = 0;

    const tick = (now: number) => {
      const elapsed = Math.max(0, now - startTime);
      const progress = Math.min(1, elapsed / 420);
      const eased = 1 - Math.pow(1 - progress, 3);
      const nextVal = startVal + (target - startVal) * eased;
      currentRef.current = nextVal;
      setDisplayValue(nextVal);
      if (progress < 1) {
        frameId = requestAnimationFrame(tick);
      }
    };

    frameId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frameId);
  }, [target]);

  return displayValue;
}

export default function BigNum({ label, bytes }: { label: string; bytes: number }) {
  const animated = Math.max(0, Math.round(useAnimatedValue(bytes)));
  const [amount, unit = "B"] = fmt(animated).split(" ");
  return (
    <div className="min-w-0">
      <div className="text-[13px] font-medium text-muted">{label}</div>
      <div className="mt-1 flex items-baseline gap-2 leading-none font-semibold tracking-[-0.04em] tabular-nums">
        <span className="text-[40px] sm:text-[52px]">{amount}</span>
        <span className="text-[17px] text-muted sm:text-[22px]">{unit}</span>
      </div>
    </div>
  );
}
