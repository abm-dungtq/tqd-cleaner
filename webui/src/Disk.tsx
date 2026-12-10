import { useEffect, useState } from "react";
import { markBusy } from "./busy";
import {
  ArrowsClockwise,
  CircleNotch,
  Info,
  MagnifyingGlass,
  ShieldCheck,
  Stop,
  Trash,
  Warning,
  WarningCircle,
  X,
} from "@phosphor-icons/react";
import { api, errorMessage, fmt, listen, topLevel, type Dir, type Drive, type Group, type Row, type ScanDone, type Sel } from "./api";
import { confirmAction } from "./ui/confirm";
import BigNum from "./ui/BigNum";
import Button from "./ui/Button";
import Checkbox from "./ui/Checkbox";
import Select from "./ui/Select";
import Tooltip from "./ui/Tooltip";
import { DeepView, TreeView } from "./DiskRows";

type DiskViewMode = "deep" | "tree";

const isSubpathOrSame = (candidate: string, parentDir: string) =>
  candidate === parentDir || candidate.startsWith(parentDir + "\\") || candidate.startsWith(parentDir + "/");

function buildDeleteConfirmationBody(
  targets: string[],
  sizes: Sel,
  riskMap: Record<string, string>,
  permanent: boolean,
) {
  const riskyPaths = targets.filter((p) => p in riskMap);
  const safePaths = targets.filter((p) => !(p in riskMap));
  const ordered = [...riskyPaths, ...safePaths];
  const overflowNote = riskMap[""];

  return (
    <div className="flex flex-col gap-2 text-[14px]">
      {riskyPaths.length > 0 && (
        <div className="flex items-center gap-2 rounded-xl bg-bad/10 px-3 py-2.5 font-medium text-bad">
          <Warning size={18} weight="fill" className="shrink-0" />
          {targets.length === 1 ? "Mục này" : `${riskyPaths.length} mục`} quan trọng, kiểm tra kỹ trước khi xoá.
        </div>
      )}
      {overflowNote && (
        <div className="flex items-center gap-2 rounded-xl bg-bad/10 px-3 py-2.5 font-medium text-bad">
          <Warning size={18} weight="fill" className="shrink-0" />
          {overflowNote}
        </div>
      )}
      <p className="text-muted">
        {targets.length} mục ·{" "}
        {permanent
          ? "xoá trực tiếp khỏi ổ đĩa, không qua Thùng rác."
          : "đưa vào Thùng rác (có thể khôi phục; ổ chỉ trống thêm sau khi dọn Thùng rác)."}
      </p>
      <ul className="flex flex-col gap-1.5">
        {ordered.slice(0, 8).map((p) => (
          <li key={p} className="flex flex-col">
            <div className="flex gap-3">
              <span className="font-mono-path flex-1 truncate text-[13px]" title={p}>
                {p}
              </span>
              <span className="tabular-nums text-muted">{fmt(sizes[p] ?? 0)}</span>
            </div>
            {riskMap[p] && <span className="text-[13px] text-bad">{riskMap[p]}</span>}
          </li>
        ))}
      </ul>
      {targets.length > 8 && <p className="text-muted">và {targets.length - 8} mục khác</p>}
    </div>
  );
}

