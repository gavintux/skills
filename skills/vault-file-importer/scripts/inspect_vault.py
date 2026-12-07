#!/usr/bin/env python3
"""
Dynamic Obsidian Vault Inspector for vault-file-importer.

Scans ANY Obsidian vault to discover:
1. Existing properties & types from `.obsidian/types.json` (separating user properties vs plugin-internal properties).
2. Existing templates in `Templates/` (or custom template folder from `.obsidian/templates.json` / templater settings).
3. Existing categories in `Categories/` (if present).
4. Folder taxonomy (highlighting PARA folders like 01專案 / 02領域 / 03資源 / Notes / Clippings / 00inbox).
5. Vault style guide / rules files (e.g. `*屬性*指南*.md`, `*Style Guide*.md`, `agent.md`).

Pure Python stdlib — zero third-party dependencies so the skill is 100% portable and shareable.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


PLUGIN_KEY_PREFIXES = (
    "excalidraw-",
    "TQ_",
    "copilot-",
    "kanban-",
    "dataview-",
)

SKIP_DIRS = {
    ".git",
    ".obsidian",
    ".obsidian_ipad",
    ".venv",
    ".trash",
    ".agents",
    ".smtcmp_json_db",
    "node_modules",
    "__pycache__",
}


def parse_frontmatter(text: str) -> tuple[dict[str, Any], list[str], str]:
    """
    Lightweight YAML frontmatter parser (pure stdlib).
    Returns (key_values, ordered_keys, body_preview).
    """
    if not text.startswith("---"):
        return {}, [], text.strip()
    match = re.match(r"^---\s*\n(.*?)\n---\s*(?:\n|$)", text, flags=re.S)
    if not match:
        return {}, [], text.strip()

    yaml_block = match.group(1)
    body = text[match.end() :].strip()
    data: dict[str, Any] = {}
    keys: list[str] = []
    current_key: str | None = None

    for raw_line in yaml_block.splitlines():
        line = raw_line.rstrip()
        if not line or line.lstrip().startswith("#"):
            continue
        list_match = re.match(r"^\s+-\s+(.*)$", line)
        if list_match and current_key is not None:
            val = list_match.group(1).strip().strip('"').strip("'")
            if not isinstance(data[current_key], list):
                data[current_key] = []
            data[current_key].append(val)
            continue
        kv_match = re.match(r"^([A-Za-z0-9_\-\u4e00-\u9fff]+)\s*:\s*(.*)$", line)
        if kv_match:
            key = kv_match.group(1)
            val = kv_match.group(2).strip()
            current_key = key
            if key not in keys:
                keys.append(key)
            if val == "[]":
                data[key] = []
            elif val == "":
                data[key] = ""
            else:
                data[key] = val.strip('"').strip("'")

    return data, keys, body


def detect_template_dir(vault: Path) -> Path | None:
    """Detect template directory from Obsidian settings or common names."""
    # Check core templates plugin config
    core_tpl = vault / ".obsidian" / "templates.json"
    if core_tpl.is_file():
        try:
            cfg = json.loads(core_tpl.read_text(encoding="utf-8"))
            folder = cfg.get("folder")
            if folder and (vault / folder).is_dir():
                return vault / folder
        except (OSError, json.JSONDecodeError):
            pass

    for candidate in ("Templates", "templates", "_templates", "90系統匣/Templates", "範本"):
        p = vault / candidate
        if p.is_dir():
            return p
    return None


def inspect_types(vault: Path) -> dict[str, dict[str, str]]:
    types_file = vault / ".obsidian" / "types.json"
    user_props: dict[str, str] = {}
    plugin_props: dict[str, str] = {}
    if types_file.is_file():
        try:
            raw = json.loads(types_file.read_text(encoding="utf-8")).get("types", {})
            for key, val in sorted(raw.items()):
                if key.startswith(PLUGIN_KEY_PREFIXES):
                    plugin_props[key] = val
                else:
                    user_props[key] = val
        except (OSError, json.JSONDecodeError):
            pass
    return {"user_properties": user_props, "plugin_properties": plugin_props}


def inspect_templates(vault: Path) -> list[dict[str, Any]]:
    tpl_dir = detect_template_dir(vault)
    if not tpl_dir:
        return []
    results = []
    for path in sorted(tpl_dir.rglob("*.md")):
        rel = path.relative_to(vault).as_posix()
        # Skip archive/backup templates
        if any(part.lower().endswith("archive") for part in path.parts):
            continue
        if path.name.endswith("-bak.md") or "_bak_" in path.name:
            continue
        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        fm, keys, body = parse_frontmatter(content)
        headings = re.findall(r"^#{1,3}\s+(.+)$", body, flags=re.M)[:5]
        results.append(
            {
                "path": rel,
                "name": path.stem,
                "categories": fm.get("categories", []),
                "properties": keys,
                "has_body": bool(body.strip()),
                "body_headings": headings,
            }
        )
    return results


def inspect_categories(vault: Path) -> list[str]:
    cat_dir = vault / "Categories"
    if not cat_dir.is_dir():
        return []
    return sorted(p.stem for p in cat_dir.glob("*.md"))


def inspect_folders(vault: Path) -> dict[str, list[str]]:
    """List top-level content folders and their immediate subfolders."""
    folders: dict[str, list[str]] = {}
    for item in sorted(vault.iterdir()):
        if not item.is_dir() or item.name in SKIP_DIRS or item.name.startswith("."):
            continue
        subs = sorted(
            sub.name
            for sub in item.iterdir()
            if sub.is_dir() and not sub.name.startswith(".") and sub.name not in SKIP_DIRS
        )
        folders[item.name] = subs
    return folders


def find_style_guides(vault: Path) -> list[str]:
    """Find vault property/tag style guides or agent rules files."""
    guides: list[str] = []
    patterns = (
        "*屬性*指南*.md",
        "*標籤*指南*.md",
        "*Style*Guide*.md",
        "*style*guide*.md",
        "agent.md",
        "AGENTS.md",
    )
    seen = set()
    for pat in patterns:
        for p in vault.rglob(pat):
            if any(part in SKIP_DIRS or part.startswith(".") for part in p.relative_to(vault).parts):
                continue
            rel = p.relative_to(vault).as_posix()
            if rel not in seen:
                seen.add(rel)
                guides.append(rel)
    return sorted(guides)


def format_markdown(report: dict[str, Any]) -> str:
    lines = [f"# Vault Inspection Report: `{report['vault_root']}`", ""]

    # Style guides
    lines.append("## 1. Style Guides / Rules Files")
    if report["style_guides"]:
        for g in report["style_guides"]:
            lines.append(f"- `{g}`")
    else:
        lines.append("- *(未偵測到屬性規範檔，請以 `.obsidian/types.json` 與既有範本為準)*")
    lines.append("")

    # User properties
    lines.append("## 2. Existing Vault Properties (`.obsidian/types.json`)")
    props = report["properties"]["user_properties"]
    if props:
        grouped: dict[str, list[str]] = {}
        for k, t in props.items():
            grouped.setdefault(t, []).append(k)
        for ptype, keys in sorted(grouped.items()):
            lines.append(f"- **{ptype}**: " + ", ".join(f"`{k}`" for k in keys))
    else:
        lines.append("- *(找不到 `.obsidian/types.json` 或無既有屬性)*")
    lines.append("")

    # Categories
    lines.append("## 3. Existing Categories (`Categories/`)")
    if report["categories"]:
        lines.append(", ".join(f"`[[{c}]]`" for c in report["categories"]))
    else:
        lines.append("*(無獨立 Categories 資料夾)*")
    lines.append("")

    # Folders
    lines.append("## 4. Vault Directory Structure (Top-Level & Subfolders)")
    for top, subs in report["folders"].items():
        if subs:
            sub_str = ", ".join(f"`{s}`" for s in subs[:25])
            if len(subs) > 25:
                sub_str += f" ... (+{len(subs) - 25})"
            lines.append(f"- `{top}/`: {sub_str}")
        else:
            lines.append(f"- `{top}/`")
    lines.append("")

    # Templates
    lines.append(f"## 5. Existing Templates ({len(report['templates'])} found)")
    lines.append("| Template Path | Categories | Frontmatter Keys | Body Headings |")
    lines.append("| :--- | :--- | :--- | :--- |")
    for t in report["templates"]:
        cats = t["categories"]
        cat_str = ", ".join(cats) if isinstance(cats, list) else str(cats)
        keys = t["properties"]
        if len(keys) > 12:
            keys_str = ", ".join(keys[:12]) + f" *(+{len(keys) - 12} more)*"
        else:
            keys_str = ", ".join(keys)
        heads_str = " / ".join(t["body_headings"][:3]) if t["body_headings"] else ""
        lines.append(f"| `{t['path']}` | {cat_str} | {keys_str} | {heads_str} |")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect an Obsidian vault's properties, templates, and folders.")
    parser.add_argument("--vault", default=".", help="Path to the Obsidian vault root (default: current directory).")
    parser.add_argument("--format", choices=("md", "json"), default="md", help="Output format (default: md).")
    args = parser.parse_args()

    vault = Path(args.vault).expanduser().resolve()
    if not vault.is_dir():
        print(f"Error: 找不到 Vault 目錄：{vault}", file=sys.stderr)
        return 1

    report = {
        "vault_root": str(vault),
        "style_guides": find_style_guides(vault),
        "properties": inspect_types(vault),
        "categories": inspect_categories(vault),
        "folders": inspect_folders(vault),
        "templates": inspect_templates(vault),
    }

    if args.format == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_markdown(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
