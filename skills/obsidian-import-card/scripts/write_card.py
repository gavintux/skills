#!/usr/bin/env python3
"""Create or update an Obsidian business card note safely.

Strictly enforces unified Obsidian Vault conventions:
- Lowercase English YAML keys
- YYYY-MM-DD dates
- Wikilink lists for categories, type, org, loc, topics, introduced_by, related
- Card images archived to Attachment/cards/YYYY-MM-DD_<name>_正.jpg (& _反.jpg)
- Never deletes desktop originals; optionally archives 00inbox/cards/ sources to
  00inbox/_archive/cards/YYYY-MM-DD/
- Supports both `create` (new contact) and `update` (re-meeting / card refresh)
  plus `--dry-run` preview mode.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

# Reuse frontmatter helpers from sibling script
SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
from find_existing_cards import as_list, parse_frontmatter, strip_wikilink  # noqa: E402

CONVERT_TO_JPG_EXTS = {".heic", ".heif", ".tif", ".tiff"}
ILLEGAL_FILENAME_CHARS = re.compile(r'[\\/:*?"<>|]+')

FRONTMATTER_KEY_ORDER = [
    "categories",
    "type",
    "created",
    "updated",
    "first_met",
    "last",
    "met_dates",
    "met_context",
    "aliases",
    "org",
    "department",
    "title",
    "mobile",
    "phone",
    "email",
    "line_id",
    "website",
    "loc",
    "address",
    "topics",
    "introduced_by",
    "cover",
    "card_back",
    "description",
    "related",
    "tags",
]


def sanitize_filename(name: str) -> str:
    cleaned = ILLEGAL_FILENAME_CHARS.sub("_", name.strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    return cleaned or "未命名名片"


def ensure_wikilink(val: str) -> str:
    s = val.strip()
    if not s:
        return ""
    if s.startswith("[[") and s.endswith("]]"):
        return s
    return f"[[{s}]]"


def normalize_wikilink_list(values: Any) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for item in as_list(values):
        wl = ensure_wikilink(item)
        key = strip_wikilink(wl).lower()
        if wl and key not in seen:
            seen.add(key)
            result.append(wl)
    return result


def normalize_plain_list(values: Any) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for item in as_list(values):
        s = item.strip()
        if s and s.lower() not in seen:
            seen.add(s.lower())
            result.append(s)
    return result


def yaml_quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def format_yaml_value(key: str, value: Any) -> list[str]:
    """Format one YAML key-value pair cleanly without external libraries."""
    date_keys = {"created", "updated", "first_met", "last"}
    if isinstance(value, list):
        if not value:
            return [f"{key}: []"]
        lines = [f"{key}:"]
        for item in value:
            s = str(item).strip()
            if key in {"met_dates"} and re.match(r"^\d{4}-\d{2}-\d{2}$", s):
                lines.append(f"  - {s}")
            elif key == "tags":
                lines.append(f"  - {s}")
            elif s.startswith("[[") or any(ch in s for ch in ':#{}[]&*!|>%@`"\','):
                lines.append(f"  - {yaml_quote(s)}")
            else:
                lines.append(f"  - {s}")
        return lines

    s = "" if value is None else str(value).strip()
    if key in date_keys and re.match(r"^\d{4}-\d{2}-\d{2}$", s):
        return [f"{key}: {s}"]
    if s == "":
        return [f'{key}: ""']
    return [f"{key}: {yaml_quote(s)}"]


def render_frontmatter(fm: dict[str, Any]) -> str:
    lines = ["---"]
    written: set[str] = set()
    for key in FRONTMATTER_KEY_ORDER:
        if key in fm:
            lines.extend(format_yaml_value(key, fm[key]))
            written.add(key)
    for key, val in fm.items():
        if key not in written:
            lines.extend(format_yaml_value(key, val))
    lines.append("---")
    return "\n".join(lines)


def unique_attachment_path(attach_dir: Path, base_stem: str, ext: str) -> Path:
    cand = attach_dir / f"{base_stem}{ext}"
    idx = 2
    while cand.exists():
        cand = attach_dir / f"{base_stem}_{idx}{ext}"
        idx += 1
    return cand


def archive_card_image(
    src_path: Path,
    vault: Path,
    attach_rel: str,
    date_str: str,
    person_name: str,
    side_label: str,
    dry_run: bool,
) -> tuple[str, Path]:
    """Copy (or convert HEIC->JPG) card image into Attachment/cards/ and return (vault_rel_path, dest_path)."""
    attach_dir = vault / attach_rel
    src_ext = src_path.suffix.lower()
    target_ext = ".jpg" if src_ext in CONVERT_TO_JPG_EXTS else src_ext
    safe_person = sanitize_filename(person_name)
    base_stem = f"{date_str}_{safe_person}_{side_label}"
    dest = unique_attachment_path(attach_dir, base_stem, target_ext)
    rel_posix = f"{attach_rel.strip('/')}/{dest.name}"

    if dry_run:
        return rel_posix, dest

    attach_dir.mkdir(parents=True, exist_ok=True)
    if src_ext in CONVERT_TO_JPG_EXTS and shutil.which("sips"):
        proc = subprocess.run(
            [
                "sips",
                "-s",
                "format",
                "jpeg",
                "-s",
                "formatOptions",
                "88",
                str(src_path),
                "--out",
                str(dest),
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Failed converting {src_path} to JPEG: {proc.stderr.strip()}")
    else:
        shutil.copy2(src_path, dest)

    return rel_posix, dest


def build_quick_contact_lines(fm: dict[str, Any]) -> list[str]:
    org_parts = [strip_wikilink(x) for x in as_list(fm.get("org"))]
    dept = str(fm.get("department") or "").strip()
    title = str(fm.get("title") or "").strip()
    role_bits = [p for p in [" / ".join(org_parts), dept, title] if p]

    mobile = str(fm.get("mobile") or "").strip()
    phone = str(fm.get("phone") or "").strip()
    email = str(fm.get("email") or "").strip()
    line_id = str(fm.get("line_id") or "").strip()
    address = str(fm.get("address") or "").strip()
    website = str(fm.get("website") or "").strip()

    mobile_disp = f"[{mobile}](tel:{re.sub(r'[^0-9+]', '', mobile)})" if mobile else ""
    email_disp = f"[{email}](mailto:{email})" if email else ""

    return [
        f"- **組織／職稱**：{' — '.join(role_bits)}" if role_bits else "- **組織／職稱**：",
        f"- **手機**：{mobile_disp}",
        f"- **市話**：{phone}",
        f"- **Email**：{email_disp}",
        f"- **LINE**：{line_id}",
        f"- **地址**：{address}",
        f"- **網站**：{website}",
    ]


def build_meeting_bullet(
    meeting_date: str,
    label: str,
    context: str,
    summary: str,
    followup: str,
    extra_notes: list[str] | None = None,
) -> str:
    lines = [f"- **{meeting_date}｜{label}**："]
    lines.append(f"  - **場景**：{context}" if context else "  - **場景**：")
    lines.append(f"  - **互動重點**：{summary}" if summary else "  - **互動重點**：")
    if extra_notes:
        for note in extra_notes:
            lines.append(f"  - **異動紀錄**：{note}")
    lines.append(f"  - **後續跟進**：{followup}" if followup else "  - **後續跟進**：")
    return "\n".join(lines)


def build_new_note_markdown(
    person_name: str,
    fm: dict[str, Any],
    meeting_summary: str,
    followup: str,
    remarks: list[str],
) -> str:
    parts = [render_frontmatter(fm), "", f"# {person_name}", ""]

    # Card image callout
    parts.append("> [!info]- 名片原圖")
    has_img = False
    if fm.get("cover"):
        parts.append(f"> !{fm['cover']}")
        has_img = True
    if fm.get("card_back"):
        parts.append(f"> !{fm['card_back']}")
        has_img = True
    if not has_img:
        parts.append("> （尚未附上名片圖檔）")

    parts.extend(["", "## 快速聯絡", ""])
    parts.extend(build_quick_contact_lines(fm))

    parts.extend(["", "## 見面與互動紀錄", ""])
    parts.append(
        build_meeting_bullet(
            meeting_date=str(fm.get("first_met") or fm.get("created") or ""),
            label="初次見面",
            context=str(fm.get("met_context") or ""),
            summary=meeting_summary,
            followup=followup,
        )
    )

    parts.extend(["", "## 備註與記憶點", ""])
    if remarks:
        for r in remarks:
            parts.append(f"- {r}")
    else:
        parts.append("- ")

    parts.extend(["", "## 相關會議", "", "![[Meetings.base#Person]]", ""])
    return "\n".join(parts)


def split_frontmatter_and_body(text: str) -> tuple[dict[str, Any], str]:
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                fm = parse_frontmatter(text)
                body = "\n".join(lines[i + 1 :]).lstrip("\n")
                return fm, body
    return {}, text


def append_under_heading(body: str, heading: str, block: str) -> str:
    """Append a markdown block right before the next ## heading after `heading`."""
    pattern = re.compile(rf"(^##\s+{re.escape(heading)}\s*$)", re.MULTILINE)
    m = pattern.search(body)
    if not m:
        return body.rstrip() + f"\n\n## {heading}\n\n{block}\n"

    after_start = m.end()
    next_h = re.search(r"^##\s+", body[after_start:], re.MULTILINE)
    if next_h:
        insert_pos = after_start + next_h.start()
        prefix = body[:insert_pos].rstrip()
        suffix = body[insert_pos:].lstrip("\n")
        return f"{prefix}\n{block}\n\n{suffix}"
    return body.rstrip() + f"\n{block}\n"


