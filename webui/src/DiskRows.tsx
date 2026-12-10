import { useEffect, useMemo, useState, type Dispatch, type ReactNode, type SetStateAction } from "react";
import { CaretRight, File, Folder, FolderOpen, LockSimple, MagnifyingGlass, PushPin, Trash, WarningCircle, X } from "@phosphor-icons/react";
import { api, errorMessage, fmt, type Dir, type Group, type Row, type Sel, type Tier } from "./api";
import Checkbox from "./ui/Checkbox";
import GroupCard from "./ui/GroupCard";
import Tooltip from "./ui/Tooltip";

type SelectRowsHandler = (rows: Row[], checked: boolean) => void;
type DeleteRowHandler = (row: Row) => void;
type PinRowHandler = (row: Row) => void;

const TIER_DOT_STYLE: Record<Tier, string> = { 1: "bg-ok", 2: "bg-warn", 3: "bg-bad" };
const TIER_TEXT_STYLE: Record<Tier, string> = { 1: "text-ok", 2: "text-warn", 3: "text-bad" };

function EntryRow({
  entry,
  baselineSize,
  sel,
  onSelectRows,
  onDeleteRow,
  onTogglePin,
  depth,
  isExpanded,
  onExpandToggle,
  showProtectionLock,
}: {
  entry: Row;
  baselineSize: number;
  sel: Sel;
  onSelectRows: SelectRowsHandler;
  onDeleteRow: DeleteRowHandler;
  onTogglePin?: PinRowHandler;
  depth?: number;
  isExpanded?: boolean;
  onExpandToggle?: () => void;
  showProtectionLock?: boolean;
}) {
  const isPinned = !!entry.pinned;
  const isTreeMode = depth !== undefined;
  const ratioPct = baselineSize > 0 ? Math.min(100, (entry.size / baselineSize) * 100) : 0;
  const canDelete = !!entry.deletable && !isPinned;

  let noteLabel = "";
  if (isPinned) {
    noteLabel = "Đã ghim giữ lại · bỏ ghim để xoá";
  } else if (entry.note) {
    noteLabel = entry.deletable || !entry.path ? entry.note : `Chỉ gợi ý: ${entry.note}`;
  }

  return (
    <div
      onClick={onExpandToggle}
      style={depth ? { paddingLeft: 12 + depth * 20 } : undefined}
      className={`flex items-center gap-3 rounded-lg px-3 text-[14px] transition-[background-color] duration-150 ${
        isTreeMode ? "py-1.5" : "py-2"
      } hover:bg-field/60 ${onExpandToggle ? "cursor-pointer" : ""}`}
    >
      {isTreeMode && (
        <span className="-mr-1.5 flex w-4 shrink-0 justify-center text-muted">
          {onExpandToggle && (
            <CaretRight size={13} weight="bold" className={`transition-transform duration-150 ${isExpanded ? "rotate-90" : ""}`} />
          )}
        </span>
      )}

      {canDelete ? (
        <Checkbox checked={entry.path in sel} onChange={(checked) => onSelectRows([entry], checked)} />
      ) : (showProtectionLock || isPinned) && entry.path ? (
        <span className="flex w-[18px] shrink-0 justify-center text-muted">
          <Tooltip text={isPinned ? "Đã ghim giữ lại" : "Thư mục quan trọng, TQD-Cleaner không cho xoá"}>
            {isPinned ? <PushPin size={15} weight="fill" className="text-accent" /> : <LockSimple size={15} weight="fill" />}
          </Tooltip>
        </span>
      ) : (
        <span className="w-[18px] shrink-0" />
      )}

      {isTreeMode &&
        (entry.kids || !entry.path ? (
          <Folder size={18} weight="fill" className={`shrink-0 ${entry.path ? "text-accent" : "text-muted/50"}`} />
        ) : (
          <File size={18} weight="fill" className="shrink-0 text-muted" />
        ))}

      <div className="min-w-0 flex-1">
        <div className={`truncate ${entry.path ? "text-foreground" : "text-muted"}`} title={entry.path}>
          {entry.name}
        </div>
        {noteLabel && (
          <div className={`truncate text-[13px] ${isPinned ? "text-accent" : canDelete ? "text-warn" : "text-muted"}`}>
            {noteLabel}
          </div>
        )}
      </div>

      {entry.tier && !isTreeMode && (
        <span className="hidden w-10 shrink-0 items-center gap-1.5 text-[13px] tabular-nums sm:inline-flex">
          <span className={`size-1.5 rounded-full ${TIER_DOT_STYLE[entry.tier]}`} />
          <span className={TIER_TEXT_STYLE[entry.tier]}>T{entry.tier}</span>
        </span>
      )}

      <div className="hidden h-1.5 w-20 shrink-0 overflow-hidden rounded-full bg-field sm:block">
        <div className="h-full rounded-full bg-accent/80" style={{ width: `${ratioPct}%` }} />
      </div>

      <span className="w-20 shrink-0 text-right font-medium tabular-nums">{fmt(entry.size)}</span>

      {isTreeMode && (
        <span className="w-12 shrink-0 text-right text-[13px] text-muted tabular-nums">
          {ratioPct < 10 ? ratioPct.toFixed(1) : Math.round(ratioPct)}%
        </span>
      )}

      {entry.path && onTogglePin ? (
        <button
          type="button"
          title={isPinned ? "Bỏ ghim" : "Ghim giữ lại"}
          onClick={(evt) => {
            evt.stopPropagation();
            onTogglePin(entry);
          }}
          className={`flex size-8 shrink-0 cursor-pointer items-center justify-center rounded-lg transition-[background-color,color] duration-150 ${
            isPinned ? "bg-accent/15 text-accent" : "text-muted hover:bg-field-hi hover:text-foreground"
          }`}
        >
          <PushPin size={16} weight={isPinned ? "fill" : "regular"} />
        </button>
      ) : (
        <span className="w-8 shrink-0" />
      )}

      {entry.path ? (
        <button
          type="button"
          title="Mở"
          onClick={(evt) => {
            evt.stopPropagation();
            api.open_path(entry.path, !entry.kids).catch(() => {});
          }}
          className="flex size-8 shrink-0 cursor-pointer items-center justify-center rounded-lg text-muted transition-[background-color,color] duration-150 hover:bg-field-hi hover:text-foreground"
        >
          <FolderOpen size={17} weight="fill" />
        </button>
      ) : (
        <span className="w-8 shrink-0" />
      )}

      {entry.path && canDelete ? (
        <button
          type="button"
          title="Xoá"
          onClick={(evt) => {
            evt.stopPropagation();
            onDeleteRow(entry);
          }}
          className="flex size-8 shrink-0 cursor-pointer items-center justify-center rounded-lg text-muted transition-[background-color,color] duration-150 hover:bg-bad/15 hover:text-bad"
        >
          <Trash size={17} weight="fill" />
        </button>
      ) : (
        <span className="w-8 shrink-0" />
      )}
    </div>
  );
}

