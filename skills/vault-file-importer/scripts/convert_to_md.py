#!/usr/bin/env python3
"""
Universal document-to-Markdown converter for Obsidian Vault File Importer.

Supports:
- Documents: .pdf, .docx, .doc, .odt, .rtf
- Spreadsheets: .xlsx, .xls, .ods, .csv, .tsv
- Presentations: .pptx, .ppt, .odp
- Web / Text: .html, .htm, .md, .markdown, .txt

Design goals:
- Portable across macOS / Linux / Windows.
- Zero destructive modifications to source files.
- Faithful text preservation (no AI rewriting); deterministic formatting cleanup only.
- Graceful fallback chain: native markitdown -> LibreOffice headless + XML/HTML -> pandoc / textutil.
"""

from __future__ import annotations

import argparse
import csv
import html
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Optional
import xml.etree.ElementTree as ET


SUPPORTED_EXTENSIONS = {
    ".pdf",
    ".docx",
    ".doc",
    ".odt",
    ".rtf",
    ".xlsx",
    ".xls",
    ".ods",
    ".csv",
    ".tsv",
    ".pptx",
    ".ppt",
    ".odp",
    ".html",
    ".htm",
    ".md",
    ".markdown",
    ".txt",
}


def find_soffice() -> Optional[str]:
    """Locate LibreOffice soffice binary across platforms."""
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found
    mac_candidates = [
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
        os.path.expanduser("~/Applications/LibreOffice.app/Contents/MacOS/soffice"),
    ]
    for path in mac_candidates:
        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return None


def find_markitdown_bin(vault_root: Optional[Path] = None) -> Optional[str]:
    """Locate markitdown CLI in PATH or vault .venv."""
    candidates = []
    if vault_root:
        candidates.append(vault_root / ".venv" / "bin" / "markitdown")
        candidates.append(vault_root / ".venv" / "Scripts" / "markitdown.exe")
    # Also check sibling .venv relative to this script (e.g. <vault>/.agents/skills/<skill>/scripts/)
    script_parents = Path(__file__).resolve().parents
    for parent in script_parents[:5]:
        candidates.append(parent / ".venv" / "bin" / "markitdown")
        candidates.append(parent / ".venv" / "Scripts" / "markitdown.exe")
    for c in candidates:
        if c.is_file() and os.access(c, os.X_OK):
            return str(c)
    return shutil.which("markitdown")


def read_text_with_fallback(path: Path) -> str:
    """Read plain text / CSV with Traditional Chinese encoding fallbacks."""
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "cp950", "big5", "gb18030", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def clean_markdown(text: str) -> str:
    """Deterministic formatting cleanup without altering factual content."""
    # Normalize line endings and remove form-feed characters
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x0c", "\n\n")
    # Strip embedded base64 data URIs that bloat Markdown notes
    text = re.sub(
        r"!\[([^\]]*)\]\(data:image/[^;]+;base64,[A-Za-z0-9+/=\s]+\)",
        lambda m: f"*[圖片：{m.group(1) or '內嵌圖片略'}]*",
        text,
    )
    # Trim trailing whitespace on each line
    lines = [line.rstrip() for line in text.split("\n")]
    text = "\n".join(lines)
    # Collapse 3+ consecutive blank lines into at most 2 newlines
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip() + "\n"


