"""Generate notices/LICENSE.txt and notices/THIRD_PARTY_NOTICES.txt for TQD-Cleaner."""

import json
import os
import re
import sys
from importlib.metadata import distributions
from typing import Dict, List, Tuple

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOTICES_DIR = os.path.join(ROOT_DIR, "notices")
IGNORE_BUILD_PKGS = frozenset({
    "pip", "setuptools", "wheel", "pyinstaller", "pyinstaller-hooks-contrib",
    "altgraph", "macholib", "pefile", "pywin32-ctypes",
})
LICENSE_FILENAME_RE = re.compile(r"^(LICEN[CS]E|COPYING|NOTICE)", re.IGNORECASE)
SEPARATOR = "-" * 78


def _read_text(path: str) -> str:
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read().strip()


def _python_runtime_entry() -> Tuple[str, str]:
    for candidate in (
        os.path.join(sys.base_prefix, "LICENSE.txt"),
        os.path.join(os.path.dirname(os.__file__), "LICENSE.txt"),
    ):
        if os.path.isfile(candidate):
            return f"Python {sys.version.split()[0]}", _read_text(candidate)
    return (
        f"Python {sys.version.split()[0]}",
        "Python Software Foundation License (https://docs.python.org/3/license.html)",
    )


def _python_dep_entries() -> List[Tuple[str, str]]:
    items: List[Tuple[str, str]] = []
    for dist in distributions():
        pkg_name = dist.metadata.get("Name") or ""
        if not pkg_name or pkg_name.lower() in IGNORE_BUILD_PKGS:
            continue
        lic_texts = [
            dist.locate_file(f).read_text(errors="replace").strip()
            for f in (dist.files or [])
            if ".dist-info" in str(f) and LICENSE_FILENAME_RE.match(os.path.basename(str(f)))
        ]
        if not lic_texts:
            meta = dist.metadata
            homepage = meta.get("Home-page") or next(
                (u.split(",")[-1].strip() for u in (meta.get_all("Project-URL") or [])), ""
            )
            lic_label = meta.get("License-Expression") or meta.get("License") or "Unknown License"
            author = meta.get("Author") or meta.get("Author-email") or pkg_name
            lic_texts = [f"{lic_label}\nCopyright (c) {author}\n{homepage}".strip()]
        items.append((f"{pkg_name} {dist.version}", "\n\n".join(lic_texts)))
    return sorted(items, key=lambda pair: pair[0].lower())


def _webui_dep_entries() -> List[Tuple[str, str]]:
    pkg_json_path = os.path.join(ROOT_DIR, "webui", "package.json")
    node_modules = os.path.join(ROOT_DIR, "webui", "node_modules")
    if not os.path.isdir(node_modules) or not os.path.isfile(pkg_json_path):
        return []
    with open(pkg_json_path, encoding="utf-8") as fh:
        pkg_data = json.load(fh)
    names = sorted({
        *pkg_data.get("dependencies", {}).keys(),
        *pkg_data.get("devDependencies", {}).keys(),
    })
    items: List[Tuple[str, str]] = []
    for name in names:
        mod_dir = os.path.join(node_modules, *name.split("/"))
        if not os.path.isdir(mod_dir):
            continue
        ver = ""
        sub_pkg = os.path.join(mod_dir, "package.json")
        if os.path.isfile(sub_pkg):
            with open(sub_pkg, encoding="utf-8") as fh:
                ver = json.load(fh).get("version", "")
        lic_file = next(
            (
                os.path.join(mod_dir, fn)
                for fn in os.listdir(mod_dir)
                if LICENSE_FILENAME_RE.match(fn) and os.path.isfile(os.path.join(mod_dir, fn))
            ),
            "",
        )
        if lic_file:
            text = _read_text(lic_file).split("# Licenses of bundled dependencies")[0].strip()
            items.append((f"{name} {ver}".strip(), text))
    return items


def _static_entries() -> List[Tuple[str, str]]:
    entries: List[Tuple[str, str]] = []
    font_lic = os.path.join(ROOT_DIR, "webui", "public", "fonts", "OFL.txt")
    if os.path.isfile(font_lic):
        entries.append(("Google Sans Flex (bundled font)", _read_text(font_lic)))
    kleaner_mit = (
        "MIT License\n\n"
        "Copyright (c) 2026 SONBEAT (Kleaner v2.1.1 baseline components)\n\n"
        "Portions of the core scanning framework were originally derived from "
        "Kleaner v2.1.1 under the MIT License."
    )
    entries.append(("Kleaner v2.1.1 baseline modules (MIT)", kleaner_mit))
    return entries


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    os.makedirs(NOTICES_DIR, exist_ok=True)
    grouped: Dict[str, List[str]] = {}
    all_entries = [_python_runtime_entry()] + _python_dep_entries() + _webui_dep_entries() + _static_entries()
    for title, lic_text in all_entries:
        grouped.setdefault(lic_text, []).append(title)

    lines = [
        "THÀNH PHẦN BÊN THỨ BA / THIRD-PARTY NOTICES",
        "",
        "TQD-Cleaner sử dụng các thành phần mã nguồn mở dưới đây theo giấy phép riêng của từng thành phần.",
        "TQD-Cleaner includes the following open-source components under their respective licenses.",
    ]
    for lic_text, titles in grouped.items():
        lines.extend(["", SEPARATOR, "\n".join(titles), SEPARATOR, "", lic_text])

    with open(os.path.join(NOTICES_DIR, "THIRD_PARTY_NOTICES.txt"), "w", encoding="utf-8-sig", newline="\r\n") as fh:
        fh.write("\n".join(lines) + "\n")
    with open(os.path.join(NOTICES_DIR, "LICENSE.txt"), "w", encoding="utf-8-sig", newline="\r\n") as fh:
        fh.write(_read_text(os.path.join(ROOT_DIR, "LICENSE")) + "\n")
    print(f"notices: {sum(len(v) for v in grouped.values())} components, {len(grouped)} unique licenses")


if __name__ == "__main__":
    main()