export function DeepView({
  groups,
  sel,
  put,
  onDel,
  onPin,
}: {
  groups: Group[];
  sel: Sel;
  put: SelectRowsHandler;
  onDel: DeleteRowHandler;
  onPin: PinRowHandler;
}) {
  const [selectedGroup, setSelectedGroup] = useState("all");
  const [searchTerm, setSearchTerm] = useState("");

  useEffect(() => {
    if (selectedGroup !== "all" && !groups.some((g) => g.group === selectedGroup)) {
      setSelectedGroup("all");
    }
  }, [groups, selectedGroup]);

  const matchingGroups = useMemo(() => {
    const q = searchTerm.trim().toLowerCase();
    return groups
      .filter((g) => selectedGroup === "all" || g.group === selectedGroup)
      .map((g) => {
        if (!q) return g;
        const rows = g.rows.filter(
          (r) => r.name.toLowerCase().includes(q) || r.path.toLowerCase().includes(q) || (r.note ?? "").toLowerCase().includes(q),
        );
        return {
          ...g,
          rows,
          total: rows.reduce((sum, r) => sum + r.size, 0),
          can: rows.filter((r) => r.deletable && !r.pinned).reduce((sum, r) => sum + r.size, 0),
        };
      })
      .filter((g) => g.rows.length > 0);
  }, [groups, selectedGroup, searchTerm]);

  if (!groups.length) {
    return <div className="panel rounded-xl px-5 py-4 text-[14px] text-muted">Không còn gì để gợi ý.</div>;
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="panel flex flex-wrap items-center gap-3 rounded-xl p-3">
        <select
          aria-label="Lọc nhóm thư mục"
          value={selectedGroup}
          onChange={(e) => setSelectedGroup(e.target.value)}
          className="h-9 rounded-lg border border-line bg-field px-3 text-[13px] font-medium text-foreground outline-none focus:border-accent"
        >
          <option value="all">Tất cả nhóm ({groups.length})</option>
          {groups.map((g) => (
            <option key={g.group} value={g.group}>
              {g.group} ({g.rows.length})
            </option>
          ))}
        </select>

        <div className="relative min-w-52 flex-1">
          <MagnifyingGlass size={15} className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-muted" />
          <input
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            placeholder="Tìm theo đường dẫn, tên thư mục hoặc ghi chú..."
            className="h-9 w-full rounded-lg border border-line bg-field pr-8 pl-9 text-[13px] text-foreground outline-none transition-[border-color] duration-150 focus:border-accent"
          />
          {searchTerm && (
            <button
              type="button"
              aria-label="Xoá tìm kiếm"
              onClick={() => setSearchTerm("")}
              className="absolute top-1/2 right-2.5 -translate-y-1/2 cursor-pointer text-muted hover:text-foreground"
            >
              <X size={14} weight="bold" />
            </button>
          )}
        </div>
      </div>

      {!matchingGroups.length ? (
        <div className="panel rounded-xl px-5 py-6 text-center text-[14px] text-muted">
          Không có mục nào khớp bộ lọc đường dẫn.
        </div>
      ) : (
        matchingGroups.map((g, index) => {
          const deletableRows = g.rows.filter((r) => r.deletable && !r.pinned);
          const selectedRows = deletableRows.filter((r) => r.path in sel);
          const selectedBytes = selectedRows.reduce((sum, r) => sum + r.size, 0);
          return (
            <GroupCard
              key={g.group}
              group={g.group}
              index={index}
              defaultOpen={index === 0}
              check={
                deletableRows.length
                  ? {
                      checked: selectedRows.length === deletableRows.length,
                      mixed: selectedRows.length > 0 && selectedRows.length < deletableRows.length,
                      onChange: (checked) => put(deletableRows, checked),
                    }
                  : undefined
              }
              right={
                selectedBytes > 0 ? (
                  <>
                    <span className="font-semibold text-foreground">{fmt(selectedBytes)}</span>
                    <span className="text-[13px] text-muted">/ {fmt(g.total)}</span>
                  </>
                ) : (
                  <span className="text-muted">{fmt(g.total)}</span>
                )
              }
            >
              {g.rows.map((entry) => (
                <EntryRow
                  key={entry.path}
                  entry={entry}
                  baselineSize={g.rows[0]?.size ?? 0}
                  sel={sel}
                  onSelectRows={put}
                  onDeleteRow={onDel}
                  onTogglePin={onPin}
                />
              ))}
            </GroupCard>
          );
        })
      )}
    </div>
  );
}

