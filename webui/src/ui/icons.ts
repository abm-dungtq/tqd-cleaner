import {
  Brain,
  ChatCircleDots,
  Code,
  Copy,
  Cube,
  Desktop,
  DownloadSimple,
  FilmStrip,
  Folder,
  GameController,
  Globe,
  Hammer,
  Package,
  TerminalWindow,
  type Icon,
} from "@phosphor-icons/react";

const ICONS: Record<string, Icon> = {
  "Vibecoding & AI": TerminalWindow,
  "File trùng": Copy,
  "Bản cập nhật & Bộ cài cũ": Package,
  Zalo: ChatCircleDots,
  "Trình duyệt": Globe,
  "Hệ thống Windows": Desktop,
  "Hệ thống macOS": Desktop,
  "Lập trình & AI": Code,
  "Build code": Hammer,
  "Cache lập trình": Code,
  "AI & model": Brain,
  "Docker / máy ảo": Cube,
  "Tải về & bộ cài": DownloadSimple,
  Video: FilmStrip,
  Game: GameController,
  "Hệ thống": Desktop,
};

export const groupIcon = (g: string) => ICONS[g] ?? Folder;