export default function Disk({ mode }: { mode: DiskViewMode }) {
  const [drives, setDrives] = useState<Drive[]>([]);
  const [root, setRoot] = useState("");
  const [osCap, setOsCap] = useState({ win: false, admin: false });
  const [fastMode, setFastMode] = useState(false);
  const [busy, setBusy] = useState<"" | "scan" | "delete">("");
  const [statusText, setStatusText] = useState("");
  const [errorText, setErrorText] = useState("");
  const [scanMeta, setScanMeta] = useState<ScanDone | null>(null);
  const [groups, setGroups] = useState<Group[]>([]);
  const [dirSnap, setDirSnap] = useState<Dir | null>(null);
  const [bigFiles, setBigFiles] = useState<Row[]>([]);
  const [treeSubView, setTreeSubView] = useState<"dir" | "big">("dir");
  const [expandedNodes, setExpandedNodes] = useState<Record<string, Row[]>>({});
  const [selectionByMode, setSelectionByMode] = useState<Record<DiskViewMode, Sel>>({ deep: {}, tree: {} });
  const [permanentDelete, setPermanentDelete] = useState(false);

  useEffect(() => {
    api
      .drives()
      .then((list) => {
        setDrives(list);
        setRoot((cur) => cur || (list.find((d) => d.sys) ?? list[0])?.root || "");
      })
      .catch((err) => {
        setErrorText(errorMessage(err, "Không đọc được danh sách ổ đĩa."));
      });
    Promise.all([api.fast_info(), api.fast_pref()])
      .then(([cap, savedFast]) => {
        setOsCap(cap);
        setFastMode(cap.admin || savedFast);
      })
      .catch(() => {});
    return listen((evt) => {
      if (evt.t === "disk") setStatusText(evt.text);
    });
  }, []);

  const refreshViews = async (path: string) => {
    const [nextGroups, nextDir, nextBig] = await Promise.all([api.disk_sugg(), api.disk_dir(path), api.disk_big()]);
    setGroups(nextGroups);
    setDirSnap(nextDir);
    setBigFiles(nextBig);
  };

  const updateFastPref = (enabled: boolean) => {
    setFastMode(enabled);
    api.fast_pref(enabled).catch(() => {});
  };

  const handleScanToggle = async () => {
    if (busy) {
      try {
        await api.disk_cancel();
      } catch (err) {
        setErrorText(errorMessage(err, "Không thể dừng quét ổ đĩa."));
      }
      return;
    }
    setErrorText("");
    setBusy("scan");
    const activeMode = mode;
    markBusy(activeMode, true);
    try {
      let useMft = fastMode && osCap.win;
      if (useMft && !osCap.admin) {
        setStatusText("Đang chờ cấp quyền admin...");
        useMft = await api.elevate();
        setOsCap((prev) => ({ ...prev, admin: useMft }));
        if (!useMft) updateFastPref(false);
      }
      setStatusText("Đang quét...");
      const result = await api.disk_scan(root, useMft);
      if (!result) {
        setStatusText("Đã dừng.");
        return;
      }
      setExpandedNodes({});
      setSelectionByMode({ deep: result.sel, tree: {} });
      setStatusText(
        `${result.stopped ? "Đã dừng" : "Xong"} trong ${Math.round(result.secs)}s · đọc được ${fmt(result.scanned)} / đã dùng ${fmt(result.used)}`,
      );
      await refreshViews(result.root);
      setScanMeta(result);
    } catch (err) {
      setErrorText(errorMessage(err, "Quét ổ đĩa thất bại."));
      setStatusText("");
    } finally {
      setBusy("");
      markBusy(activeMode, false);
    }
  };

  const handleTogglePin = async (row: Row) => {
    if (!row.path) return;
    setErrorText("");
    try {
      if (row.pinned) {
        await api.pin_remove(row.path);
      } else {
        await api.pin_add(row.path);
        const prunePinned = (map: Sel): Sel =>
          Object.fromEntries(Object.entries(map).filter(([p]) => !isSubpathOrSame(p, row.path)));
        setSelectionByMode((prev) => ({ deep: prunePinned(prev.deep), tree: prunePinned(prev.tree) }));
      }
      await refreshViews(dirSnap?.path ?? scanMeta?.root ?? root);
    } catch (err) {
      setErrorText(errorMessage(err, "Không cập nhật được ghim giữ lại."));
    }
  };

  const activeSel = selectionByMode[mode];
  const topTargets = topLevel(Object.keys(activeSel));
  const selectedTotal = topTargets.reduce((sum, p) => sum + activeSel[p], 0);

  const setRowsSelection = (rows: Row[], checked: boolean) => {
    setSelectionByMode((prev) => {
      const next = { ...prev[mode] };
      for (const r of rows) {
        if (checked && !r.pinned) next[r.path] = r.size;
        else delete next[r.path];
      }
      return { ...prev, [mode]: next };
    });
  };

  const executeDeletion = async (targets: string[], sizeMap: Sel, singleRow = false) => {
    if (busy || !targets.length) return;
    setErrorText("");
    const byteTotal = targets.reduce((sum, p) => sum + (sizeMap[p] ?? 0), 0);
    let riskMap: Record<string, string> = {};
    try {
      const requestedSizes = Object.fromEntries(targets.map((p) => [p, sizeMap[p] ?? 0]));
      riskMap = await api.disk_risk(requestedSizes, !permanentDelete);
    } catch (err) {
      setErrorText(errorMessage(err, "Không kiểm tra được rủi ro trước khi xoá."));
      return;
    }

    const hasWarnings = targets.some((p) => p in riskMap) || Boolean(riskMap[""]);
    const confirmed = await confirmAction({
      title: permanentDelete ? `Xoá vĩnh viễn ${fmt(byteTotal)}?` : `Chuyển ${fmt(byteTotal)} vào Thùng rác?`,
      danger: permanentDelete || hasWarnings,
      ok: permanentDelete ? "Xoá vĩnh viễn" : "Chuyển vào Thùng rác",
      require: (permanentDelete && !singleRow) || hasWarnings ? "ok" : undefined,
      body: buildDeleteConfirmationBody(targets, sizeMap, riskMap, permanentDelete),
    });
    if (!confirmed) return;

    setBusy("delete");
    const activeMode = mode;
    markBusy(activeMode, true);
    try {
      const { done, failed, stopped } = await api.disk_delete(targets, mode === "tree", !permanentDelete);
      const freed = done.reduce((sum, p) => sum + (sizeMap[p] ?? 0), 0);
      const isGone = (p: string) => failed.includes(p) || done.some((d) => isSubpathOrSame(p, d));
      const stripMap = (map: Sel): Sel => Object.fromEntries(Object.entries(map).filter(([p]) => !isGone(p)));
      setSelectionByMode((prev) => ({ deep: stripMap(prev.deep), tree: stripMap(prev.tree) }));
      setStatusText(
        (stopped ? "Đã dừng. " : "") +
          (permanentDelete
            ? `Đã xoá ${done.length} mục, giải phóng ${fmt(freed)}.`
            : `Đã chuyển ${done.length} mục (${fmt(freed)}) vào Thùng rác, dọn Thùng rác để trống ổ.`) +
          (failed.length && !stopped ? ` Còn sót ${failed.length} mục đang mở, bị khoá hoặc đã ghim.` : ""),
      );
      await refreshViews(dirSnap?.path ?? scanMeta?.root ?? root);
      api.drives().then(setDrives).catch(() => {});
    } catch (err) {
      setErrorText(errorMessage(err, "Xoá mục trên ổ đĩa thất bại."));
    } finally {
      setBusy("");
      markBusy(activeMode, false);
    }
  };

  const scannedRoot = scanMeta?.root ?? "";
  const rootChanged = !!scannedRoot && !!root && scannedRoot !== root;
  const activeDrive = drives.find((d) => d.root === root);
  const reclaimableBytes = groups.reduce((sum, g) => sum + g.can, 0);
  const usedBytes = activeDrive ? activeDrive.total - activeDrive.free : 0;
  const lowSpace = activeDrive ? activeDrive.free < activeDrive.total * 0.1 : false;

  const drivePicker = (
    <Select
      className={mode === "tree" ? "w-full sm:w-64" : "w-44"}
      value={root}
      onChange={setRoot}
      disabled={!!busy}
      options={drives.map((d) => ({ value: d.root, label: d.root, meta: `trống ${fmt(d.free)}` }))}
    />
  );

  const scanActionBtn = (
    <Button
      variant={busy ? "secondary" : "primary"}
      disabled={!root}
      className={mode === "tree" ? "w-full sm:w-64" : ""}
      icon={
        busy ? (
          <Stop size={16} weight="fill" />
        ) : scanMeta ? (
          <ArrowsClockwise size={16} weight="bold" />
        ) : (
          <MagnifyingGlass size={16} weight="bold" />
        )
      }
      onClick={handleScanToggle}
    >
      {busy
        ? "Dừng"
        : mode === "tree"
          ? scanMeta
            ? rootChanged
              ? `Quét ${root}`
              : "Quét lại"
            : "Quét thư mục"
          : scanMeta
            ? rootChanged
              ? `Phân tích ${root}`
              : "Phân tích lại"
            : "Bắt đầu phân tích"}
    </Button>
  );

  const fastCheckbox = osCap.win && (
    <Checkbox checked={fastMode} onChange={updateFastPref} disabled={!!busy}>
      <span className="flex items-center gap-1.5 text-[14px] whitespace-nowrap text-muted">
        Tăng tốc
        <Tooltip text="Yêu cầu quyền Admin để đọc MFT NTFS">
          <ShieldCheck size={16} weight="fill" className={fastMode ? "text-accent" : "text-muted"} />
        </Tooltip>
      </span>
    </Checkbox>
  );

  const statusFooter = (busy || statusText) && (
    <div className="flex min-h-5 max-w-full min-w-0 items-center gap-2 text-[13px] text-muted">
      {busy && <CircleNotch size={15} className="shrink-0 animate-spin text-accent" />}
      <span className="truncate">{statusText}</span>
    </div>
  );

  const errorBanner = errorText && (
    <div className="mt-3 flex items-start gap-2.5 rounded-xl border border-bad/30 bg-bad/10 px-4 py-3 text-[14px] text-bad">
      <WarningCircle size={18} weight="fill" className="mt-0.5 shrink-0" />
      <span className="flex-1">{errorText}</span>
      <button
        type="button"
        aria-label="Ẩn lỗi"
        onClick={() => setErrorText("")}
        className="cursor-pointer rounded-md p-0.5 text-bad/80 hover:text-bad"
      >
        <X size={15} weight="bold" />
      </button>
    </div>
  );

  const staleRootNotice = rootChanged && !busy && (
    <div className="mt-3 flex items-center justify-between gap-3 rounded-xl border border-warn/30 bg-warn/10 px-4 py-2.5 text-[13px] text-foreground">
      <span className="flex items-center gap-2">
        <Info size={16} weight="fill" className="shrink-0 text-warn" />
        Đang hiển thị kết quả của <b className="font-mono-path">{scannedRoot}</b> (đã chọn <b className="font-mono-path">{root}</b>). Nhấn quét lại để cập nhật.
      </span>
    </div>
  );

  return (
    <div className="mx-auto flex max-w-5xl flex-col gap-5 px-5 py-6 sm:px-8 sm:py-7">
      {mode === "deep" ? (
        <section className="panel rounded-2xl p-6">
          <div className="flex flex-wrap items-end justify-between gap-4 sm:gap-6">
            <div className="min-w-0">
              <BigNum
                label={scanMeta && !rootChanged ? `Gợi ý xoá được (${scannedRoot})` : `Ổ ${root || "..."} đã dùng`}
                bytes={scanMeta && !rootChanged ? reclaimableBytes : usedBytes}
              />
              <div className="mt-2.5 text-[13px] text-muted tabular-nums">
                {activeDrive && `Trống ${fmt(activeDrive.free)} / ${fmt(activeDrive.total)}`}
              </div>
            </div>
            <div className="flex flex-col items-end gap-3">
              {fastCheckbox}
              <div className="flex flex-wrap items-center gap-2">
                {drivePicker}
                {scanActionBtn}
              </div>
            </div>
          </div>
          <div className="mt-5 h-2.5 overflow-hidden rounded-full bg-field">
            <div
              className={`h-full rounded-full transition-[width] duration-300 ${lowSpace ? "bg-bad" : "bg-accent"}`}
              style={{ width: `${activeDrive && activeDrive.total ? (usedBytes / activeDrive.total) * 100 : 0}%` }}
            />
          </div>
          {errorBanner}
          {staleRootNotice}
          {statusFooter && <div className="mt-3">{statusFooter}</div>}
        </section>
      ) : (
        <section className="panel flex flex-col items-center gap-4 rounded-2xl px-6 py-7">
          <h1 className="text-center text-[17px] font-semibold">
            {scanMeta ? `Cây thư mục · ${scannedRoot}` : "Chọn ổ để phân tích"}
          </h1>
          <div className="flex w-full max-w-md flex-col items-center gap-3">
            {drivePicker}
            {fastCheckbox}
            {scanActionBtn}
          </div>
          <div className="w-full">
            {errorBanner}
            {staleRootNotice}
            {statusFooter && <div className="mt-2 flex justify-center">{statusFooter}</div>}
          </div>
        </section>
      )}

      {scanMeta &&
        (mode === "deep" ? (
          <DeepView
            groups={groups}
            sel={activeSel}
            put={setRowsSelection}
            onDel={(row) => executeDeletion([row.path], { [row.path]: row.size }, true)}
            onPin={handleTogglePin}
          />
        ) : (
          <TreeView
            view={treeSubView}
            setView={setTreeSubView}
            dir={dirSnap}
            big={bigFiles}
            sel={activeSel}
            put={setRowsSelection}
            onDel={(row) => executeDeletion([row.path], { [row.path]: row.size }, true)}
            onPin={handleTogglePin}
            open={expandedNodes}
            setOpen={setExpandedNodes}
          />
        ))}

      {scanMeta && (
        <div className="sticky bottom-5 z-10">
          <div className="flex flex-wrap items-center gap-3 rounded-xl border border-line bg-surface/95 px-4 py-3 shadow-[var(--shadow-float)] backdrop-blur-md sm:px-5">
            <span className="flex-1 text-[14px] text-muted">
              {topTargets.length ? (
                <>
                  Đã chọn {topTargets.length} mục · <b className="text-foreground tabular-nums">{fmt(selectedTotal)}</b> ·{" "}
                  <span className={permanentDelete ? "font-medium text-bad" : "font-medium text-ok"}>
                    {permanentDelete ? "Xoá vĩnh viễn" : "Chuyển vào Thùng rác"}
                  </span>
                </>
              ) : (
                "Tích vào mục muốn xoá"
              )}
            </span>
            <Button
              variant="ghost"
              disabled={!topTargets.length || !!busy}
              onClick={() => setSelectionByMode((prev) => ({ ...prev, [mode]: {} }))}
            >
              Bỏ chọn
            </Button>
            <Checkbox checked={permanentDelete} onChange={setPermanentDelete} disabled={!!busy}>
              <span className="flex items-center gap-1.5 text-[14px] whitespace-nowrap text-muted">
                Xoá vĩnh viễn
                <Tooltip text="Không vào Thùng rác, không thể khôi phục">
                  <WarningCircle size={16} weight="fill" className={permanentDelete ? "text-bad" : "text-muted"} />
                </Tooltip>
              </span>
            </Checkbox>
            {busy === "delete" ? (
              <Button variant="secondary" icon={<Stop size={16} weight="fill" />} onClick={() => api.disk_cancel().catch(() => {})}>
                Dừng
              </Button>
            ) : (
              <Button
                variant="danger"
                disabled={!topTargets.length || !!busy}
                icon={<Trash size={16} weight="fill" />}
                onClick={() => executeDeletion(topTargets, activeSel)}
              >
                Xoá {topTargets.length ? fmt(selectedTotal) : ""}
              </Button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
