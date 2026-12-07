---
name: obsidian-wikilink-expander
description: Expand unresolved [[wikilinks]] and empty Markdown notes in an Obsidian vault into structured atomic notes using customizable entity templates (books, authors, people, trips, attractions, places, states, and concepts), with full-vault duplicate detection and safe read/write boundaries. 專門負責在 Obsidian Vault 中展開未建立的雙向連結（[[詞彙]]）或填補空白筆記，全庫存在性檢查防重後套用對應範本建立原子筆記；當使用者輸入「解釋 @xxx.md」「展開雙向連結」「expand wikilinks」時啟用。
---

# Obsidian Wikilink Expander（雙向連結擴充器）

## 1. 系統定位與共存邊界 (System Scope & Coexistence)

本技能專門負責補齊 Obsidian Vault 中尚未建立的原子概念／名詞卡片，或直接填補空白筆記；若 Vault 同時維護知識百科目錄（如 `/wiki/`），本技能會自動避開既有檔案，互不干擾：

| 模組 | 觸發條件 | 核心職責 | 讀寫權限與目錄 | Frontmatter 規範 |
| :--- | :--- | :--- | :--- | :--- |
| **Vault 既有 `/wiki/`（若存在）** | 既有知識編譯流程 | 維護百科索引與長篇編譯頁面 | 僅由原流程維護，本技能唯讀避讓 | 依該 Vault 既有規範 |
| **Wikilink Expander (`SKILL.md`)** | `解釋 @<file>.md`<br>`解釋 <file>.md`<br>`展開雙向連結` | 補齊筆記中未建立的原子概念／名詞卡片，或直接填補空白筆記 | **僅寫入輸出目錄（預設 `Notes/`）**<br>（若目標為空白檔則回寫原檔） | 嚴格套用所選實體範本，不污染其他系統專用標籤 |

## 2. Trigger Phrases（觸發指令）

* `解釋 @<filename>.md`
* `解釋 <filename>.md`
* `展開雙向連結 <filename>.md`
* `expand wikilinks in <filename>.md`

## 3. Environment Context（環境與路徑參數）

* **Vault Root**: 動態偵測當前工作目錄（或依使用者指定／環境變數 `OBSIDIAN_VAULT` 為準）。
* **Template Source**: 優先查找目標 Vault 的 `Templates/`，若無對應範本則退回使用本技能內建 `templates/`（命名規則為 `<Template Name>.md`；並於 `templates/Bases/` 附帶 `Books.base` 與 `Meetings.base` 供作者與人物範本嵌入檢視）。
* **Output Destination**: 預設 `Notes/`（若目標 Vault 另有慣用原子筆記目錄，依使用者或 Vault 設定調整）。
* **Safe Boundaries**:
  * 嚴禁主動修改或覆蓋任何既有手寫筆記與 `/wiki/` 頁面。
  * 僅允許在輸出目錄建立新筆記，或在原目標檔案確認為**完全空白**時進行回寫。

## 4. Core Execution Workflow（執行流程）

### Step 1：讀取、正規化與全庫存在性檢查

1. **讀取目標檔案**：讀取使用者指定的 Markdown 檔案（若無明確子路徑，先於 Vault 內全文搜尋匹配檔名）。
2. **空白檔案優先處理**：
   * 若目標檔案內容為空（或僅有空白字元）：將目標檔名（去除 `.md`）視為唯一待解釋詞彙，直接跳至 **Step 2**。
   * 完成後將生成內容**回寫至該空白原檔案路徑**，終止流程。
3. **雙向連結提取與正規化**：
   * 若檔案有內文，掃描所有 `[[...]]` 雙向連結。
   * **別名去除**：`[[目標詞彙|顯示文字]]` → 提取 `目標詞彙`。
   * **標題錨點去除**：`[[目標詞彙#章節標題]]` → 提取 `目標詞彙`。
   * **區塊錨點去除**：`[[目標詞彙^區塊ID]]` → 提取 `目標詞彙`。
   * **過濾無效連結**：略過純錨點（如 `[[#章節]]`）、空連結（`[[]]`）及圖片／附件等非概念性資源連結。
   * 對提取出的目標詞彙進行去重（保留首次出現順序）。
