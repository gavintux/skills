#!/usr/bin/env python3
"""Index and search existing business card notes in an Obsidian vault.

Used by obsidian-import-card to detect duplicate contacts and trigger
"re-meeting / card refresh" updates instead of creating duplicate files.
Uses only Python standard library (no PyYAML required).
"""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
from typing import Any


def normalize_digits(value: str) -> str:
    return re.sub(r"\D+", "", value or "")


def strip_wikilink(value: str) -> str:
    s = value.strip().strip('"').strip("'")
    if s.startswith("[[") and s.endswith("]]"):
        inner = s[2:-2]
        return inner.split("|", 1)[0].strip()
    return s


def parse_frontmatter(text: str) -> dict[str, Any]:
    """Minimal, dependency-free YAML frontmatter parser for Obsidian notes."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    end_idx = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx is None:
        return {}

    fm_lines = lines[1:end_idx]
    data: dict[str, Any] = {}
    current_key: str | None = None

    for raw_line in fm_lines:
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if raw_line.startswith((" ", "\t")) and stripped.startswith("- "):
            if current_key is not None:
                val = stripped[2:].strip()
                val = unquote_scalar(val)
                if not isinstance(data.get(current_key), list):
                    data[current_key] = []
                data[current_key].append(val)
            continue

        m = re.match(r"^([A-Za-z0-9_\-\u4e00-\u9fff]+)\s*:\s*(.*)$", raw_line)
        if not m:
            continue
        key, raw_val = m.group(1), m.group(2).strip()
        current_key = key

        if raw_val == "":
            data[key] = ""
        elif raw_val == "[]":
            data[key] = []
        elif raw_val.startswith("[") and raw_val.endswith("]"):
            inner = raw_val[1:-1].strip()
            if not inner:
                data[key] = []
            else:
                items = [unquote_scalar(x.strip()) for x in split_inline_list(inner)]
                data[key] = [x for x in items if x != ""]
        else:
            data[key] = unquote_scalar(raw_val)

    return data


def split_inline_list(inner: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    for ch in inner:
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
        else:
            if ch in ('"', "'"):
                quote = ch
                buf.append(ch)
            elif ch == ",":
                parts.append("".join(buf))
                buf = []
            else:
                buf.append(ch)
    if buf:
        parts.append("".join(buf))
    return parts


def unquote_scalar(val: str) -> str:
    if len(val) >= 2 and ((val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")):
        return val[1:-1]
    return val


def as_list(val: Any) -> list[str]:
    if isinstance(val, list):
        return [str(x) for x in val if str(x).strip()]
    if isinstance(val, str) and val.strip():
        return [val.strip()]
    return []


def index_cards(cards_dir: Path) -> list[dict[str, Any]]:
    if not cards_dir.is_dir():
        return []

    records: list[dict[str, Any]] = []
    for md in sorted(cards_dir.glob("*.md")):
        if md.name.startswith("00") or "Template" in md.name:
            continue
        try:
            content = md.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        fm = parse_frontmatter(content)
        records.append(
            {
                "path": str(md.resolve()),
                "filename": md.name,
                "name": md.stem,
                "aliases": as_list(fm.get("aliases")),
                "type": [strip_wikilink(x) for x in as_list(fm.get("type"))],
                "org": [strip_wikilink(x) for x in as_list(fm.get("org"))],
                "department": str(fm.get("department") or ""),
                "title": str(fm.get("title") or ""),
                "mobile": str(fm.get("mobile") or ""),
                "phone": str(fm.get("phone") or ""),
                "email": str(fm.get("email") or ""),
                "line_id": str(fm.get("line_id") or ""),
                "first_met": str(fm.get("first_met") or ""),
                "last": str(fm.get("last") or ""),
                "met_dates": as_list(fm.get("met_dates")),
                "description": str(fm.get("description") or ""),
            }
        )
    return records


def match_record(
    rec: dict[str, Any],
    name: str,
    mobile: str,
    phone: str,
    email: str,
    line_id: str,
    org: str,
) -> list[str]:
    reasons: list[str] = []

    if name:
        q = name.strip().lower()
        candidates = [rec["name"].lower()] + [a.lower() for a in rec["aliases"]]
        # Also compare base name before any " (Org)" suffix
        base_name = re.sub(r"\s*[\(（].*?[\)）]\s*$", "", rec["name"]).strip().lower()
        candidates.append(base_name)
        if q in candidates:
            reasons.append("exact_name_or_alias")
        elif any(q in c or c in q for c in candidates if len(c) >= 2):
            reasons.append("partial_name")

    q_mob = normalize_digits(mobile)
    if q_mob and len(q_mob) >= 7:
        if q_mob == normalize_digits(rec["mobile"]) or q_mob == normalize_digits(rec["phone"]):
            reasons.append("mobile_match")

    q_phone = normalize_digits(phone)
    if q_phone and len(q_phone) >= 7:
        if q_phone == normalize_digits(rec["phone"]) or q_phone == normalize_digits(rec["mobile"]):
            reasons.append("phone_match")

    if email and rec["email"] and email.strip().lower() == rec["email"].strip().lower():
        reasons.append("email_match")

    if line_id and rec["line_id"] and line_id.strip().lower() == rec["line_id"].strip().lower():
        reasons.append("line_id_match")

    if org and rec["org"]:
        q_org = strip_wikilink(org).lower()
        if any(q_org in o.lower() or o.lower() in q_org for o in rec["org"] if o):
            reasons.append("org_match")

    return reasons


def main() -> int:
    parser = argparse.ArgumentParser(description="Search or list existing Obsidian business cards.")
    parser.add_argument("--vault", required=True, help="Path to Obsidian vault.")
    parser.add_argument(
        "--cards-dir",
        default="02領域/人脈名片",
        help="Relative folder storing business cards (default: 02領域/人脈名片).",
    )
    parser.add_argument("--name", default="", help="Contact name or alias to check.")
    parser.add_argument("--mobile", default="", help="Mobile number to check.")
    parser.add_argument("--phone", default="", help="Landline phone to check.")
    parser.add_argument("--email", default="", help="Email address to check.")
    parser.add_argument("--line-id", default="", help="LINE ID to check.")
    parser.add_argument("--org", default="", help="Organization name to check.")
    args = parser.parse_args()

    vault = Path(os.path.expanduser(args.vault)).resolve()
    cards_dir = vault / args.cards_dir
    records = index_cards(cards_dir)

    has_query = any([args.name, args.mobile, args.phone, args.email, args.line_id, args.org])
    if has_query:
        matches = []
        for rec in records:
            reasons = match_record(rec, args.name, args.mobile, args.phone, args.email, args.line_id, args.org)
            if reasons:
                item = dict(rec)
                item["match_reasons"] = reasons
                matches.append(item)
        output = {
            "cards_dir": str(cards_dir),
            "total_existing": len(records),
            "matches": matches,
        }
    else:
        output = {
            "cards_dir": str(cards_dir),
            "total_existing": len(records),
            "cards": records,
        }

    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
