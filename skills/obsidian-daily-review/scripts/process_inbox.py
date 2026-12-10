#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Obsidian 每日靈感彙整腳本 (對齊 obsidian-daily-review/SKILL.md v1.6.0)
- 掃描收件匣（預設 00inbox/）根目錄（不含 _archive/）符合 target_date 的 .md 筆記
- 產出或增量追加至輸出目錄（預設 01專案/DailySummaries/{target_date}_Daily_Synthesis.md）
- 驗證產出非空後，安全封存至 <inbox>/_archive/{YYYY-MM}/（重名自動附加 _HHmm，預設絕不丟入 .trash）
- 支援 --vault、--date YYYY-MM-DD、--all、--dry-run、--delete（需顯式指定才移至 .trash）
"""

import argparse
import glob
import json
import os
import re
import shutil
import sys
import urllib.request
from datetime import datetime

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "rule")  # rule | openai | ollama
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3")


def parse_frontmatter(content):
    """解析 YAML frontmatter，回傳 (metadata_dict, body_str)。"""
    metadata = {}
    body = content
    if content.startswith("---"):
        parts = content.split("---", 2)
        if len(parts) >= 3:
            yaml_text = parts[1]
            body = parts[2].strip()
            for line in yaml_text.strip().split("\n"):
                if ":" in line and not line.lstrip().startswith("-"):
                    k, v = line.split(":", 1)
                    metadata[k.strip()] = v.strip().strip('"').strip("'")
    return metadata, body


def scan_inbox_notes(inbox_path, target_date, process_all=False):
    """僅掃描收件匣根目錄（不含 _archive/）符合目標日期之 .md 檔案。"""
    notes = []
    if not os.path.exists(inbox_path):
        print(f"[提示] 找不到收件匣目錄：{inbox_path}")
        return notes

    files = sorted(glob.glob(os.path.join(inbox_path, "*.md")))
    print(f"[掃描] 在 {inbox_path} 根目錄找到 {len(files)} 個 Markdown 檔案（目標日期：{target_date}）。")

    for filepath in files:
        if not os.path.isfile(filepath):
            continue
        filename = os.path.basename(filepath)
        with open(filepath, "r", encoding="utf-8") as f:
            raw_text = f.read()

        meta, body = parse_frontmatter(raw_text)
        note_date = str(meta.get("created") or meta.get("date") or "")
        file_mtime = datetime.fromtimestamp(os.path.getmtime(filepath)).strftime("%Y-%m-%d")

        matches_date = (
            process_all
            or (target_date in filename)
            or (target_date in note_date)
            or (file_mtime == target_date)
        )
        if matches_date:
            stem = os.path.splitext(filename)[0]
            title = meta.get("title") or stem
            notes.append({
                "path": filepath,
                "filename": filename,
                "stem": stem,
                "title": title,
                "date": note_date or file_mtime,
                "content": body if body else raw_text,
            })
            print(f"  -> 納入彙整：{filename}")

    return notes


def build_summary_table(notes):
    """依標準表格格式產生原始筆記摘要。"""
    rows = [
        "| 原筆記檔名 | 分類 | 核心摘要（50字內） | 關鍵標籤 |",
        "| :--- | :--- | :--- | :--- |",
    ]
    for n in notes:
        clean_text = re.sub(r"\s+", " ", n["content"]).strip()
        snippet = (clean_text[:47] + "...") if len(clean_text) > 50 else (clean_text or "（空白內容）")
        snippet = snippet.replace("|", "／")
        category = "生活雜記"
        tag = "#inbox/processed"
        if any(k in clean_text for k in ("專案", "任務", "會議", "進度", "待辦", "企劃", "研習")):
            category = "專案/任務"
            tag = "#project/task"
        elif any(k in clean_text for k in ("思維", "原則", "方法", "反思", "察覺", "AI", "Obsidian")):
            category = "創意/洞見"
            tag = "#inbox/spark"
        rows.append(f"| [[{n['stem']}]] | {category} | {snippet} | {tag} |")
    return "\n".join(rows)


def generate_insights_block(notes, provider="rule", profile_path=None, style_guide_path=None):
    """產生深度洞察、SOP 候選與 1~3 項高槓桿行動。"""
    if provider == "rule":
        titles = "、".join([f"[[{n['stem']}]]" for n in notes[:5]])
        return (
            f"- **核心主題提煉**：本次共收錄 {len(notes)} 則碎片紀錄（{titles}），建議於晚間復盤聚焦最觸動的 1 件事做深盤。\n"
            f"- **關聯網絡延伸**：請於 Obsidian 檢視並串聯至對應專案、領域筆記或既有 `/wiki/` 概念卡片。\n"
            f"- **SOP／原則沉澱候選**：無（如需 AI 語意整理與專名校準，請透過 Agent 執行 `彙整今日` 或指定 `--provider openai/ollama`）。\n",
            "- [ ] **[優先級 - 高]** 檢視上述摘要，挑出 1 則最具槓桿的觀察於晚間 `復盤今日` 中深盤並決定下一步。\n",
        )

    profile_hint = ""
    if profile_path and os.path.exists(profile_path):
        with open(profile_path, "r", encoding="utf-8") as pf:
            profile_hint = pf.read()[:1500]

    style_hint = ""
    if style_guide_path and os.path.exists(style_guide_path):
        with open(style_guide_path, "r", encoding="utf-8") as sf:
            style_hint = sf.read()[:2500]

    ideas_text = "\n\n".join([
        f"### {n['stem']} ({n['date']})\n{n['content']}" for n in notes
    ])
    prompt = f"""你是 Obsidian 每日靈感彙整專家（v1.6.0）。
