# 文件格式轉換說明與環境設定

本檔案說明 `scripts/convert_to_md.py` 的支援格式、轉換優先順序、以及將本 Skill 分享給他人時的環境安裝方式。

---

## 1. 支援格式與轉換優先鏈

腳本採「零破壞、多層備援」策略，依環境現有工具自動降級，不強制要求所有工具都安裝：

| 格式類別 | 副檔名 | 第 1 順位 | 第 2 順位（備援） | 第 3 順位（備援） |
| :--- | :--- | :--- | :--- | :--- |
| **PDF** | `.pdf` | `markitdown` | `pdfplumber` | 提示安裝 `markitdown[pdf]` |
| **Word / ODT / RTF** | `.docx`, `.doc`, `.odt`, `.rtf` | `markitdown`（`.docx`） | LibreOffice `--headless` → HTML → `markdownify` | `pandoc` → macOS `textutil` → 純 Python XML（`.docx`） |
| **試算表** | `.xlsx`, `.xls`, `.ods` | `markitdown`（`.xlsx`/`.xls`） | LibreOffice `--headless` → HTML → 多工作表 GFM 表格 | 提示安裝 LibreOffice 或 `markitdown[xlsx,xls]` |
| **CSV / TSV** | `.csv`, `.tsv` | Python 內建 `csv` → GFM 表格 | — | — |
| **簡報** | `.pptx`, `.ppt`, `.odp` | `markitdown`（`.pptx`） | LibreOffice 轉 `.pptx` → 純 Python XML 逐頁提取（含標題、條列、表格、講者備註） | — |
| **網頁 / 純文字** | `.html`, `.htm`, `.txt`, `.md` | `BeautifulSoup` + `markdownify` / 直接讀取（自動偵測 UTF-8 / Big5 / CP950） | 純 Python 標籤清除 | — |

---

## 2. 內建保護機制

- **LibreOffice 獨立暫存 Profile**：呼叫 `soffice` 時一律加上 `-env:UserInstallation=file://<tmpdir>/lo_profile --headless --norestore`，避免在 macOS 沙盒環境或已有 LibreOffice 視窗開啟時卡死。
- **中文舊編碼相容**：讀取 `.txt`、`.csv`、`.tsv` 時依序嘗試 `utf-8-sig` → `utf-8` → `cp950` → `big5` → `gb18030`，避免台灣常見 Big5 檔案亂碼。
- **Base64 圖片清理**：自動將 HTML 轉換產生的巨型 `data:image/...;base64,...` 內嵌字串替換為 `*[圖片：...]*`，避免數百 KB 的雜訊污染 Markdown 筆記。
- **掃描型 PDF 偵測**：若 PDF 轉換後純文字少於 40 字元，會自動在 `warnings` 標示「可能為掃描圖片檔，需先 OCR」。

---

## 3. 分享與環境安裝指南（給其他使用者）

本 Skill 可直接複製整個 `vault-file-importer/` 資料夾到任何 Obsidian Vault 的 `.agents/skills/`（或全域 `~/.gemini/config/skills/`）即可使用。

### 建議環境（涵蓋所有格式）

1. **Python 3.10+**（macOS / Linux / Windows 皆適用）
2. **MarkItDown + HTML 轉換工具**（建議裝在 Vault 根目錄的 `.venv` 中，腳本會自動偵測 `.venv/bin/markitdown`）：
   ```bash
   python3 -m venv .venv
   .venv/bin/pip install 'markitdown[all]'
   ```
   > 若僅需 PDF 與 LibreOffice 搭配，最少安裝 `markitdown[pdf]` 即可（已含 `beautifulsoup4` 與 `markdownify`）。
3. **LibreOffice**（強烈建議安裝，用於 `.doc`、`.odt`、`.ods`、`.odp`、`.ppt`、`.xls` 等舊版與開放文件格式）：
   - macOS：`brew install --cask libreoffice`（腳本自動偵測 `/Applications/LibreOffice.app/Contents/MacOS/soffice`）
   - Ubuntu / Debian：`sudo apt install libreoffice`
   - Windows：安裝 LibreOffice 並將 `soffice.exe` 加入 `PATH`

---

## 4. 常見排錯

| 現象 | 原因與處理 |
| :--- | :--- |
| PDF 轉出空白或只有頁碼 | 來源為掃描圖片型 PDF，無內嵌文字層；須先使用 OCR 工具處理或改由支援視覺讀取的工具轉錄。 |
| `.xlsx` 欄位過多導致表格過寬 | 忠實轉換後保留完整表格；若單一工作表超過數百列，可在預覽階段提醒使用者是否拆分或保留原檔連結。 |
| `.odt` / `.doc` 提示找不到 LibreOffice | 確認已安裝 LibreOffice，或將 `soffice` 加入系統 `PATH`。 |
