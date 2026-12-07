#!/usr/bin/env python3
"""Prepare business card images and companion notes for obsidian-import-card.

Supports two input modes:
1. Inbox mode (--inbox): scans <vault>/00inbox/cards/ for mobile-captured images
   and optional companion Markdown/text notes (including Obsidian notes with
   embedded ![[...]] images).
2. Explicit path mode: accepts one or more image files or directories on desktop.

Outputs structured JSON describing each item, its photo date (from EXIF/metadata
or mtime), readable preview image path (auto-converting HEIC/TIFF to JPEG in a
staging directory via macOS `sips` without modifying originals), and any
companion context notes.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".tif", ".tiff"}
CONVERT_EXTS = {".heic", ".heif", ".tif", ".tiff"}
NOTE_EXTS = {".md", ".txt"}
DEFAULT_STAGING_DIR = Path("/tmp/obsidian_card_staging")


def extract_date_from_filename(name: str) -> str | None:
    """Extract YYYY-MM-DD if present in filename (e.g. 2026-12-05_card.jpg or 20261205)."""
    m = re.search(r"(20\d{2})[-_.](\d{2})[-_.](\d{2})", name)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            return dt.date(y, mo, d).isoformat()
        except ValueError:
            pass
    m2 = re.search(r"(?<!\d)(20\d{2})(\d{2})(\d{2})(?!\d)", name)
    if m2:
        y, mo, d = int(m2.group(1)), int(m2.group(2)), int(m2.group(3))
        try:
            return dt.date(y, mo, d).isoformat()
        except ValueError:
            pass
    return None


def get_photo_date(path: Path) -> tuple[str, str]:
    """Return (YYYY-MM-DD, source) from EXIF/Spotlight metadata, filename, or mtime."""
    if sys.platform == "darwin" and shutil.which("mdls"):
        try:
            proc = subprocess.run(
                ["mdls", "-raw", "-name", "kMDItemContentCreationDate", str(path)],
                capture_output=True,
                text=True,
                timeout=5,
            )
            raw = proc.stdout.strip()
            m = re.match(r"(\d{4}-\d{2}-\d{2})", raw)
            if proc.returncode == 0 and m and raw != "(null)":
                return m.group(1), "exif"
        except Exception:
            pass

    fn_date = extract_date_from_filename(path.name)
    if fn_date:
        return fn_date, "filename"

    mtime = dt.datetime.fromtimestamp(path.stat().st_mtime)
    return mtime.strftime("%Y-%m-%d"), "mtime"


def prepare_readable_image(src: Path, staging_dir: Path) -> tuple[Path, bool, str | None]:
    """Return (readable_path, converted, warning).

    Never modifies `src`. Converts HEIC/HEIF/TIFF to JPEG in `staging_dir` so
    vision models and Obsidian can inspect/display them cleanly.
    """
    ext = src.suffix.lower()
    if ext not in CONVERT_EXTS:
        return src, False, None

    staging_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1(str(src.resolve()).encode("utf-8")).hexdigest()[:8]
    out_path = staging_dir / f"{src.stem}_{digest}.jpg"

    if shutil.which("sips"):
        try:
            proc = subprocess.run(
                [
                    "sips",
                    "-s",
                    "format",
                    "jpeg",
                    "-s",
                    "formatOptions",
                    "88",
                    "-Z",
                    "2048",
                    str(src),
                    "--out",
                    str(out_path),
                ],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if proc.returncode == 0 and out_path.exists():
                return out_path, True, None
            return src, False, f"sips conversion failed: {proc.stderr.strip()}"
        except Exception as exc:
            return src, False, f"sips conversion error: {exc}"

    return src, False, f"Cannot convert {ext} without macOS sips; reading original file."


def resolve_vault_embed(embed_target: str, vault: Path, note_dir: Path) -> Path | None:
    """Resolve an Obsidian ![[image]] link inside the vault."""
    clean = embed_target.split("|", 1)[0].strip()
    candidates = [
        note_dir / clean,
        vault / clean,
        vault / "Attachment" / clean,
        vault / "Attachment" / "cards" / clean,
        vault / "00inbox" / "cards" / clean,
    ]
    for cand in candidates:
        if cand.is_file():
            return cand.resolve()

    # Fallback: basename search inside Attachment/ and 00inbox/
    target_name = Path(clean).name
    for search_root in (vault / "00inbox", vault / "Attachment"):
        if search_root.is_dir():
            for p in search_root.rglob(target_name):
                if p.is_file():
                    return p.resolve()
    return None


def parse_companion_note(note_path: Path, vault: Path | None) -> dict[str, Any]:
    """Read a companion .md/.txt note and extract embedded image references."""
    text = note_path.read_text(encoding="utf-8", errors="replace").strip()
    embeds = re.findall(r"!\[\[([^\]]+)\]\]", text)
    resolved_images: list[str] = []
    if vault:
        for emb in embeds:
            resolved = resolve_vault_embed(emb, vault, note_path.parent)
            if resolved and resolved.suffix.lower() in IMAGE_EXTS:
                resolved_images.append(str(resolved))
    return {
        "note_path": str(note_path.resolve()),
        "note_name": note_path.name,
        "text": text,
        "embedded_images": resolved_images,
    }


def collect_images_from_paths(paths: list[str], recursive: bool) -> tuple[list[Path], list[Path], list[str]]:
    """Collect image files and companion notes from user-specified paths."""
    images: list[Path] = []
    notes: list[Path] = []
    warnings: list[str] = []

    for raw in paths:
        p = Path(os.path.expanduser(raw)).resolve()
        if not p.exists():
            warnings.append(f"Path not found: {raw}")
            continue
        if p.is_file():
            ext = p.suffix.lower()
            if ext in IMAGE_EXTS:
                images.append(p)
            elif ext in NOTE_EXTS:
                notes.append(p)
            else:
                warnings.append(f"Unsupported file skipped: {p.name}")
        elif p.is_dir():
            iterator = p.rglob("*") if recursive else p.iterdir()
            for child in sorted(iterator):
                if not child.is_file():
                    continue
                if child.name.startswith(".") or child.name.startswith("~$"):
                    continue
                if "_archive" in child.parts:
                    continue
                ext = child.suffix.lower()
                if ext in IMAGE_EXTS:
                    images.append(child.resolve())
                elif ext in NOTE_EXTS:
                    notes.append(child.resolve())
    return images, notes, warnings


def build_image_entry(img: Path, staging_dir: Path, source_origin: str) -> dict[str, Any]:
    photo_date, date_source = get_photo_date(img)
    readable_path, converted, warn = prepare_readable_image(img, staging_dir)
    entry: dict[str, Any] = {
        "original_path": str(img.resolve()),
        "readable_path": str(readable_path.resolve()),
        "filename": img.name,
        "stem": img.stem,
        "ext": img.suffix.lower(),
        "size_bytes": img.stat().st_size,
        "photo_date": photo_date,
        "date_source": date_source,
        "converted_for_preview": converted,
        "source_origin": source_origin,
    }
    if warn:
        entry["warning"] = warn
    return entry


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare business card images for import.")
    parser.add_argument("paths", nargs="*", help="Image files or folders to import.")
    parser.add_argument("--vault", default="", help="Path to the Obsidian vault.")
    parser.add_argument(
        "--inbox",
        action="store_true",
        help="Scan <vault>/00inbox/cards/ for mobile-captured cards.",
    )
    parser.add_argument(
        "--inbox-rel",
        default="00inbox/cards",
        help="Relative inbox folder inside vault (default: 00inbox/cards).",
    )
    parser.add_argument("-r", "--recursive", action="store_true", help="Recursively scan directories.")
    parser.add_argument(
        "--staging-dir",
        default=str(DEFAULT_STAGING_DIR),
        help="Directory for HEIC/TIFF preview JPEGs.",
    )
    args = parser.parse_args()

    vault = Path(os.path.expanduser(args.vault)).resolve() if args.vault else None
    staging_dir = Path(os.path.expanduser(args.staging_dir))

    target_paths = list(args.paths)
    source_origin = "desktop"

    if args.inbox:
        if not vault:
            print(json.dumps({"error": "--vault is required when using --inbox"}, ensure_ascii=False))
            return 2
        inbox_dir = vault / args.inbox_rel
        if not inbox_dir.exists():
            print(
                json.dumps(
                    {
                        "source_origin": "inbox",
                        "inbox_dir": str(inbox_dir),
                        "images": [],
                        "companion_notes": [],
                        "warnings": [f"Inbox folder does not exist yet: {inbox_dir}"],
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0
        target_paths = [str(inbox_dir)]
        source_origin = "inbox"

    if not target_paths:
        print(json.dumps({"error": "Provide at least one image/directory path or --inbox."}, ensure_ascii=False))
        return 2

    images, notes, warnings = collect_images_from_paths(target_paths, args.recursive)

    parsed_notes = [parse_companion_note(n, vault) for n in notes]

    # Include any images embedded inside companion Obsidian notes (e.g., snapped inside mobile Obsidian)
    seen_images = {str(p.resolve()) for p in images}
    for note in parsed_notes:
        for emb_path in note["embedded_images"]:
            if emb_path not in seen_images:
                images.append(Path(emb_path))
                seen_images.add(emb_path)

    # Sort images deterministically by mtime then name (helps group front/back taken back-to-back)
    images.sort(key=lambda p: (p.stat().st_mtime, p.name.lower()))

    image_entries = [build_image_entry(img, staging_dir, source_origin) for img in images]

    # Match companion notes by shared stem prefix (e.g. 2026-12-05_1430_front.jpg + 2026-12-05_1430.md)
    for entry in image_entries:
        matched_notes = []
        for note in parsed_notes:
            note_stem = Path(note["note_path"]).stem
            if (
                entry["original_path"] in note["embedded_images"]
                or entry["stem"] == note_stem
                or entry["stem"].startswith(note_stem + "_")
                or entry["stem"].startswith(note_stem + "-")
            ):
                matched_notes.append(note["note_path"])
        if matched_notes:
            entry["matched_notes"] = matched_notes

    result = {
        "source_origin": source_origin,
        "count_images": len(image_entries),
        "count_notes": len(parsed_notes),
        "images": image_entries,
        "companion_notes": parsed_notes,
        "warnings": warnings,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