def run_markitdown(src: Path, markitdown_bin: Optional[str]) -> Optional[str]:
    """Attempt conversion via markitdown CLI."""
    if not markitdown_bin:
        return None
    try:
        proc = subprocess.run(
            [markitdown_bin, str(src)],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout
    except (subprocess.SubprocessError, OSError):
        pass
    return None


def libreoffice_convert(src: Path, target_ext: str, out_dir: Path, soffice: str) -> Optional[Path]:
    """Convert a file using LibreOffice headless with an isolated temp user profile."""
    profile_dir = out_dir / "lo_profile"
    profile_dir.mkdir(parents=True, exist_ok=True)
    profile_uri = profile_dir.resolve().as_uri()
    cmd = [
        soffice,
        f"-env:UserInstallation={profile_uri}",
        "--headless",
        "--norestore",
        "--convert-to",
        target_ext,
        "--outdir",
        str(out_dir),
        str(src),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if proc.returncode != 0:
            return None
    except (subprocess.SubprocessError, OSError):
        return None

    expected = out_dir / f"{src.stem}.{target_ext}"
    if expected.is_file():
        return expected
    # Fallback: pick first file matching extension
    matches = sorted(out_dir.glob(f"*.{target_ext}"))
    return matches[0] if matches else None


def html_to_markdown(html_text: str) -> str:
    """Convert HTML to clean Markdown using markdownify/BeautifulSoup if available, else stdlib fallback."""
    try:
        from bs4 import BeautifulSoup
        from markdownify import markdownify as md_convert

        soup = BeautifulSoup(html_text, "html.parser")
        for tag in soup(["script", "style", "meta", "link"]):
            tag.decompose()
        for img in soup.find_all("img"):
            src = img.get("src", "")
            if src.startswith("data:image/"):
                alt = img.get("alt", "").strip()
                img.replace_with(f" [圖片：{alt or '內嵌圖片略'}] ")
        # Convert HTML tables directly to valid GFM tables so Obsidian always renders them cleanly
        table_placeholders: dict[str, str] = {}
        for idx, tbl in enumerate(soup.find_all("table")):
            rows: list[list[str]] = []
            for tr in tbl.find_all("tr"):
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if any(cells):
                    rows.append(cells)
            if rows:
                token = f"VFI_TABLE_PLACEHOLDER_{idx}_TOKEN"
                table_placeholders[token] = "\n\n" + render_md_table(rows) + "\n\n"
                tbl.replace_with(soup.new_string(f"\n\n{token}\n\n"))
        converted = md_convert(str(soup), heading_style="ATX", bullets="-")
        for token, md_tbl in table_placeholders.items():
            converted = converted.replace(token, md_tbl)
            # markdownify may escape underscores in placeholder tokens
            converted = converted.replace(token.replace("_", "\\_"), md_tbl)
        return clean_markdown(converted)
    except ImportError:
        # Pure stdlib fallback
        cleaned = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", html_text, flags=re.S | re.I)
        cleaned = re.sub(r"<br\s*/?>", "\n", cleaned, flags=re.I)
        cleaned = re.sub(r"</(p|div|tr|li|h[1-6])>", "\n", cleaned, flags=re.I)
        cleaned = re.sub(r"<[^>]+>", "", cleaned)
        return clean_markdown(html.unescape(cleaned))


def render_md_table(rows: list[list[str]]) -> str:
    """Render a 2D list of strings as a GFM Markdown table."""
    if not rows:
        return ""
    max_cols = max(len(r) for r in rows)
    if max_cols == 0:
        return ""
    norm = [
        [cell.replace("\n", " ").replace("|", "\\|").strip() for cell in r]
        + [""] * (max_cols - len(r))
        for r in rows
    ]
    header = norm[0]
    sep = ["---"] * max_cols
    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(sep) + " |",
    ]
    for row in norm[1:]:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def convert_csv_tsv(src: Path, delimiter: str = ",") -> str:
    text = read_text_with_fallback(src)
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    rows = [row for row in reader if any(cell.strip() for cell in row)]
    if not rows:
        return ""
    return clean_markdown(f"# {src.stem}\n\n{render_md_table(rows)}")


def extract_pptx_xml(pptx_path: Path) -> str:
    """Pure-stdlib PPTX extractor: slides, titles, bullets, tables, and speaker notes."""
    ns_a = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    ns_p = "{http://schemas.openxmlformats.org/presentationml/2006/main}"

    def slide_num(name: str) -> int:
        m = re.search(r"slide(\d+)\.xml$", name)
        return int(m.group(1)) if m else 0

    output_parts = [f"# {pptx_path.stem}"]
    with zipfile.ZipFile(pptx_path, "r") as zf:
        slide_files = sorted(
            [n for n in zf.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)],
            key=slide_num,
        )
        for idx, sfile in enumerate(slide_files, start=1):
            root = ET.fromstring(zf.read(sfile))
            slide_title = ""
            body_lines: list[str] = []
            tables_md: list[str] = []

            for sp in root.findall(f".//{ns_p}sp"):
                ph = sp.find(f".//{ns_p}ph")
                ph_type = ph.attrib.get("type", "") if ph is not None else ""
                paragraphs = []
                for p in sp.findall(f".//{ns_a}p"):
                    p_text = "".join(t.text or "" for t in p.findall(f".//{ns_a}t")).strip()
                    if p_text:
                        ppr = p.find(f"{ns_a}pPr")
                        lvl = int(ppr.attrib.get("lvl", "0")) if ppr is not None else 0
                        paragraphs.append((lvl, p_text))
                if not paragraphs:
                    continue
                if ph_type in ("title", "ctrTitle") and not slide_title:
                    slide_title = " ".join(text for _, text in paragraphs)
                else:
                    for lvl, p_text in paragraphs:
                        indent = "  " * lvl
                        body_lines.append(f"{indent}- {p_text}")

            # Extract tables inside slides
            for tbl in root.findall(f".//{ns_a}tbl"):
                t_rows: list[list[str]] = []
                for tr in tbl.findall(f"{ns_a}tr"):
                    row_cells: list[str] = []
                    for tc in tr.findall(f"{ns_a}tc"):
                        cell_text = " ".join(
                            "".join(t.text or "" for t in p.findall(f".//{ns_a}t")).strip()
                            for p in tc.findall(f".//{ns_a}p")
                        ).strip()
                        row_cells.append(cell_text)
                    if any(row_cells):
                        t_rows.append(row_cells)
                if t_rows:
                    tables_md.append(render_md_table(t_rows))

            # Speaker notes if present
            notes_file = f"ppt/notesSlides/notesSlide{idx}.xml"
            notes_lines: list[str] = []
            if notes_file in zf.namelist():
                nroot = ET.fromstring(zf.read(notes_file))
                for sp in nroot.findall(f".//{ns_p}sp"):
                    ph = sp.find(f".//{ns_p}ph")
                    ph_type = ph.attrib.get("type", "") if ph is not None else ""
                    if ph_type == "body":
                        for p in sp.findall(f".//{ns_a}p"):
                            ntext = "".join(t.text or "" for t in p.findall(f".//{ns_a}t")).strip()
                            if ntext:
                                notes_lines.append(ntext)

            heading = f"## Slide {idx}" + (f"：{slide_title}" if slide_title else "")
            section = [heading]
            if body_lines:
                section.append("\n".join(body_lines))
            if tables_md:
                section.extend(tables_md)
            if notes_lines:
                section.append("> **講者備註**：" + " ".join(notes_lines))
            output_parts.append("\n\n".join(section))

    return clean_markdown("\n\n".join(output_parts))


