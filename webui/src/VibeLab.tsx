import { useEffect, useState } from "react";
import {
  ArrowsClockwise,
  Check,
  CheckCircle,
  CircleNotch,
  Copy,
  Cube,
  FolderOpen,
  GitBranch,
  LockSimple,
  Package,
  Plus,
  PushPin,
  Trash,
  WarningCircle,
  X,
} from "@phosphor-icons/react";
import { api, errorMessage, fmt, type Tier, type VibeWorkbench, type WorktreeItem } from "./api";
import { confirmAction } from "./ui/confirm";
import Button from "./ui/Button";

type SubTab = "worktrees" | "stores" | "pins";

const TIER_DOT: Record<Tier, string> = { 1: "bg-ok", 2: "bg-warn", 3: "bg-bad" };
const TIER_TXT: Record<Tier, string> = { 1: "text-ok", 2: "text-warn", 3: "text-bad" };

const IGNORE_TEMPLATE = `# TQD-Cleaner ignore patterns (đặt tại gốc dự án)
.venv-offline/
weights/*.gguf
local-sandbox/
`;

export default function VibeLab() {
  const [tab, setTab] = useState<SubTab>("worktrees");
  const [data, setData] = useState<VibeWorkbench | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyKey, setBusyKey] = useState("");
  const [newRoot, setNewRoot] = useState("");
  const [newPin, setNewPin] = useState("");
  const [notice, setNotice] = useState<{ ok: boolean; msg: string } | null>(null);
  const [copiedTpl, setCopiedTpl] = useState(false);

  const load = async (rootsOverride?: string[], force = false) => {
    setLoading(true);
    try {
      const wb = await api.vibe_workbench(rootsOverride, force);
      setData(wb);
    } catch (err) {
      setNotice({ ok: false, msg: errorMessage(err, "Không thể tải Vibecoding Lab.") });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const addRoot = async () => {
    const val = newRoot.trim();
    if (!val || !data) return;
    setBusyKey("roots");
    try {
      const next = await api.vibe_roots([...data.roots, val]);
      setNewRoot("");
      await load(next);
    } catch (err) {
      setNotice({ ok: false, msg: errorMessage(err, "Không thêm được thư mục quét.") });
    } finally {
      setBusyKey("");
    }
  };

  const removeRoot = async (target: string) => {
    if (!data) return;
    const next = data.roots.filter((r) => r !== target);
    setBusyKey("roots");
    try {
      await api.vibe_roots(next);
      await load(next);
    } catch (err) {
      setNotice({ ok: false, msg: errorMessage(err, "Không cập nhật được danh sách thư mục.") });
    } finally {
      setBusyKey("");
    }
  };

  const pruneWt = async (wt: WorktreeItem) => {
    setBusyKey(wt.path);
    try {
      const r = await api.worktree_prune(wt.repo);
      setNotice(r);
      if (r.ok) await load();
    } catch (err) {
      setNotice({ ok: false, msg: errorMessage(err, "Cắt tỉa worktree thất bại.") });
    } finally {
      setBusyKey("");
    }
  };

  const removeWt = async (wt: WorktreeItem) => {
    const ok = await confirmAction({
      title: `Chuyển worktree ${wt.branch} vào Thùng rác?`,
      danger: true,
      ok: "Chuyển vào Thùng rác",
      body: (
        <div className="flex flex-col gap-2 text-[14px]">
          <p className="text-muted">Worktree sạch và không sửa trong {wt.age_days} ngày.</p>
          <div className="font-mono-path break-all rounded-lg bg-field px-3 py-2 text-[13px]">{wt.path}</div>
        </div>
      ),
    });
    if (!ok) return;
    setBusyKey(wt.path);
    try {
      const r = await api.worktree_remove(wt.repo, wt.path, true);
      setNotice(r);
      if (r.ok) await load();
    } catch (err) {
      setNotice({ ok: false, msg: errorMessage(err, "Không gỡ được worktree.") });
    } finally {
      setBusyKey("");
    }
  };

  const pruneStore = async (tool: string) => {
    setBusyKey(`store-${tool}`);
    try {
      const r = await api.store_prune(tool);
      setNotice(r);
      if (r.ok) await load(undefined, true);
    } catch (err) {
      setNotice({ ok: false, msg: errorMessage(err, `Dọn store ${tool} thất bại.`) });
    } finally {
      setBusyKey("");
    }
  };

  const deleteXcode = async (path: string, name: string) => {
    const ok = await confirmAction({
      title: `Chuyển DerivedData "${name}" vào Thùng rác?`,
      danger: true,
      ok: "Chuyển vào Thùng rác",
      body: <div className="font-mono-path break-all rounded-lg bg-field px-3 py-2 text-[13px]">{path}</div>,
    });
    if (!ok) return;
    setBusyKey(path);
    try {
      const r = await api.xcode_delete(path, true);
      setNotice(r);
      if (r.ok) await load();
    } catch (err) {
      setNotice({ ok: false, msg: errorMessage(err, "Không xoá được DerivedData.") });
    } finally {
      setBusyKey("");
    }
  };

  const syncPinsState = (pins: string[]) => {
    setData((d) => {
      if (!d) return d;
      const pinSet = new Set(pins);
      return {
        ...d,
        pins,
        xcode: d.xcode.map((x) => ({ ...x, pinned: pinSet.has(x.path) })),
      };
    });
  };

  const togglePin = async (path: string, pinned: boolean) => {
    setBusyKey(`pin-${path}`);
    try {
      const pins = pinned ? await api.pin_remove(path) : await api.pin_add(path);
      syncPinsState(pins);
    } catch (err) {
      setNotice({ ok: false, msg: errorMessage(err, "Không cập nhật được trạng thái ghim.") });
    } finally {
      setBusyKey("");
    }
  };

  const addPinManual = async () => {
    const val = newPin.trim();
    if (!val) return;
    setBusyKey("add-pin");
    try {
      const pins = await api.pin_add(val);
      setNewPin("");
      setNotice({ ok: true, msg: `Đã ghim bảo vệ ${val}.` });
      syncPinsState(pins);
    } catch (err) {
      setNotice({ ok: false, msg: errorMessage(err, "Không thêm được đường dẫn ghim.") });
    } finally {
      setBusyKey("");
    }
  };

  const copyTemplate = async () => {
    try {
      await navigator.clipboard.writeText(IGNORE_TEMPLATE);
      setCopiedTpl(true);
      setTimeout(() => setCopiedTpl(false), 1800);
    } catch {
      setNotice({ ok: false, msg: "Không thể sao chép mẫu .tqdcleanerignore." });
    }
  };

  const wts = data?.worktrees ?? [];
  const prunableCount = wts.filter((w) => w.state === "prunable").length;
  const cleanStaleCount = wts.filter((w) => w.state === "clean_stale").length;
  const lockedCount = wts.filter((w) => w.state === "dirty" || w.state === "active").length;

  return (
    <div className="mx-auto flex max-w-5xl flex-col gap-5 px-5 py-6 sm:px-8 sm:py-7">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-[17px] font-semibold tracking-[-0.01em]">Vibecoding Lab</h1>
          <p className="mt-0.5 text-[13px] text-muted">
            Quản lý Git worktree, store hardlink, Xcode DerivedData theo dự án và danh sách ghim bảo vệ.
          </p>
        </div>
        <Button variant="secondary" loading={loading} icon={<ArrowsClockwise size={16} weight="bold" />} onClick={() => load(undefined, true)}>
          Quét lại Lab
        </Button>
      </div>

      {notice && (
        <div
          className={`flex items-start gap-2.5 rounded-xl border px-4 py-3 text-[14px] ${
            notice.ok ? "border-ok/30 bg-ok/10 text-ok" : "border-bad/30 bg-bad/10 text-bad"
          }`}
        >
          {notice.ok ? <CheckCircle size={18} weight="fill" className="mt-0.5 shrink-0" /> : <WarningCircle size={18} weight="fill" className="mt-0.5 shrink-0" />}
          <span className="flex-1 text-foreground">{notice.msg}</span>
          <button type="button" aria-label="Đóng thông báo" onClick={() => setNotice(null)} className="cursor-pointer p-0.5 text-muted hover:text-foreground">
            <X size={15} weight="bold" />
          </button>
        </div>
      )}

      <div role="tablist" aria-label="Công cụ Vibecoding Lab" className="inline-flex w-fit max-w-full flex-wrap rounded-xl border border-line bg-field p-1">
        {([
          ["worktrees", `Git Worktrees (${wts.length})`],
          ["stores", `Store & Môi trường (${(data?.stores.length ?? 0) + (data?.xcode.length ?? 0)})`],
          ["pins", `Ghim & Loại trừ (${data?.pins.length ?? 0})`],
        ] as const).map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={tab === id}
            onClick={() => setTab(id)}
            className={`cursor-pointer rounded-lg px-3.5 py-1.5 text-[14px] font-medium transition-[background-color,color] duration-150 ${
              tab === id ? "bg-surface text-foreground shadow-sm" : "text-muted hover:text-foreground"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {loading && !data ? (
        <div className="panel flex items-center justify-center gap-3 rounded-2xl py-14 text-[14px] text-muted">
          <CircleNotch size={20} className="animate-spin text-accent" />
          <span>Đang kiểm tra worktree, store và DerivedData...</span>
        </div>
      ) : (
        data &&
        tab === "worktrees" && (
          <div className="flex flex-col gap-4">
            <section className="panel rounded-2xl p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="text-[15px] font-semibold">Thư mục gốc dự án đang theo dõi</h2>
                <div className="flex w-full gap-2 sm:w-auto">
                  <input
                    value={newRoot}
                    onChange={(e) => setNewRoot(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && addRoot()}
                    placeholder="Thêm thư mục dự án (VD: ~/Code)"
                    className="h-9 flex-1 rounded-lg border border-line bg-field px-3 text-[13px] text-foreground outline-none focus:border-accent sm:w-80"
                  />
                  <Button variant="secondary" loading={busyKey === "roots"} icon={<Plus size={15} weight="bold" />} onClick={addRoot}>
                    Thêm
                  </Button>
                </div>
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                {data.roots.length ? (
                  data.roots.map((r) => (
                    <button
                      key={r}
                      type="button"
                      onClick={() => removeRoot(r)}
                      title={`Bỏ theo dõi ${r}`}
                      className="font-mono-path inline-flex cursor-pointer items-center gap-2 rounded-lg border border-line bg-field px-2.5 py-1 text-[13px] text-foreground hover:border-bad/50 hover:text-bad"
                    >
                      <span>{r}</span>
                      <X size={12} weight="bold" />
                    </button>
                  ))
                ) : (
                  <span className="text-[13px] text-muted">Chưa chọn thư mục gốc nào.</span>
                )}
              </div>

              <div className="mt-5 grid grid-cols-1 divide-y divide-line border-t border-line pt-4 sm:grid-cols-3 sm:divide-x sm:divide-y-0">
                <div className="py-2 sm:pr-4">
                  <div className="text-[13px] text-muted">Prunable (Tier 1)</div>
                  <div className="mt-0.5 text-[17px] font-semibold tabular-nums text-ok">{prunableCount}</div>
                </div>
                <div className="py-2 sm:px-4">
                  <div className="text-[13px] text-muted">Sạch cũ &ge; 14 ngày (Tier 2)</div>
                  <div className="mt-0.5 text-[17px] font-semibold tabular-nums text-warn">{cleanStaleCount}</div>
                </div>
                <div className="py-2 sm:pl-4">
                  <div className="text-[13px] text-muted">Khoá bảo vệ / Đang dùng (Tier 3)</div>
                  <div className="mt-0.5 text-[17px] font-semibold tabular-nums text-foreground">{lockedCount}</div>
                </div>
              </div>
            </section>

            <section className="panel divide-y divide-line/60 overflow-hidden rounded-2xl">
              {!wts.length ? (
                <div className="px-5 py-8 text-center text-[14px] text-muted">Không phát hiện Git worktree phụ nào trong các thư mục gốc.</div>
              ) : (
                wts.map((wt) => (
                  <div key={`${wt.repo}-${wt.path}`} className="flex flex-wrap items-center gap-3 px-4 py-3.5 hover:bg-field/40">
                    <GitBranch size={18} weight="bold" className="shrink-0 text-accent" />
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2 text-[14px] font-medium">
                        <span>{wt.repo_name}</span>
                        <span className="font-mono-path text-[13px] text-accent">{wt.branch}</span>
                        <span className="inline-flex items-center gap-1.5 text-[13px] tabular-nums">
                          <span className={`size-1.5 rounded-full ${TIER_DOT[wt.tier]}`} />
                          <span className={TIER_TXT[wt.tier]}>T{wt.tier}</span>
                        </span>
                      </div>
                      <div className="font-mono-path mt-0.5 truncate text-[13px] text-muted" title={wt.path}>
                        {wt.path}
                      </div>
                      <div className="mt-0.5 text-[13px] text-muted">{wt.reason}</div>
                    </div>
                    <div className="flex shrink-0 items-center gap-2">
                      <span className="w-20 text-right text-[14px] font-medium tabular-nums">
                        {wt.size > 0 ? fmt(wt.size) : "-"}
                      </span>
                      {wt.state === "prunable" ? (
                        <Button variant="secondary" loading={busyKey === wt.path} onClick={() => pruneWt(wt)}>
                          Cắt tỉa
                        </Button>
                      ) : wt.can_remove ? (
                        <Button variant="danger" loading={busyKey === wt.path} icon={<Trash size={15} weight="fill" />} onClick={() => removeWt(wt)}>
                          Gỡ
                        </Button>
                      ) : (
                        <span title="Khoá cứng: còn thay đổi, chưa đẩy lên hoặc mới dùng" className="flex size-9 items-center justify-center text-muted">
                          <LockSimple size={17} weight="fill" />
                        </span>
                      )}
                      {wt.state !== "prunable" && (
                        <button
                          type="button"
                          title="Mở thư mục"
                          onClick={() => api.open_path(wt.path, false).catch(() => {})}
                          className="flex size-9 cursor-pointer items-center justify-center rounded-lg text-muted hover:bg-field hover:text-foreground"
                        >
                          <FolderOpen size={17} weight="fill" />
                        </button>
                      )}
                    </div>
                  </div>
                ))
              )}
            </section>
          </div>
        )
      )}

      {data && tab === "stores" && (
        <div className="flex flex-col gap-4">
          <section className="panel rounded-2xl p-5">
            <h2 className="text-[15px] font-semibold">Kho gói dùng chung &amp; Hardlink</h2>
            <p className="mt-1 text-[13px] text-muted">
              Đo dung lượng vật lý thực tế (đã khử hardlink trùng inode) để tránh cộng khống.
            </p>
            <div className="mt-4 divide-y divide-line/60 border-t border-line">
              {!data.stores.length ? (
                <div className="py-5 text-[14px] text-muted">Chưa thấy kho store của pnpm, uv hoặc bun.</div>
              ) : (
                data.stores.map((s) => (
                  <div key={s.tool} className="flex flex-wrap items-center gap-3 py-3">
                    <Package size={18} weight="fill" className="shrink-0 text-accent" />
                    <div className="min-w-0 flex-1">
                      <div className="text-[14px] font-semibold uppercase">{s.tool}</div>
                      <div className="font-mono-path truncate text-[13px] text-muted" title={s.path}>
                        {s.path}
                      </div>
                      <div className="text-[13px] text-muted tabular-nums">
                        Thực tế trên ổ: <b className="text-foreground">{fmt(s.physical_bytes)}</b> · logic: {fmt(s.logical_bytes)}
                      </div>
                    </div>
                    {s.can_prune ? (
                      <Button variant="secondary" loading={busyKey === `store-${s.tool}`} onClick={() => pruneStore(s.tool)}>
                        Dọn an toàn ({s.cmd})
                      </Button>
                    ) : (
                      <span className="text-[13px] text-muted">{s.cmd}</span>
                    )}
                  </div>
                ))
              )}
            </div>
          </section>

          {data.xcode.length > 0 && (
            <section className="panel rounded-2xl p-5">
              <h2 className="text-[15px] font-semibold">Xcode DerivedData theo từng dự án</h2>
              <div className="mt-3 divide-y divide-line/60 border-t border-line">
                {data.xcode.map((x) => (
                  <div key={x.path} className="flex flex-wrap items-center gap-3 py-3">
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2 text-[14px] font-medium">
                        <span className={`size-1.5 rounded-full ${TIER_DOT[x.tier]}`} />
                        <span className="truncate">{x.name}</span>
                        <span className="text-[13px] text-muted tabular-nums">
                          {x.missing_workspace ? "Workspace đã xoá" : `${x.age_days} ngày`}
                        </span>
                      </div>
                      {x.workspace && (
                        <div className="font-mono-path truncate text-[13px] text-muted" title={x.workspace}>
                          {x.workspace}
                        </div>
                      )}
                    </div>
                    <span className="w-20 text-right text-[14px] font-medium tabular-nums">{fmt(x.size)}</span>
                    <button
                      type="button"
                      title={x.pinned ? "Bỏ ghim" : "Ghim giữ lại"}
                      disabled={busyKey === `pin-${x.path}`}
                      onClick={() => togglePin(x.path, x.pinned)}
                      className={`flex size-8 cursor-pointer items-center justify-center rounded-lg ${
                        x.pinned ? "bg-accent/15 text-accent" : "text-muted hover:bg-field hover:text-foreground"
                      }`}
                    >
                      <PushPin size={16} weight={x.pinned ? "fill" : "regular"} />
                    </button>
                    <Button
                      variant="secondary"
                      disabled={x.pinned}
                      loading={busyKey === x.path}
                      icon={<Trash size={15} weight="fill" />}
                      onClick={() => deleteXcode(x.path, x.name)}
                    >
                      Xoá
                    </Button>
                  </div>
                ))}
              </div>
            </section>
          )}

          <section className="panel rounded-2xl p-5">
            <div className="flex items-center gap-2">
              <Cube size={18} weight="fill" className="text-accent" />
              <h2 className="text-[15px] font-semibold">Docker Compose &amp; Named Volumes</h2>
            </div>
            {!data.docker.available ? (
              <p className="mt-2 text-[13px] text-muted">Docker daemon chưa chạy hoặc chưa cài đặt trên máy.</p>
            ) : (
              <div className="mt-3 flex flex-col gap-3 text-[13px]">
                <div>
                  <div className="font-medium text-foreground">
                    Container Compose đã dừng mất thư mục gốc ({data.docker.containers.length})
                  </div>
                  {data.docker.containers.length ? (
                    <ul className="mt-1.5 divide-y divide-line/60 border-t border-line">
                      {data.docker.containers.map((c) => (
                        <li key={c.id} className="flex items-center justify-between gap-3 py-2">
                          <span className="truncate font-medium">{c.name} ({c.image})</span>
                          <span className="font-mono-path truncate text-muted">{c.working_dir}</span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="mt-1 text-muted">Không có container Compose mồ côi.</p>
                  )}
                </div>
                <div className="border-t border-line pt-3">
                  <div className="font-medium text-foreground">
                    Volume đặt tên · Tier 3 chỉ xem ({data.docker.volumes.length})
                  </div>
                  <p className="mt-0.5 text-muted">
                    Các volume có tên thường chứa dữ liệu DB nên TQD-Cleaner không bao giờ tự xoá.
                  </p>
                </div>
              </div>
            )}
          </section>
        </div>
      )}

      {data && tab === "pins" && (
        <div className="flex flex-col gap-4">
          <section className="panel rounded-2xl p-5">
            <h2 className="text-[15px] font-semibold">Danh sách đường dẫn đã ghim (Pin)</h2>
            <p className="mt-1 text-[13px] text-muted">
              Mọi tệp hoặc thư mục nằm trong danh sách này sẽ bị khoá khỏi cả Dọn nhanh, Dọn chuyên sâu và Worktree.
            </p>
            <div className="mt-4 flex gap-2">
              <input
                value={newPin}
                onChange={(e) => setNewPin(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && addPinManual()}
                placeholder="Nhập đường dẫn tuyệt đối cần ghim giữ..."
                className="h-9 flex-1 rounded-lg border border-line bg-field px-3 text-[13px] text-foreground outline-none focus:border-accent"
              />
              <Button loading={busyKey === "add-pin"} icon={<PushPin size={15} weight="fill" />} onClick={addPinManual}>
                Ghim giữ lại
              </Button>
            </div>
            <div className="mt-4 divide-y divide-line/60 border-t border-line">
              {!data.pins.length ? (
                <div className="py-6 text-center text-[14px] text-muted">Chưa ghim đường dẫn nào.</div>
              ) : (
                data.pins.map((p) => (
                  <div key={p} className="flex items-center gap-3 py-2.5">
                    <PushPin size={16} weight="fill" className="shrink-0 text-accent" />
                    <span className="font-mono-path min-w-0 flex-1 truncate text-[13px]" title={p}>
                      {p}
                    </span>
                    <button
                      type="button"
                      title="Mở vị trí"
                      onClick={() => api.open_path(p, false).catch(() => {})}
                      className="flex size-8 cursor-pointer items-center justify-center rounded-lg text-muted hover:bg-field hover:text-foreground"
                    >
                      <FolderOpen size={16} weight="fill" />
                    </button>
                    <Button variant="ghost" loading={busyKey === `pin-${p}`} onClick={() => togglePin(p, true)}>
                      Bỏ ghim
                    </Button>
                  </div>
                ))
              )}
            </div>
          </section>

          <section className="panel rounded-2xl p-5">
            <div className="flex items-center justify-between gap-3">
              <div>
                <h2 className="text-[15px] font-semibold">Quy tắc theo từng repo (.tqdcleanerignore)</h2>
                <p className="mt-0.5 text-[13px] text-muted">
                  Tạo tệp <span className="font-mono-path text-foreground">.tqdcleanerignore</span> ở thư mục gốc repo để giữ lại venv hoặc model riêng.
                </p>
              </div>
              <Button variant="secondary" icon={copiedTpl ? <Check size={15} weight="bold" /> : <Copy size={15} />} onClick={copyTemplate}>
                {copiedTpl ? "Đã chép" : "Sao chép mẫu"}
              </Button>
            </div>
            <pre className="font-mono-path mt-3 overflow-x-auto rounded-xl border border-line bg-field p-3.5 text-[13px] text-foreground">
              {IGNORE_TEMPLATE}
            </pre>
          </section>
        </div>
      )}
    </div>
  );
}
