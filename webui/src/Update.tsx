import { useEffect, useState } from "react";
import { ArrowCircleUp } from "@phosphor-icons/react";
import { api, errorMessage, listen } from "./api";
import Button from "./ui/Button";

export default function Update() {
  const [ver, setVer] = useState<string | null>(null);
  const [ratio, setRatio] = useState<number | null>(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    let alive = true;
    api
      .update_check()
      .then((v) => {
        if (alive) setVer(v);
      })
      .catch(() => {});
    const off = listen((e) => e.t === "update" && setRatio(e.ratio));
    return () => {
      alive = false;
      off();
    };
  }, []);

  if (!ver) return null;

  const go = async () => {
    setErr("");
    setRatio(0);
    try {
      const e = await api.update_install();
      if (e) {
        setErr(e);
        setRatio(null);
      }
    } catch (err) {
      setErr(errorMessage(err, "Không thể tải bản cập nhật."));
      setRatio(null);
    }
  };

  return (
    <div className="panel rounded-xl p-3">
      <div className="flex items-center gap-2 px-1 text-[14px] font-semibold">
        <ArrowCircleUp size={18} weight="fill" className="shrink-0 text-accent" />
        <span className="truncate">Bản mới {ver}</span>
      </div>
      {ratio === null ? (
        <Button className="mt-3 w-full" onClick={go}>
          Cập nhật
        </Button>
      ) : (
        <div className="mt-3 flex h-9 items-center gap-3 px-1">
          <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-field">
            <div className="h-full rounded-full bg-accent transition-[width]" style={{ width: `${ratio * 100}%` }} />
          </div>
          <span className="text-[13px] tabular-nums text-muted">{Math.round(ratio * 100)}%</span>
        </div>
      )}
      {err && <div className="mt-2 px-1 text-[13px] text-bad">{err}</div>}
    </div>
  );
}
