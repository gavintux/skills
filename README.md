# Obsidian Agent Skills (`gavintux/skills`)

> A curated collection of **Agent Skills** for **Obsidian** workflows — multi-format file importing, business card CRM, wikilink expansion, daily inbox synthesis, and low-entropy periodic reviews.
>
> 一套專為 **Obsidian** 知識庫打造的 AI Agent Skills 集合，涵蓋外部文件轉檔匯入、名片拍照建檔、雙向連結詞條擴充、每日收件匣彙整與日／週／月深度復盤，遵循 [Agent Skills](https://agentskills.io/) 開放標準，相容 Claude Code、Gemini CLI、Cursor、Antigravity 等 AI 工具。

---

## 安裝前準備工作 (Getting Started)

在安裝這 5 個 Skills 之前，建議先完成以下三項初始化步驟，讓你的 Obsidian Vault 具備完整的第二大腦目錄結構與 `find-skills` 下載能力。

### 1. 安裝基礎軟體
- 安裝 **Antigravity**（並以你的 Obsidian Vault 資料夾作為工作區開啟）
- 安裝 **[Obsidian](https://obsidian.md/)**（使用 `Cards.base` 建議開啟 Obsidian Bases 功能）
- 確認系統已安裝 **Python 3.9+** 與 **Node.js 18+**（供轉檔腳本與 `npx skills` 使用）

### 2. 初始化 LLM-Wiki 第二大腦架構
在 Antigravity 中開啟你的 Obsidian Vault 後，將以下 Prompt 貼給 Agent 執行，建立標準目錄架構、`agent.md` 權限規範與 `wiki/` 知識庫骨架：

```text
實作完全符合 Karpathy LLM-Wiki (https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f) 理念的第二大腦系統，並完全適配我既有的 Obsidian Vault 目錄架構。

請依照以下具體步驟逐步引導我完成初始化：

【步驟 1：建立完整 Vault 目錄結構】
請檢查並使用 Shell 命令（如 mkdir -p）或檔案工具，在專案目錄下建立以下標準目錄架構（若目錄已存在則保留，僅補齊缺失部分）：
- 00inbox/
- 01專案/DailySummaries/
- 02領域/
- 03資料/raw/
- 03資料/Clippings/
- 04檔案/
- wiki/概念/
- wiki/綜合/
- Daily/
- Notes/
- Templates/
- Attachment/

【步驟 2：建立核心規格檔 agent.md】
在 Vault 根目錄建立包含完整運作規則的 agent.md，明確規範以下核心原則：
1. 目錄權限與邊界：
   - 「讀寫區」：僅限 wiki/（包含 index.md、log.md、概念/、綜合/）。Agent 的所有百科生成、改寫與索引更新皆發生在此。
   - 「受質輸入區（Ingest Sources）」：00inbox/、03資料/raw/、03資料/Clippings/、Daily/、Notes/。
   - 「嚴格唯讀」：03資料/raw/ 與 03資料/Clippings/ 保存原始文本，Agent 絕不修改或覆寫。01專案/ 與 02領域/ 除非我明確指示，否則不隨意變更。
2. 知識注入（Ingest）規範：
   - 拒絕全文搬運：提煉出核心定義、邏輯架構與概念本質，濃縮比率維持在原文 10%～25%。
   - 增量綜合（Incremental Synthesis）：處理新內容時，先比對 wiki/ 既有條目；若存在則以「增量整合」更新，嚴禁無預警覆蓋舊有脈絡；若不存在則新建條目。
   - 衝突避讓：若 Notes/ 目錄中已存在同名個人筆記，則以 Notes/ 優先，wiki/ 應以雙向連結直接引用，避免在 wiki/概念/ 產生同名分裂檔案。
   - 溯源規範：所有在 wiki/ 產生的條目，YAML Frontmatter 必須包含 sources: [指向 03資料/、00inbox/ 或 Daily/ 的雙向連結]、updated 日期與 categories: wiki。
   - 連結語法：內文一律採用 Obsidian 標準雙向連結語法 [[條目名稱]]。

【步驟 3：初始化 wiki/ 基礎檔案】
在 wiki/ 目錄下建立初始骨架：
1. wiki/index.md：作為全域知識地圖（MOC），建立主題分類架構（如教育領導、系統思考、資訊科技、生態觀察、個人修持等，可依個人領域調整），並保留動態條目索引區。
2. wiki/log.md：建立變更日誌格式（包含日期、操作類型、來源檔案路徑、新增/更新之 Wiki 條目摘要）。

【步驟 4：資料注入（Ingest）實戰示範】
模擬一個真實情境：假設 03資料/Clippings/ 下有一篇長文剪藏，展示完整的注入流程：
1. 讀取並提煉核心觀點。
2. 在 wiki/概念/ 或 wiki/綜合/ 生成結構化條目（展示包含 YAML 溯源、[[雙向連結]] 的完整 Markdown 格式）。
3. 展示如何自動將該條目註冊回 wiki/index.md。
4. 展示在 wiki/log.md 寫入該次操作紀錄。

請確認以上架構，並從「步驟 1：建立完整 Vault 目錄結構」開始執行指令並提供逐步輸出。從現在起，每一次互動皆受此 agent.md 規範約束。
```

### 3. 安裝 `find-skills`
在 Antigravity 的 Agent 對話框中輸入：

```text
到 skills.sh 網站幫我下載 find-skills (到目前資料夾)
```

> 亦可於終端機直接安裝：`npx skills add vercel-labs/skills@find-skills`

---

## 安裝這 5 個 Skills (Installation)

完成上方準備工作後，可使用以下任一方式安裝本倉庫的 Skills：

### 方式 A：在 Antigravity Agent 中透過 `find-skills` 安裝
直接對 Agent 輸入：

```text
幫我從 gavintux/skills 安裝這 5 個 Obsidian skills 到目前資料夾
```

### 方式 B：透過終端機 [Skills CLI (`npx skills`)](https://skills.sh/) 一鍵安裝

```bash
# 列出本倉庫所有可用 Skills
npx skills add gavintux/skills --list

# 互動式安裝本倉庫 Skills
npx skills add gavintux/skills

# 全域安裝單一 Skill（範例）
npx skills add gavintux/skills --skill vault-file-importer -g
npx skills add gavintux/skills --skill obsidian-import-card -g
npx skills add gavintux/skills --skill obsidian-wikilink-expander -g
npx skills add gavintux/skills --skill obsidian-daily-review -g
npx skills add gavintux/skills --skill obsidian-review -g
```

> 亦可透過 `npx skills find` 搜尋：
> ```bash
> npx skills find obsidian --owner gavintux
> ```

---

## 收錄 Skills 一覽 (Included Skills)

| Skill | 功能簡介 | 主要特色 | 適用情境 |
| :--- | :--- | :--- | :--- |
| **[`vault-file-importer`](./skills/vault-file-importer/SKILL.md)** | 外部文件／資料夾轉檔匯入 Obsidian | 支援 PDF、DOC/DOCX、ODT、RTF、XLS/XLSX/ODS/CSV、PPT/PPTX/ODP、HTML；**動態偵測目標 Vault 屬性與範本**，忠實轉檔不改寫原文 | 匯入會議紀錄、研習講義、公文、簡報與批次資料夾 |
| **[`obsidian-import-card`](./skills/obsidian-import-card/SKILL.md)** | 名片照片辨識與人脈管理 | 多模態辨識單張／雙面／批次名片照（支援 iPhone HEIC）；自動偵測重複聯絡人並轉為「再次見面」紀錄；附 Obsidian Bases (`Cards.base`) | 手機拍名片同步收件匣、電腦批次建檔、人脈互動追蹤 |
| **[`obsidian-wikilink-expander`](./skills/obsidian-wikilink-expander/SKILL.md)** | 雙向連結詞條與空白筆記自動擴充 | 掃描筆記中未建立的 `[[Wikilinks]]` 或空白檔，全庫防重檢查後依類別（書名、作者、人物、景點、地點、狀態、概念等）套用範本建檔 | 快速補齊原子筆記與未建檔的雙向連結概念卡 |
| **[`obsidian-daily-review`](./skills/obsidian-daily-review/SKILL.md)** | 每日收件匣靈感與語音隨記彙整 | 掃描 `00inbox/` 當日或指定日期筆記，分類提煉、標註 SOP 候選與 1–3 項高槓桿行動，支援同日增量追加與安全封存 | 每日清空 Inbox、整理語音轉文字碎片靈感 |
| **[`obsidian-review`](./skills/obsidian-review/SKILL.md)** | 日／週／月週期閉環復盤 | 整合 Obsidian Vault 變更筆記與選用的 Google Calendar / Tasks，依收穫心態、一事深盤、3 日滯留待辦斷捨離原則生成精煉復盤 | 每日晚間復盤、每週／每月回顧與行動校準 |

---

## 各 Skill 快速使用指南 (Quick Start)

### 1. `vault-file-importer` — 外部檔案轉檔匯入

不綁定特定 Vault 結構，執行時會自動掃描你的 `.obsidian/types.json`、`Templates/` 與資料夾架構，寫入前會顯示預覽供確認。

- **觸發指令範例**：
  - `匯入 ~/Downloads/會議記錄.docx`
  - `匯入 ~/Downloads/研習簡報.pptx`
  - `匯入 ~/Downloads/專案資料夾 所有檔案`
- **內建起始範本**：若你的 Vault `Templates/` 尚未建立範本，[`skills/vault-file-importer/assets/templates/`](./skills/vault-file-importer/assets/templates/) 附帶 8 份標準範本（Meeting、Conference、Conference Session、Event、Clipping、Project、NoteTemplate、spark）可直接沿用或複製至 Vault。
- **環境需求**：Python 3（內建腳本採純標準函式庫；進階格式轉檔可選裝 LibreOffice / `markitdown[all]` / `pandoc`，詳見 [`skills/vault-file-importer/references/format-conversion.md`](./skills/vault-file-importer/references/format-conversion.md)）。

### 2. `obsidian-import-card` — 名片辨識與人脈管理

支援手機拍照同步至收件匣（`00inbox/cards/`）或直接匯入電腦圖片，並內附 Obsidian Bases 多維檢視設定。

- **觸發指令範例**：
  - `處理收件匣名片`
  - `匯入名片 ~/Downloads/card_front.heic ~/Downloads/card_back.heic`
  - `匯入名片 ~/Downloads/名片資料夾/`
  - `記錄再次見面：今天和王大明開會討論專案進度`
- **初始化資產**：將 [`skills/obsidian-import-card/assets/`](./skills/obsidian-import-card/assets/) 內的 `Card Template.md`、`Cards.base`、`Meetings.base` 與 `00人脈名片總覽.md` 複製到你的 Vault 對應目錄即可開箱使用。
- **詳細說明**：見 [`skills/obsidian-import-card/README.md`](./skills/obsidian-import-card/README.md)。

### 3. `obsidian-wikilink-expander` — 雙向連結詞條擴充器

掃描目標筆記中的所有 `[[雙向連結]]`（自動去除別名與錨點），排除 Vault 內已存在的同名筆記後，自動判斷實體類別並套用對應範本建立原子筆記。

- **觸發指令範例**：
  - `解釋 @某篇筆記.md`
  - `解釋 某篇筆記.md`
  - `expand wikilinks in Note.md`
- **內建範本與 Bases**：位於 [`skills/obsidian-wikilink-expander/templates/`](./skills/obsidian-wikilink-expander/templates/)，包含 Book、Author、People、Trip、Attraction、Place、States、Nouns 等 8 種範本，以及 `Bases/Books.base` 與 `Bases/Meetings.base`（若 Vault 的 `Templates/` 已有同名範本則優先使用）。

### 4. `obsidian-daily-review` — 每日收件匣靈感彙整

掃描 Vault 收件匣（預設 `00inbox/`）中符合指定日期的 Markdown 筆記，產出結構化彙整並將原始筆記安全封存至 `_archive/YYYY-MM/`，支援同日多次增量追加。

- **觸發指令範例**：
  - `彙整今日` / `整理今日靈感` / `daily review`
  - `彙整 2026-12-01` / `整理昨天`
- **獨立 CLI 腳本**：
  ```bash
  python3 skills/obsidian-daily-review/scripts/process_inbox.py --vault "/path/to/your/vault" --date 2026-12-01 --dry-run
  ```

### 5. `obsidian-review` — 日／週／月週期閉環復盤

結合 Vault 近期異動筆記、前 3 期復盤紀錄與選用的 Google Calendar / Tasks，產出 3 分鐘可讀完的結構化復盤日誌；執行日復盤時會自動先串接 `obsidian-daily-review` 處理未彙整的收件匣筆記。

- **觸發指令範例**：
  - 日誌：`復盤` / `復盤今日` / `復盤 2026-12-01`
  - 週誌：`復盤本週` / `復盤週誌 2026-W49`
  - 月誌：`復盤本月` / `復盤月誌 2026-12`
- **內建範本與 Base**：位於 [`skills/obsidian-review/assets/`](./skills/obsidian-review/assets/)（包含 `Daily-Review.md`、`Weekly-Review.md`、`Monthly-Review.md` 與 `Review.base`；若 Vault 已有 `Templates/Journal/*.md` 則自動優先採用）。
- **選用整合（Google Calendar & Tasks）**：
  ```bash
  python3 -m venv skills/obsidian-review/scripts/.venv
  skills/obsidian-review/scripts/.venv/bin/pip install -r skills/obsidian-review/scripts/requirements.txt
  # 放入自行申請的 Google OAuth 桌面憑證 credentials.json 後執行：
  skills/obsidian-review/scripts/.venv/bin/python skills/obsidian-review/scripts/fetch_google_data.py --reauth
  ```
  > 切勿將個人 `credentials.json` 或 `token.json` 提交至公開倉庫。

---

## 客製化與建議 Vault 結構 (Customization)

本倉庫中的部分 Skill 預設遵循 **PARA + 統一小寫英文屬性** 的 Obsidian 慣例（亦可透過環境變數 `OBSIDIAN_VAULT` 或修改對應 `SKILL.md` 彈性調整）：

```text
YourVault/
├── agent.md                  # LLM-Wiki 運作規則與目錄權限規格
├── 00inbox/                  # 收件匣（obsidian-daily-review / obsidian-import-card 使用）
│   ├── cards/                # 手機名片拍照收件匣
│   └── _archive/             # 自動封存區
├── 01專案/
│   └── DailySummaries/       # obsidian-daily-review 輸出位置
├── 02領域/
│   └── 人脈名片/              # obsidian-import-card 輸出位置
├── 03資料/
│   ├── raw/                  # 原始素材（LLM-Wiki 唯讀輸入區）
│   └── Clippings/            # 網頁剪藏（LLM-Wiki 唯讀輸入區）
├── 04檔案/                   # 封存專案與歷史資料
├── wiki/
│   ├── index.md              # LLM-Wiki 全域知識地圖（MOC）
│   ├── log.md                # LLM-Wiki 變更日誌
│   ├── 概念/                  # 概念條目
│   └── 綜合/                  # 跨主題綜合條目
├── Daily/                    # 每日筆記
├── Notes/                    # 原子筆記與復盤日誌輸出位置
├── Templates/                # 自訂筆記範本與 Bases 視圖
└── Attachment/cards/         # 名片圖片歸檔位置
```

---

## 倉庫結構 (Repository Layout)

```text
skills/
├── obsidian-daily-review/       # 每日收件匣靈感彙整
├── obsidian-import-card/        # 名片照片辨識與人脈管理
├── obsidian-review/             # 日／週／月週期閉環復盤
├── obsidian-wikilink-expander/  # 雙向連結詞條與空白筆記擴充
└── vault-file-importer/         # 多格式外部檔案轉檔匯入
```

---

## 環境需求 (Prerequisites)

- **Obsidian**（使用 `Cards.base` 需支援 Obsidian Bases 功能）
- **Python 3.9+**（多數腳本僅使用標準函式庫）
- **Node.js 18+**（用於執行 `npx skills` CLI）
- 任一相容 Agent Skills 的 AI 工具（Claude Code、Gemini CLI、Cursor、Antigravity 等）

---

## 授權條款 (License)

本專案採用 [MIT License](./LICENSE) 釋出，歡迎自由使用、改作與分享。

---

## 📮 聯絡與贊助 (Support)

如果您喜歡這組 Obsidian Skills，歡迎透過以下方式聯繫作者或給予支持：

* **作者**: Linkc
* **個人網站**: [Linkc Portal](https://gavintux.github.io/yi/)
* **Blog**: [Linkc's Blog](https://2blog.ilc.edu.tw/linkc/)

<a href="https://www.buymeacoffee.com/gavintux" target="_blank"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me A Coffee" style="height: 60px !important;width: 217px !important;" ></a>