請參考以下背景詞彙（若有）校準語音同音字（不確定請標註 [待核對]）：
{profile_hint}

請遵守以下個人寫作風格基準（若有；套用「對內個人日誌模式」：完整實名留痕、每條主題限 2~4 句白話短段、先講重點、禁用「賦能／抓手／閉環／蒸餾／定錨」等顧問黑話與連續排比）：
{style_hint}

以下是今日碎片筆記：
---
{ideas_text}
---

請嚴格輸出以下兩個區塊（繁體中文、精簡白話，不加多餘開場白）：
### INSIGHTS
- **核心主題提煉**：...（每條 2~4 句白話短段）
- **關聯網絡延伸**：...（使用 [[雙向連結]]）
- **SOP／原則沉澱候選**：...（若無填「無」）

### ACTIONS
（限 1~3 項高槓桿行動，格式為 `- [ ] **[優先級 - 高/中]** ...`）
"""

    raw_output = ""
    if provider == "openai":
        if not OPENAI_API_KEY:
            raise RuntimeError("未設定 OPENAI_API_KEY 環境變數。")
        req_data = {
            "model": "gpt-4o-mini",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.4,
        }
        req = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions",
            data=json.dumps(req_data).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {OPENAI_API_KEY}",
            },
        )
        with urllib.request.urlopen(req, timeout=60) as res:
            res_json = json.loads(res.read().decode("utf-8"))
            raw_output = res_json["choices"][0]["message"]["content"]
    elif provider == "ollama":
        req_data = {"model": OLLAMA_MODEL, "prompt": prompt, "stream": False}
        req = urllib.request.Request(
            f"{OLLAMA_BASE_URL}/api/generate",
            data=json.dumps(req_data).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=120) as res:
            res_json = json.loads(res.read().decode("utf-8"))
            raw_output = res_json.get("response", "")

    if "### ACTIONS" in raw_output:
        part_ins, part_act = raw_output.split("### ACTIONS", 1)
        part_ins = part_ins.replace("### INSIGHTS", "").strip() + "\n"
        part_act = part_act.strip() + "\n"
        return part_ins, part_act
    return raw_output.strip() + "\n", "- [ ] **[優先級 - 高]** 檢視本次靈感摘要並確認明日最小行動。\n"


def update_frontmatter_counts(existing_text, add_count, updated_date):
    """安全更新既有彙整檔的 YAML Frontmatter（processed_notes_count、run_count、updated）。"""
    if not existing_text.startswith("---"):
        return existing_text, 2

    parts = existing_text.split("---", 2)
    if len(parts) < 3:
        return existing_text, 2

    fm_lines = parts[1].strip("\n").split("\n")
    new_lines = []
    run_count = 1
    found_processed = False
    found_run = False
    found_updated = False

    for line in fm_lines:
        if line.startswith("processed_notes_count:"):
            old_val = int(re.findall(r"\d+", line)[0]) if re.findall(r"\d+", line) else 0
            new_lines.append(f"processed_notes_count: {old_val + add_count}")
            found_processed = True
        elif line.startswith("run_count:"):
            old_run = int(re.findall(r"\d+", line)[0]) if re.findall(r"\d+", line) else 1
            run_count = old_run + 1
            new_lines.append(f"run_count: {run_count}")
            found_run = True
        elif line.startswith("updated:") or line.startswith("last_updated:"):
            new_lines.append(f"updated: {updated_date}")
            found_updated = True
        else:
            new_lines.append(line)

    if not found_updated:
        new_lines.append(f"updated: {updated_date}")
    if not found_processed:
        new_lines.append(f"processed_notes_count: {add_count}")
    if not found_run:
        run_count = 2
        new_lines.append(f"run_count: {run_count}")

    rebuilt = "---\n" + "\n".join(new_lines) + "\n---" + parts[2]
    return rebuilt, run_count


def write_or_append_synthesis(output_dir, notes, target_date, table_md, insights_md, actions_md):
    """情境 A 建立新檔；情境 B 嚴禁覆蓋，採增量追加。"""
    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, f"{target_date}_Daily_Synthesis.md")
    now = datetime.now()
    hhmm = now.strftime("%H:%M")
    today_date = now.strftime("%Y-%m-%d")

    if not os.path.exists(output_path):
        content = f"""---