def refresh_quick_contact_section(body: str, fm: dict[str, Any]) -> str:
    """Replace the ## 快速聯絡 section with freshly formatted contact info."""
    pattern = re.compile(r"(^##\s+快速聯絡\s*$\n)(.*?)(?=^##\s+|\Z)", re.MULTILINE | re.DOTALL)
    new_lines = "\n" + "\n".join(build_quick_contact_lines(fm)) + "\n\n"
    if pattern.search(body):
        return pattern.sub(rf"\g<1>{new_lines}", body, count=1)
    return body


def prepend_image_in_callout(body: str, image_links: list[str]) -> str:
    if not image_links:
        return body
    callout_re = re.compile(r"(^>\s*\[!info\][+-]?\s*名片原圖\s*$)", re.MULTILINE)
    m = callout_re.search(body)
    embed_lines = "\n".join(f"> !{link}" for link in image_links)
    if m:
        pos = m.end()
        return body[:pos] + "\n" + embed_lines + body[pos:]
    return f"> [!info]- 名片原圖\n{embed_lines}\n\n{body}"


def archive_inbox_files(inbox_files: list[str], vault: Path, today: str, dry_run: bool) -> list[dict[str, str]]:
    moved: list[dict[str, str]] = []
    inbox_root = (vault / "00inbox" / "cards").resolve()
    archive_dir = vault / "00inbox" / "_archive" / "cards" / today

    for raw in inbox_files:
        src = Path(os.path.expanduser(raw)).resolve()
        if not src.exists():
            continue
        # Safety fence: ONLY move files that genuinely live inside 00inbox/cards/
        try:
            src.relative_to(inbox_root)
        except ValueError:
            continue

        dest = archive_dir / src.name
        idx = 2
        while dest.exists():
            dest = archive_dir / f"{src.stem}_{idx}{src.suffix}"
            idx += 1
        if not dry_run:
            archive_dir.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dest))
        moved.append({"from": str(src), "to": str(dest)})
    return moved