def extract_docx_xml(docx_path: Path) -> str:
    """Pure-stdlib DOCX fallback extractor (paragraphs, headings, tables)."""
    ns_w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    parts: list[str] = []
    with zipfile.ZipFile(docx_path, "r") as zf:
        root = ET.fromstring(zf.read("word/document.xml"))
        body = root.find(f"{ns_w}body")
        if body is None:
            return ""
        for child in body:
            if child.tag == f"{ns_w}p":
                text = "".join(t.text or "" for t in child.findall(f".//{ns_w}t")).strip()
                if not text:
                    continue
                pstyle = child.find(f".//{ns_w}pStyle")
                val = pstyle.attrib.get(f"{ns_w}val", "") if pstyle is not None else ""
                m = re.match(r"Heading(\d)", val, flags=re.I)
                if m:
                    level = min(int(m.group(1)), 6)
                    parts.append(f"{'#' * level} {text}")
                else:
                    parts.append(text)
            elif child.tag == f"{ns_w}tbl":
                rows: list[list[str]] = []
                for tr in child.findall(f"{ns_w}tr"):
                    row = []
                    for tc in tr.findall(f"{ns_w}tc"):
                        cell = " ".join(
                            "".join(t.text or "" for t in p.findall(f".//{ns_w}t")).strip()
                            for p in tc.findall(f"{ns_w}p")
                        ).strip()
                        row.append(cell)
                    if any(row):
                        rows.append(row)
                if rows:
                    parts.append(render_md_table(rows))
    return clean_markdown("\n\n".join(parts))