categories:
  - "[[Journal]]"
type:
  - "[[Daily Summaries]]"
created: {target_date}
updated: {today_date}
description: "{target_date} 每日靈感與語音隨記彙整（共 {len(notes)} 則）"
tags:
  - review/daily
  - inbox/processed
processed_notes_count: {len(notes)}
run_count: 1
---

# 📅 {target_date} 每日靈感彙整

## 💡 原始筆記摘要（第 1 批 · {hhmm}）
{table_md}

## 🧠 深度洞察與關聯矩陣
{insights_md.rstrip()}

## 🚀 高槓桿建議行動（限 1~3 項）
{actions_md.rstrip()}

---
> *本摘要由 Daily Review Agent 自動提煉完成。*
"""
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(content)
        return output_path, 1

    with open(output_path, "r", encoding="utf-8") as f:
        existing = f.read()

    updated_doc, batch_num = update_frontmatter_counts(existing, len(notes), today_date)
    append_block = f"""

## 🔄 第 {batch_num} 批補充彙整（{hhmm}）

### 💡 新增筆記摘要
{table_md}

### 🧠 新增洞察與補充行動
{insights_md.rstrip()}
{actions_md.rstrip()}
"""
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(updated_doc.rstrip() + append_block)
    return output_path, batch_num


def archive_notes(notes, target_date, archive_root, trash_dir, delete_mode=False):
    """驗證後安全封存至 <inbox>/_archive/{YYYY-MM}/（重名自動加 _HHmm）。"""
    hhmm = datetime.now().strftime("%H%M")
    if delete_mode:
        dest_dir = trash_dir
        action_label = "移至垃圾桶"
    else:
        dest_dir = os.path.join(archive_root, target_date[:7])
        action_label = f"安全封存至 _archive/{target_date[:7]}"

    os.makedirs(dest_dir, exist_ok=True)
    for n in notes:
        src = n["path"]
        base = os.path.basename(src)
        dest = os.path.join(dest_dir, base)
        if os.path.exists(dest):
            stem, ext = os.path.splitext(base)
            dest = os.path.join(dest_dir, f"{stem}_{hhmm}{ext}")
        shutil.move(src, dest)
        print(f"[{action_label}] {base} -> {os.path.basename(dest)}")


def main():
    parser = argparse.ArgumentParser(description="Obsidian 每日靈感彙整腳本 (v1.6.0)")
    parser.add_argument(
        "--vault",
        default=os.getenv("OBSIDIAN_VAULT", os.getcwd()),
        help="Obsidian Vault 根目錄（預設讀取 OBSIDIAN_VAULT 環境變數或當前目錄）",
    )
    parser.add_argument("--inbox", default="00inbox", help="收件匣相對路徑（預設 00inbox）")
    parser.add_argument(
        "--output",
        default=os.path.join("01專案", "DailySummaries"),
        help="彙整輸出相對路徑（預設 01專案/DailySummaries）",
    )
    parser.add_argument("--profile", default=None, help="選用：個人背景或專名詞表檔案路徑（供 LLM 校準專名）")
    parser.add_argument(
        "--style-guide",
        default=None,
        help="選用：個人寫作風格憲法路徑（未指定時自動偵測 Vault 內 02領域/AboutMe/Judgment/我的寫作風格憲法.md）",
    )
    parser.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"), help="目標日期 YYYY-MM-DD（預設今日）")
    parser.add_argument("--all", action="store_true", help="彙整收件匣根目錄內所有 .md 筆記")
    parser.add_argument("--provider", default=LLM_PROVIDER, choices=["rule", "openai", "ollama"], help="分析模式（預設 rule）")
    parser.add_argument("--dry-run", action="store_true", help="僅掃描預覽，不寫入也不移動檔案")
    parser.add_argument("--delete", action="store_true", help="刪除模式：將原始筆記移至 .trash（預設為安全封存至 _archive）")
    args = parser.parse_args()

    try:
        datetime.strptime(args.date, "%Y-%m-%d")
    except ValueError:
        print(f"❌ 日期格式錯誤：{args.date}（請使用 YYYY-MM-DD）", file=sys.stderr)
        sys.exit(1)

    vault_path = os.path.abspath(os.path.expanduser(args.vault))
    inbox_dir = os.path.join(vault_path, args.inbox)
    archive_root = os.path.join(inbox_dir, "_archive")
    output_dir = os.path.join(vault_path, args.output)
    trash_dir = os.path.join(vault_path, ".trash")

    notes = scan_inbox_notes(inbox_dir, target_date=args.date, process_all=args.all)
    if not notes:
        print(f"[完成] {args.date} 暫存收件匣內無符合條件的靈感筆記。")
        return

    if args.dry_run:
        target_out = os.path.join(output_dir, f"{args.date}_Daily_Synthesis.md")
        mode_str = "增量追加" if os.path.exists(target_out) else "新建檔案"
        print(f"\n🧪 DRY-RUN 完成：將以「{mode_str}」處理 {len(notes)} 篇筆記至 {target_out}")
        print(f"   完成後預計移至：{'Vault/.trash' if args.delete else f'{args.inbox}/_archive/{args.date[:7]}/'}")
        return

    default_style = os.path.join(vault_path, "02領域", "AboutMe", "Judgment", "我的寫作風格憲法.md")
    style_guide_path = args.style_guide or (default_style if os.path.exists(default_style) else None)

    table_md = build_summary_table(notes)
    insights_md, actions_md = generate_insights_block(
        notes,
        provider=args.provider,
        profile_path=args.profile,
        style_guide_path=style_guide_path,
    )
    output_path, batch_num = write_or_append_synthesis(output_dir, notes, args.date, table_md, insights_md, actions_md)

    if not os.path.exists(output_path) or os.path.getsize(output_path) == 0:
        print("❌ 寫入彙整檔失敗或檔案為空，中止歸檔以保護原始筆記。", file=sys.stderr)
        sys.exit(1)

    archive_notes(notes, target_date=args.date, archive_root=archive_root, trash_dir=trash_dir, delete_mode=args.delete)
    print(f"\n✅ 已完成 {args.date} 靈感彙整（第 {batch_num} 批，本次處理 {len(notes)} 篇）：{output_path}")


if __name__ == "__main__":
    main()