4. **全庫存在性檢查（避免重複建檔）**：
   * 檢索整個 Vault 內是否已存在同名 `.md` 檔案（涵蓋所有資料夾，含 `Notes/`、`/wiki/`、PARA 資料夾等）：
     * **若已存在於 Vault**：**跳過該詞彙**，嚴禁覆蓋既有筆記。
     * **若全庫皆不存在**：列入「待建立清單」，依序進入 **Step 2**。

### Step 2：類別判斷、模板對應與撰寫視角

針對待建立清單中的詞彙，判斷其最貼切之分類，套用對應的範本（`Templates/<Template Name>.md` 或內建 `templates/<Template Name>.md`）與視角。遇到複合特徵時依序判定：

1. **書名（Books）** → `Book Template`
   * **判定**：專書、書籍、著作出版品。
   * **視角**：梳理核心論點／故事主軸、關鍵架構與閱讀啟發；保留範本的 Frontmatter 與結構。
2. **作者（Authors）** → `Author Template`
   * **判定**：明確以著作、出版、文學創作或思想論著為主的人物（優先於一般人名）。
   * **視角**：整理寫作風格、代表作與核心觀點。
3. **人名（People）** → `People Template`
   * **判定**：導師、專家學者、合作對象、歷史人物、各領域代表人物（非專注寫作者）。
   * **視角**：背景經歷、核心貢獻與啟發。
4. **旅程／行程（Trips）** → `Trip Template`
   * **判定**：多日行程、特定旅行主題企劃、移動路線規劃。
   * **視角**：行程節奏、亮點動線、時地安排與實用行前建議。
5. **旅遊景點（Attractions）** → `Attraction Template`
   * **判定**：具體參訪地點、地標園區、觀光景點、特定場館。
   * **視角**：旅遊體驗視角，提供現場亮點、造訪 Tips、交通與實地感受。
6. **地名（Places）** → `Place Template`
   * **判定**：城市、國家、行政區、歷史街區、建築本體或具文化空間之宏觀場所。
   * **視角**：地理位置、文化歷史脈絡、代表風貌；填寫 `address`、`architect`、`coordinates` 等欄位（無明確資訊則留空）。
7. **狀態描述（States）** → `States Template`
   * **判定**：身心感受、心理狀態、工作／生活模式、情境氛圍（如「心流」、「資訊焦慮」、「倦怠」）。
   * **視角**：領域專家視角，剖析狀態特徵、成因、觸發情境與具體調節／因應案例。
8. **名詞（Nouns）** → `Nouns Template`
   * **判定**：通用概念、方法論、專業術語、框架、具體或抽象物件（預設通用分類）。
   * **視角**：概念專家視角，清晰定義本質、運作原理、邊界條件與應用案例。

### Step 3：屬性（Frontmatter）與標籤安全原則

* **嚴格採用實體範本**：直接繼承對應範本中的 YAML 結構，將 `{{date}}`（或 `{{date:YYYY-MM-DD}}`）替換為實際執行日期。
* **維持既有系統隔離**：若 Vault 內另有 `/wiki/` 或特定資料庫標籤體系，不擅自加上該體系專用標籤。
* **事實求是與禁造標籤**：
  * 若範本欄位（如年份、座標、ISBN 等）缺乏確定資訊，**一律留空**，絕不捏造虛假數據。
  * **嚴禁自行發明新標籤**；僅保留範本預設標籤或沿用 Vault 內既有常用標籤。

### Step 4：內容撰寫與知識連結精神

* 遵循原子化筆記（Atomic Notes）與常青筆記（Evergreen Notes）精神：篇幅專注精煉、概念獨立、文字流暢平白。
* **互通雙向連結**：正文中若提及 Vault 內既有的其他概念，自然使用 `[[概念名稱]]` 相互串連，打造有機交織的知識網絡。

## 5. Output Format & Constraints（輸出規範）

* **零冗餘對話**：嚴禁輸出「好的」、「為您整理如下」等開場白或說明客套話。
* **直接輸出成果**：每筆筆記輸出完整的 YAML Frontmatter 與正文。
* **多詞彙批次輸出**：若有多個詞彙需建立，依提取順序連續輸出各篇筆記，並在各篇末尾清楚標註路徑。
* **結尾路徑指令標記**（每篇筆記末尾必須獨立附上）：
  * 新建雙向連結筆記：`Path: Notes/{{TARGET_FILE_NAME}}.md`
  * 空白檔案回寫：`Path: {{ORIGINAL_FILE_PATH}}`