def extract_spreadsheet_html(html_text: str, stem: str) -> str:
    """Extract multi-sheet LibreOffice Calc HTML into clean Markdown tables."""
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        return html_to_markdown(html_text)

    soup = BeautifulSoup(html_text, "html.parser")
    tables = soup.find_all("table")
    if not tables:
        return html_to_markdown(html_text)

    # LibreOffice Calc HTML places sheet names in <a name="table0"> / <h1> or header links
    sheet_names = [h.get_text(strip=True) for h in soup.find_all(["h1", "h2"]) if h.get_text(strip=True)]
    parts = [f"# {stem}"]
    for idx, tbl in enumerate(tables):
        rows: list[list[str]] = []
        for tr in tbl.find_all("tr"):
            cells = [td.get_text(" ", strip=True) for td in tr.find_all(["th", "td"])]
            if any(cells):
                rows.append(cells)
        if not rows:
            continue
        title = sheet_names[idx] if idx < len(sheet_names) else f"工作表 {idx + 1}"
        parts.append(f"## {title}\n\n{render_md_table(rows)}")
    return clean_markdown("\n\n".join(parts))


def convert_file(src: Path, vault_root: Optional[Path] = None) -> tuple[str, str, list[str]]:
    """
    Convert src to Markdown.
    Returns (markdown_content, method_used, warnings).
    """
    ext = src.suffix.lower()
    warnings: list[str] = []
    markitdown_bin = find_markitdown_bin(vault_root)
    soffice = find_soffice()

    # 1. Plain text / Markdown
    if ext in (".md", ".markdown", ".txt"):
        return clean_markdown(read_text_with_fallback(src)), "direct-text", warnings

    # 2. CSV / TSV
    if ext == ".csv":
        return convert_csv_tsv(src, ","), "stdlib-csv", warnings
    if ext == ".tsv":
        return convert_csv_tsv(src, "\t"), "stdlib-tsv", warnings

    # 3. HTML
    if ext in (".html", ".htm"):
        return html_to_markdown(read_text_with_fallback(src)), "html-to-md", warnings

    # 4. PDF
    if ext == ".pdf":
        md = run_markitdown(src, markitdown_bin)
        if md is not None:
            cleaned = clean_markdown(md)
            if len(cleaned.strip()) < 40:
                warnings.append("PDF 擷取文字極少，可能為掃描圖片檔（需先進行 OCR 辨識）。")
            return cleaned, "markitdown-pdf", warnings
        # Fallback to pdfplumber if installed in current python
        try:
            import pdfplumber

            pages = []
            with pdfplumber.open(str(src)) as pdf:
                for i, page in enumerate(pdf.pages, start=1):
                    txt = (page.extract_text() or "").strip()
                    if txt:
                        pages.append(f"<!-- Page {i} -->\n{txt}")
            cleaned = clean_markdown("\n\n".join(pages))
            if len(cleaned.strip()) < 40:
                warnings.append("PDF 擷取文字極少，可能為掃描圖片檔（需先進行 OCR 辨識）。")
            return cleaned, "pdfplumber", warnings
        except ImportError as exc:
            raise RuntimeError(
                "無法轉換 PDF：找不到 markitdown 或 pdfplumber。請安裝 pip install 'markitdown[pdf]'。"
            ) from exc

    # 5. Presentations (.pptx, .ppt, .odp)
    if ext in (".pptx", ".ppt", ".odp"):
        if ext == ".pptx":
            md = run_markitdown(src, markitdown_bin)
            if md is not None:
                return clean_markdown(md), "markitdown-pptx", warnings
            return extract_pptx_xml(src), "stdlib-pptx-xml", warnings
        # .ppt / .odp -> convert to .pptx via LibreOffice, then extract
        if soffice:
            with tempfile.TemporaryDirectory(prefix="vault_imp_") as tmp:
                converted = libreoffice_convert(src, "pptx", Path(tmp), soffice)
                if converted:
                    md = run_markitdown(converted, markitdown_bin)
                    if md is not None:
                        return clean_markdown(md), "libreoffice+markitdown", warnings
                    return extract_pptx_xml(converted), "libreoffice+pptx-xml", warnings
        raise RuntimeError(
            f"無法轉換 {ext} 簡報：需要 LibreOffice (soffice) 進行格式轉換。"
        )

    # 6. Spreadsheets (.xlsx, .xls, .ods)
    if ext in (".xlsx", ".xls", ".ods"):
        if ext in (".xlsx", ".xls"):
            md = run_markitdown(src, markitdown_bin)
            if md is not None:
                return clean_markdown(md), "markitdown-spreadsheet", warnings
        if soffice:
            with tempfile.TemporaryDirectory(prefix="vault_imp_") as tmp:
                converted_html = libreoffice_convert(src, "html", Path(tmp), soffice)
                if converted_html:
                    html_text = read_text_with_fallback(converted_html)
                    return (
                        extract_spreadsheet_html(html_text, src.stem),
                        "libreoffice-html-table",
                        warnings,
                    )
        raise RuntimeError(
            f"無法轉換 {ext} 試算表：需要 LibreOffice (soffice) 或 pip install 'markitdown[xlsx,xls]'。"
        )

    # 7. Word / OpenDocument / RTF (.docx, .doc, .odt, .rtf)
    if ext in (".docx", ".doc", ".odt", ".rtf"):
        if ext == ".docx":
            md = run_markitdown(src, markitdown_bin)
            if md is not None:
                return clean_markdown(md), "markitdown-docx", warnings
        # Try LibreOffice -> HTML -> Markdown (preserves headings, lists, tables cleanly for .doc/.docx/.odt/.rtf)
        if soffice:
            with tempfile.TemporaryDirectory(prefix="vault_imp_") as tmp:
                converted_html = libreoffice_convert(src, "html", Path(tmp), soffice)
                if converted_html:
                    html_text = read_text_with_fallback(converted_html)
                    return html_to_markdown(html_text), "libreoffice-html-md", warnings
        # Try pandoc
        pandoc = shutil.which("pandoc")
        if pandoc and ext in (".docx", ".odt", ".rtf"):
            proc = subprocess.run(
                [pandoc, str(src), "-t", "gfm", "--wrap=none"],
                capture_output=True,
                text=True,
                timeout=120,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return clean_markdown(proc.stdout), "pandoc", warnings
        # Try macOS textutil
        textutil = shutil.which("textutil")
        if textutil:
            with tempfile.TemporaryDirectory(prefix="vault_imp_") as tmp:
                out_html = Path(tmp) / f"{src.stem}.html"
                proc = subprocess.run(
                    [textutil, "-convert", "html", "-output", str(out_html), str(src)],
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
                if proc.returncode == 0 and out_html.is_file():
                    return html_to_markdown(read_text_with_fallback(out_html)), "macos-textutil", warnings
        # Final fallback for .docx: pure stdlib XML
        if ext == ".docx":
            return extract_docx_xml(src), "stdlib-docx-xml", warnings
        raise RuntimeError(
            f"無法轉換 {ext} 文件：需要 LibreOffice (soffice)、pandoc 或 markitdown[docx]。"
        )

    raise RuntimeError(f"不支援的檔案格式：{ext}")


def is_ignored_file(path: Path) -> bool:
    """Skip hidden files, OS metadata, and Office/LibreOffice temp lock files."""
    name = path.name
    return (
        name.startswith(".")
        or name.startswith("~$")
        or name.startswith(".~lock.")
        or name == "Thumbs.db"
    )


def convert_directory(
    src_dir: Path,
    vault_root: Optional[Path],
    output_dir: Optional[Path],
    recursive: bool,
) -> dict:
    """Batch-convert all supported files in a directory."""
    iterator = src_dir.rglob("*") if recursive else src_dir.iterdir()
    files = sorted(p for p in iterator if p.is_file() and not is_ignored_file(p))

    converted_items = []
    skipped_files = []
    failed_files = []

    if output_dir:
        output_dir.mkdir(parents=True, exist_ok=True)

    for f in files:
        rel_str = f.relative_to(src_dir).as_posix()
        ext = f.suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            skipped_files.append({"relative_path": rel_str, "reason": f"不支援的格式 {ext or '(無副檔名)'}"})
            continue
        try:
            md_content, method, warnings = convert_file(f, vault_root)
            out_file: Optional[Path] = None
            if output_dir:
                rel_out = f.relative_to(src_dir).with_suffix(".md")
                out_file = output_dir / rel_out
                out_file.parent.mkdir(parents=True, exist_ok=True)
                out_file.write_text(md_content, encoding="utf-8")
            converted_items.append(
                {
                    "source_path": str(f),
                    "relative_path": rel_str,
                    "source_name": f.name,
                    "extension": ext,
                    "method": method,
                    "char_count": len(md_content),
                    "line_count": md_content.count("\n"),
                    "warnings": warnings,
                    "output_path": str(out_file) if out_file else None,
                    "markdown": None if out_file else md_content,
                }
            )
        except Exception as exc:
            failed_files.append({"source_path": str(f), "relative_path": rel_str, "error": str(exc)})

    return {
        "mode": "directory",
        "source_dir": str(src_dir),
        "recursive": recursive,
        "converted_count": len(converted_items),
        "skipped_count": len(skipped_files),
        "failed_count": len(failed_files),
        "converted": converted_items,
        "skipped_files": skipped_files,
        "failed_files": failed_files,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Convert a file or directory of documents, PDFs, spreadsheets, and slides to clean Markdown."
    )
    parser.add_argument("input_path", help="Path to the source file or directory to convert.")
    parser.add_argument(
        "-o",
        "--output",
        help="Optional output Markdown file path (for single file) or output directory (for batch directory).",
    )
    parser.add_argument(
        "-r",
        "--recursive",
        action="store_true",
        help="When input_path is a directory, recursively scan subdirectories.",
    )
    parser.add_argument("--vault", help="Optional Obsidian vault root path (helps locate .venv).")
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output metadata + markdown as JSON instead of raw Markdown.",
    )
    args = parser.parse_args()

    src = Path(args.input_path).expanduser().resolve()
    vault_root = Path(args.vault).expanduser().resolve() if args.vault else None

    if src.is_dir():
        out_dir = Path(args.output).expanduser().resolve() if args.output else None
        result = convert_directory(src, vault_root, out_dir, args.recursive)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(
                f"Directory scan complete: {result['converted_count']} converted, "
                f"{result['skipped_count']} skipped, {result['failed_count']} failed."
            )
            for item in result["converted"]:
                dest = f" -> {item['output_path']}" if item["output_path"] else ""
                print(f"  [OK] {item['relative_path']} ({item['method']}, {item['char_count']} chars){dest}")
                for w in item["warnings"]:
                    print(f"       [WARNING] {w}")
            for sk in result["skipped_files"]:
                print(f"  [SKIP] {sk['relative_path']}: {sk['reason']}")
            for fl in result["failed_files"]:
                print(f"  [FAIL] {fl['relative_path']}: {fl['error']}", file=sys.stderr)
        return 0 if result["failed_count"] == 0 else 2

    if not src.is_file():
        print(f"Error: 找不到檔案或目錄：{src}", file=sys.stderr)
        return 1

    try:
        md_content, method, warnings = convert_file(src, vault_root)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if args.output:
        out_path = Path(args.output).expanduser().resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(md_content, encoding="utf-8")

    if args.json:
        payload = {
            "mode": "file",
            "source_path": str(src),
            "source_name": src.name,
            "extension": src.suffix.lower(),
            "method": method,
            "char_count": len(md_content),
            "line_count": md_content.count("\n"),
            "warnings": warnings,
            "output_path": str(Path(args.output).expanduser().resolve()) if args.output else None,
            "markdown": None if args.output else md_content,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    elif not args.output:
        sys.stdout.write(md_content)
        if warnings:
            for w in warnings:
                print(f"[WARNING] {w}", file=sys.stderr)
    else:
        print(f"Converted via {method} ({len(md_content)} chars) -> {args.output}")
        for w in warnings:
            print(f"[WARNING] {w}", file=sys.stderr)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
