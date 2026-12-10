import { useSyncExternalStore } from "react";

const on = new Set<string>();
const subs = new Set<() => void>();
let snap = "";

let reclaimableBytes = 0;
let reclaimableScanned = false;
const reclaimSubs = new Set<() => void>();
let reclaimSnap = { bytes: 0, scanned: false };

export function markBusy(key: string, v: boolean) {
  if (v) on.add(key);
  else on.delete(key);
  snap = [...on].join(",");
  subs.forEach((f) => f());
}

export const useBusy = () =>
  useSyncExternalStore(
    (f) => (subs.add(f), () => void subs.delete(f)),
    () => snap,
  );

export function setReclaimable(bytes: number, scanned = true) {
  if (reclaimableBytes === bytes && reclaimableScanned === scanned) return;
  reclaimableBytes = bytes;
  reclaimableScanned = scanned;
  reclaimSnap = { bytes, scanned };
  reclaimSubs.forEach((f) => f());
}

export const useReclaimable = () =>
  useSyncExternalStore(
    (f) => (reclaimSubs.add(f), () => void reclaimSubs.delete(f)),
    () => reclaimSnap,
  );