export function TreeView({
  view,
  setView,
  dir,
  big,
  sel,
  put,
  onDel,
  onPin,
  open,
  setOpen,
}: {
  view: "dir" | "big";
  setView: (v: "dir" | "big") => void;
  dir: Dir | null;
  big: Row[];
  sel: Sel;
  put: SelectRowsHandler;
  onDel: DeleteRowHandler;
  onPin: PinRowHandler;
  open: Record<string, Row[]>;
  setOpen: Dispatch<SetStateAction<Record<string, Row[]>>>;
}) {
  const [loadError, setLoadError] = useState("");
  const [filterText, setFilterText] = useState("");

  const fetchBranch = (folderPath: string) => {
    setLoadError("");
    api
      .disk_dir(folderPath)
      .then((res) => {
        setOpen((prev) => {
          if (!(folderPath in prev)) return prev;
          const next = { ...prev };
          if (res.path === folderPath) next[folderPath] = res.rows;
          else delete next[folderPath];
          return next;
        });
      })
      .catch((err) => {
        setLoadError(errorMessage(err, `Không đọc được thư mục ${folderPath}.`));
      });
  };

  useEffect(() => {
    Object.keys(open).forEach(fetchBranch);
  }, [dir]);

  const toggleBranch = (folderPath: string) => {
    if (folderPath in open) {
      setOpen((prev) => {
        const next = { ...prev };
        delete next[folderPath];
        return next;
      });
      return;
    }
    setOpen((prev) => ({ ...prev, [folderPath]: [] }));
    fetchBranch(folderPath);
  };

  const q = filterText.trim().toLowerCase();
  const visibleDirRows = useMemo(() => {
    const base = dir?.rows ?? [];
    if (!q || view !== "dir") return base;
    return base.filter((r) => r.name.toLowerCase().includes(q) || r.path.toLowerCase().includes(q));
  }, [dir, q, view]);

  const visibleBigRows = useMemo(() => {
    if (!q || view !== "big") return big;
    return big.filter((r) => r.name.toLowerCase().includes(q) || r.path.toLowerCase().includes(q));
  }, [big, q, view]);

  const renderTreeRows = (rows: Row[], parentSize: number, depth: number, parentKey: string): ReactNode[] =>
    rows.flatMap((entry, idx) => {
      const children = entry.kids && open[entry.path] ? renderTreeRows(open[entry.path], entry.size, depth + 1, entry.path) : [];
      return [
        <EntryRow
          key={entry.path || `${parentKey}|${idx}`}
          entry={entry}
          baselineSize={parentSize}
          sel={sel}
          onSelectRows={put}
          onDeleteRow={onDel}
          onTogglePin={onPin}
          showProtectionLock
          depth={depth}
          isExpanded={entry.path in open}
          onExpandToggle={entry.kids ? () => toggleBranch(entry.path) : undefined}
        />,
        ...children,
      ];
    });

  const displayedRows =
    view === "dir"
      ? renderTreeRows(visibleDirRows, dir?.total ?? 0, 0, "")
      : visibleBigRows.map((entry, idx) => (
          <EntryRow
            key={entry.path || idx}
            entry={entry}
            baselineSize={visibleBigRows[0]?.size ?? 0}
            sel={sel}
            onSelectRows={put}
            onDeleteRow={onDel}
            onTogglePin={onPin}
            showProtectionLock
          />
        ));

  return (
    <div className="panel rise flex flex-col rounded-xl" key={view}>
      <div className="flex flex-wrap items-center gap-3 border-b border-line px-4 py-3">
        <span className="min-w-0 flex-1 truncate text-[14px] text-muted" title={dir?.path}>
          {view === "dir" && dir ? (
            <>
              <span className="font-mono-path text-[13px] text-foreground">{dir.name}</span> ·{" "}
              <b className="font-semibold text-foreground tabular-nums">{fmt(dir.total)}</b>
            </>
          ) : (
            <>File lớn nhất ({visibleBigRows.length})</>
          )}
        </span>

        <div className="relative w-full sm:w-56">
          <MagnifyingGlass size={14} className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-muted" />
          <input
            value={filterText}
            onChange={(e) => setFilterText(e.target.value)}
            placeholder="Lọc tên / đường dẫn..."
            className="h-8 w-full rounded-lg border border-line bg-field pr-7 pl-8 text-[13px] text-foreground outline-none focus:border-accent"
          />
          {filterText && (
            <button
              type="button"
              aria-label="Xoá lọc"
              onClick={() => setFilterText("")}
              className="absolute top-1/2 right-2 -translate-y-1/2 cursor-pointer text-muted hover:text-foreground"
            >
              <X size={13} weight="bold" />
            </button>
          )}
        </div>

        <div role="tablist" aria-label="Chế độ xem cây thư mục" className="inline-flex rounded-xl border border-line bg-field p-1">
          {([
            ["dir", "Thư mục"],
            ["big", "File lớn nhất"],
          ] as const).map(([tabId, label]) => (
            <button
              key={tabId}
              type="button"
              role="tab"
              aria-selected={view === tabId}
              onClick={() => setView(tabId)}
              className={`h-7 cursor-pointer rounded-lg px-3 text-[13px] font-medium transition-[background-color,color] duration-150 ${
                view === tabId ? "bg-surface text-foreground shadow-sm" : "text-muted hover:text-foreground"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {loadError && (
        <div className="mx-3 mt-3 flex items-center gap-2 rounded-xl border border-bad/30 bg-bad/10 px-3 py-2 text-[13px] text-bad">
          <WarningCircle size={15} weight="fill" className="shrink-0" />
          {loadError}
        </div>
      )}

      <div className="flex flex-col divide-y divide-line/40 p-1.5">
        {view === "dir" && displayedRows.length > 0 && (
          <div className="flex items-center gap-3 px-3 pt-1 pb-2 text-[13px] text-muted">
            <span className="flex-1 pl-[84px]">Tên</span>
            <span className="hidden w-20 shrink-0 sm:block" />
            <span className="w-20 shrink-0 text-right">Dung lượng</span>
            <span className="w-12 shrink-0 text-right">% cha</span>
            <span className="w-[116px] shrink-0" />
          </div>
        )}
        {displayedRows}
        {!displayedRows.length && <div className="px-4 py-4 text-[14px] text-muted">Trống.</div>}
      </div>
    </div>
  );
}
