import { useEffect, useState } from "react";
import { ArrowSquareOut, Info, ShieldCheck, X } from "@phosphor-icons/react";
import { api, errorMessage, type AppInfo } from "./api";
import Button from "./ui/Button";
import Modal from "./ui/Modal";

const FALLBACK_INFO: AppInfo = {
  name: "TQD-Cleaner",
  version: "1.1.0",
  os: typeof navigator !== "undefined" ? navigator.platform : "",
  license: "MIT",
  repo_url: "https://github.com/abm-dungtq/tqd-cleaner",
  author: {
    name: "DũngTQ",
    phone: "0976202028",
    website: "Tqd.me",
    url: "https://tqd.me",
  },
};

export default function About({ compact = false }: { compact?: boolean }) {
  const [open, setOpen] = useState(false);
  const [info, setInfo] = useState<AppInfo>(FALLBACK_INFO);
  const [licErr, setLicErr] = useState("");
  const [licMsg, setLicMsg] = useState("");
  const [licText, setLicText] = useState("");
  const [opening, setOpening] = useState(false);

  useEffect(() => {
    if (!open) return;
    let alive = true;
    api
      .app_info()
      .then((res) => {
        if (alive && res && res.name) setInfo(res);
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [open]);

  const viewLicense = async () => {
    if (licText) {
      setLicText("");
      return;
    }
    setLicErr("");
    setLicMsg("");
    setOpening(true);
    try {
      const txt = await api.open_license();
      if (typeof txt === "string" && txt.trim()) {
        setLicText(txt);
      } else {
        setLicMsg("Đã gửi yêu cầu mở tệp LICENSE.");
      }
    } catch (err) {
      setLicErr(errorMessage(err, "Không thể mở tệp LICENSE."));
    } finally {
      setOpening(false);
    }
  };

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        title="Giới thiệu & Giấy phép"
        className={`flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2 text-left text-[14px] font-medium text-muted transition-[background-color,color] duration-150 hover:bg-field hover:text-foreground ${
          compact ? "justify-center px-2" : ""
        }`}
      >
        <Info size={19} weight="fill" className="shrink-0 text-accent" />
        {!compact && <span className="truncate">Giới thiệu &amp; Giấy phép</span>}
      </button>

      {open && (
        <Modal wide onClose={() => setOpen(false)}>
          <div className="flex items-start justify-between gap-4">
            <div className="flex items-center gap-3">
              <img src="./logo.png" alt="TQD-Cleaner logo" className="size-12 shrink-0 rounded-xl shadow-sm" />
              <div>
                <h2 className="text-[17px] font-semibold tracking-tight">{info.name}</h2>
                <div className="mt-0.5 text-[13px] text-muted">
                  Phiên bản {info.version}
                  {info.os ? ` · ${info.os}` : ""}
                  {` · Giấy phép ${info.license || "MIT"}`}
                </div>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setOpen(false)}
              aria-label="Đóng"
              className="flex size-8 cursor-pointer items-center justify-center rounded-lg text-muted hover:bg-field hover:text-foreground"
            >
              <X size={18} weight="bold" />
            </button>
          </div>

          <div className="mt-5 flex flex-col gap-4 divide-y divide-line text-[14px] leading-relaxed">
            <div className="pt-1">
              <div className="font-semibold text-foreground">Giấy phép &amp; Nguồn mở (MIT)</div>
              <p className="mt-1.5 text-muted">
                <b className="text-foreground">TQD-Cleaner</b> là công cụ mã nguồn mở độc lập phát hành theo giấy phép{" "}
                <b className="text-foreground">MIT License</b> (Copyright &copy; 2026 TQD), tập trung dọn rác an toàn cho môi trường lập trình và Vibecoding.
              </p>
              <p className="mt-2 text-muted">
                Một phần nền tảng quét ban đầu được phát triển từ{" "}
                <span className="font-mono-path text-foreground">Kleaner v2.1.1</span> (giấy phép MIT, &copy; 2026 SONBEAT).
              </p>
            </div>

            <div className="pt-4">
              <div className="font-semibold text-foreground">Người phát triển</div>
              <div className="mt-2 flex flex-wrap items-center gap-x-5 gap-y-1.5 text-[14px]">
                <span className="font-semibold text-foreground">{info.author?.name || "DũngTQ"}</span>
                <a
                  href={`tel:${info.author?.phone || "0976202028"}`}
                  className="font-mono-path text-muted transition-colors hover:text-foreground"
                >
                  {info.author?.phone || "0976202028"}
                </a>
                <a
                  href={info.author?.url || "https://tqd.me"}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 font-medium text-accent transition-colors hover:underline"
                >
                  {info.author?.website || "Tqd.me"}
                  <ArrowSquareOut size={14} weight="bold" />
                </a>
              </div>
            </div>

            <div className="pt-4">
              <div className="flex items-center gap-2 font-semibold text-ok">
                <ShieldCheck size={18} weight="fill" />
                Nguyên tắc an toàn Vibecoding
              </div>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-[13px] text-muted">
                <li>Không đụng vào mã nguồn đang hoạt động, khóa SSH/GPG/AWS/Kube, Keychain hay dữ liệu đám mây.</li>
                <li>Tôn trọng danh sách Ghim và tệp <span className="font-mono-path">.tqdcleanerignore</span> của từng dự án.</li>
                <li>Khoá cứng các worktree còn thay đổi hoặc commit chưa đẩy lên; luôn kiểm tra tệp đang mở trước khi xoá.</li>
              </ul>
            </div>

            {licErr && <div className="rounded-xl border border-bad/30 bg-bad/10 px-3.5 py-2.5 text-[13px] text-bad">{licErr}</div>}
            {licMsg && <div className="rounded-xl border border-ok/30 bg-ok/10 px-3.5 py-2.5 text-[13px] text-ok">{licMsg}</div>}
            {licText && (
              <pre className="font-mono-path max-h-52 overflow-y-auto whitespace-pre-wrap rounded-xl border border-line bg-field p-3.5 text-[13px] leading-relaxed text-foreground">
                {licText}
              </pre>
            )}
          </div>

          <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
            <span className="font-mono-path text-[13px] text-muted">
              {info.repo_url ? `Repo: ${info.repo_url}` : "Giấy phép: MIT License"}
            </span>
            <div className="flex items-center gap-2">
              <Button variant="secondary" loading={opening} icon={<ArrowSquareOut size={16} weight="bold" />} onClick={viewLicense}>
                {licText ? "Ẩn LICENSE" : "Xem LICENSE"}
              </Button>
              <Button variant="primary" onClick={() => setOpen(false)}>
                Đóng
              </Button>
            </div>
          </div>
        </Modal>
      )}
    </>
  );
}