def main() -> int:
    parser = argparse.ArgumentParser(description="Create or update an Obsidian business card note.")
    parser.add_argument("--vault", required=True, help="Path to Obsidian vault.")
    parser.add_argument("--mode", choices=["create", "update"], required=True, help="create or update.")
    parser.add_argument("--data", required=True, help="Path to JSON payload file (or '-' for stdin).")
    parser.add_argument("--target", default="", help="Existing note path (required for --mode update).")
    parser.add_argument("--cards-dir", default="02領域/人脈名片", help="Relative cards folder.")
    parser.add_argument("--attach-dir", default="Attachment/cards", help="Relative card attachment folder.")
    parser.add_argument("--archive-inbox", action="store_true", help="Archive processed 00inbox/cards/ files.")
    parser.add_argument("--dry-run", action="store_true", help="Preview without writing files.")
    parser.add_argument("--force", action="store_true", help="Allow overwrite in create mode.")
    args = parser.parse_args()

    vault = Path(os.path.expanduser(args.vault)).resolve()
    raw_json = sys.stdin.read() if args.data == "-" else Path(args.data).read_text(encoding="utf-8")
    payload: dict[str, Any] = json.loads(raw_json)

    today = dt.date.today().isoformat()
    person_name = str(payload.get("name") or "").strip()
    if not person_name:
        print(json.dumps({"error": "JSON payload must include non-empty 'name'."}, ensure_ascii=False))
        return 2

    meeting_date = str(payload.get("meeting_date") or payload.get("first_met") or today).strip()

    # Validate target path BEFORE touching or copying any images
    if args.mode == "create":
        filename_stem = sanitize_filename(str(payload.get("filename") or person_name))
        target_path = vault / args.cards_dir / f"{filename_stem}.md"
        if target_path.exists() and not args.force:
            print(
                json.dumps(
                    {
                        "error": f"Target file already exists: {target_path}",
                        "hint": "Use --mode update for an existing contact, or provide a distinct 'filename' (e.g. '王小明 (OO公司)').",
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 3
    else:
        if not args.target:
            print(json.dumps({"error": "--target is required for --mode update."}, ensure_ascii=False))
            return 2
        target_path = Path(os.path.expanduser(args.target)).resolve()
        if not target_path.is_file():
            print(json.dumps({"error": f"Target file not found: {target_path}"}, ensure_ascii=False))
            return 2

    front_src = str(payload.get("front_image") or "").strip()
    back_src = str(payload.get("back_image") or "").strip()

    archived_images: dict[str, str] = {}
    if front_src:
        rel, _ = archive_card_image(
            Path(os.path.expanduser(front_src)).resolve(),
            vault,
            args.attach_dir,
            meeting_date,
            person_name,
            "正",
            args.dry_run,
        )
        archived_images["front"] = f"[[{rel}]]"
    if back_src:
        rel, _ = archive_card_image(
            Path(os.path.expanduser(back_src)).resolve(),
            vault,
            args.attach_dir,
            meeting_date,
            person_name,
            "反",
            args.dry_run,
        )
        archived_images["back"] = f"[[{rel}]]"

    if args.mode == "create":
        created_date = str(payload.get("created") or today).strip()
        first_met = str(payload.get("first_met") or meeting_date).strip()
        met_dates = sorted({d for d in normalize_plain_list(payload.get("met_dates")) + [first_met] if d})
        last_met = str(payload.get("last") or met_dates[-1]).strip()

        tags = normalize_plain_list(["contact"] + as_list(payload.get("tags")))

        fm: dict[str, Any] = {
            "categories": ["[[People]]"],
            "type": normalize_wikilink_list(payload.get("type")),
            "created": created_date,
            "updated": today,
            "first_met": first_met,
            "last": last_met,
            "met_dates": met_dates,
            "met_context": str(payload.get("met_context") or "").strip(),
            "aliases": normalize_plain_list(payload.get("aliases")),
            "org": normalize_wikilink_list(payload.get("org")),
            "department": str(payload.get("department") or "").strip(),
            "title": str(payload.get("title") or "").strip(),
            "mobile": str(payload.get("mobile") or "").strip(),
            "phone": str(payload.get("phone") or "").strip(),
            "email": str(payload.get("email") or "").strip(),
            "line_id": str(payload.get("line_id") or "").strip(),
            "website": str(payload.get("website") or "").strip(),
            "loc": normalize_wikilink_list(payload.get("loc")),
            "address": str(payload.get("address") or "").strip(),
            "topics": normalize_wikilink_list(payload.get("topics")),
            "introduced_by": normalize_wikilink_list(payload.get("introduced_by")),
            "cover": archived_images.get("front", ""),
            "card_back": archived_images.get("back", ""),
            "description": str(payload.get("description") or "").strip(),
            "related": normalize_wikilink_list(payload.get("related")),
            "tags": tags,
        }

        md_text = build_new_note_markdown(
            person_name=person_name,
            fm=fm,
            meeting_summary=str(payload.get("meeting_summary") or "").strip(),
            followup=str(payload.get("followup") or "").strip(),
            remarks=normalize_plain_list(payload.get("remarks")),
        )

        if not args.dry_run:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_text(md_text, encoding="utf-8")

        archived_inbox = []
        if args.archive_inbox:
            archived_inbox = archive_inbox_files(
                as_list(payload.get("inbox_source_files")), vault, today, args.dry_run
            )

        print(
            json.dumps(
                {
                    "status": "dry_run" if args.dry_run else "created",
                    "target_path": str(target_path),
                    "archived_images": archived_images,
                    "archived_inbox": archived_inbox,
                    "markdown": md_text if args.dry_run else None,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    # --- UPDATE MODE (re-meeting / card refresh) ---
    existing_text = target_path.read_text(encoding="utf-8")
    fm, body = split_frontmatter_and_body(existing_text)

    # Track job/org/contact changes for auditability
    change_notes: list[str] = []
    old_org = [strip_wikilink(x) for x in as_list(fm.get("org"))]
    new_org = [strip_wikilink(x) for x in as_list(payload.get("org"))]
    if new_org and set(new_org) != set(old_org):
        if old_org:
            change_notes.append(f"組織更新：{' / '.join(old_org)} → {' / '.join(new_org)}")
        fm["org"] = normalize_wikilink_list(payload.get("org"))

    for scalar_key, label in [
        ("department", "部門"),
        ("title", "職稱"),
        ("mobile", "手機"),
        ("phone", "市話"),
        ("email", "Email"),
        ("line_id", "LINE"),
        ("website", "網站"),
        ("address", "地址"),
    ]:
        new_val = str(payload.get(scalar_key) or "").strip()
        old_val = str(fm.get(scalar_key) or "").strip()
        if new_val and new_val != old_val:
            if old_val:
                change_notes.append(f"{label}更新：{old_val} → {new_val}")
            fm[scalar_key] = new_val

    if payload.get("description"):
        fm["description"] = str(payload["description"]).strip()

    # Merge list fields cleanly
    for wl_key in ("type", "loc", "topics", "introduced_by", "related"):
        if payload.get(wl_key):
            merged = as_list(fm.get(wl_key)) + as_list(payload.get(wl_key))
            fm[wl_key] = normalize_wikilink_list(merged)
    if payload.get("aliases"):
        fm["aliases"] = normalize_plain_list(as_list(fm.get("aliases")) + as_list(payload.get("aliases")))
    if payload.get("tags"):
        fm["tags"] = normalize_plain_list(as_list(fm.get("tags")) + as_list(payload.get("tags")))

    # Dates: update `updated`, append `met_dates`, keep `last` as latest date
    fm["updated"] = today
    existing_met = normalize_plain_list(fm.get("met_dates"))
    if fm.get("first_met") and str(fm["first_met"]) not in existing_met:
        existing_met.append(str(fm["first_met"]))
    if fm.get("last") and str(fm["last"]) not in existing_met:
        existing_met.append(str(fm["last"]))
    if meeting_date and meeting_date not in existing_met:
        existing_met.append(meeting_date)
    existing_met.sort()
    fm["met_dates"] = existing_met
    fm["last"] = existing_met[-1] if existing_met else meeting_date

    # New card images (keep previous ones embedded in body history!)
    new_embeds: list[str] = []
    if archived_images.get("front"):
        fm["cover"] = archived_images["front"]
        new_embeds.append(archived_images["front"])
    if archived_images.get("back"):
        fm["card_back"] = archived_images["back"]
        new_embeds.append(archived_images["back"])
    if new_embeds:
        body = prepend_image_in_callout(body, new_embeds)

    if change_notes:
        body = refresh_quick_contact_section(body, fm)

    meeting_label = str(payload.get("meeting_label") or "再次見面").strip()
    meeting_block = build_meeting_bullet(
        meeting_date=meeting_date,
        label=meeting_label,
        context=str(payload.get("met_context") or "").strip(),
        summary=str(payload.get("meeting_summary") or "").strip(),
        followup=str(payload.get("followup") or "").strip(),
        extra_notes=change_notes,
    )
    body = append_under_heading(body, "見面與互動紀錄", meeting_block)

    remarks = normalize_plain_list(payload.get("remarks"))
    if remarks:
        remark_block = "\n".join(f"- {r}" for r in remarks)
        body = append_under_heading(body, "備註與記憶點", remark_block)

    updated_md = render_frontmatter(fm) + "\n\n" + body.lstrip("\n")
    if not updated_md.endswith("\n"):
        updated_md += "\n"

    if not args.dry_run:
        target_path.write_text(updated_md, encoding="utf-8")

    archived_inbox = []
    if args.archive_inbox:
        archived_inbox = archive_inbox_files(
            as_list(payload.get("inbox_source_files")), vault, today, args.dry_run
        )

    print(
        json.dumps(
            {
                "status": "dry_run" if args.dry_run else "updated",
                "target_path": str(target_path),
                "changes_detected": change_notes,
                "archived_images": archived_images,
                "archived_inbox": archived_inbox,
                "markdown": updated_md if args.dry_run else None,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
