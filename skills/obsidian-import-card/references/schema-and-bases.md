# Obsidian 名片資料結構、屬性標準與 Base 規格

本文件記錄 `obsidian-import-card` 的完整 Schema、分類規範、`write_card.py` Payload 格式與 `Cards.base` 設計。

---

## 1. 目錄與命名約定

| 項目 | 路徑（相對於 Vault 根目錄） | 命名規則 |
| :--- | :--- | :--- |
| 名片筆記資料夾 | `02領域/人脈名片/` | `<姓名>.md`；若同名同姓為 `<姓名> (<組織簡稱>).md` |
| 名片總覽頁 | `02領域/人脈名片/00人脈名片總覽.md` | 嵌入 `![[Cards.base]]` |
| 名片影像附件 | `Attachment/cards/` | `YYYY-MM-DD_<姓名>_正.jpg`、`YYYY-MM-DD_<姓名>_反.jpg` |
| 手機收件匣 | `00inbox/cards/` | 手機拍照／快速筆記暫存區 |
| 收件匣歸檔區 | `00inbox/_archive/cards/YYYY-MM-DD/` | 處理完成後自動移入，避免誤刪 |
| 名片範本 | `Templates/Card Template.md` | 供手動或系統參考 |
| 名片資料庫 | `Templates/Bases/Cards.base` | Obsidian Bases 多維檢視 |

---

## 2. Frontmatter 屬性完整規格

遵循統一屬性規範（全小寫英文鍵名、`YYYY-MM-DD` 日期、實體與分類採 `[[雙向連結]]` 清單）：

| 鍵名 | `.obsidian/types.json` 型別 | 範例 | 說明 |
| :--- | :--- | :--- | :--- |
| `categories` | `multitext` | `["[[People]]"]` | 固定值，與既有 `People.base` 相容 |
| `type` | `multitext` | `["[[廠商服務]]"]` | 標準人脈分類（雙向連結清單，可複選） |
| `created` | `date` | `2026-12-05` | 筆記建立日期 |
| `updated` | `date` | `2026-12-05` | 最後修改日期 |
| `first_met` | `date` | `2026-12-05` | 初次見面日期 |
| `last` | `date` | `2026-12-05` | 最近見面日期 |
| `met_dates` | `multitext` | `["2026-12-05", "2027-01-18"]` | 歷次見面日期清單（供 Base 計算見面次數） |
| `met_context` | `text` | `"年度產業交流會"` | 初次見面場景 |
| `aliases` | `aliases` | `["David Wang"]` | 英文名、綽號、舊名 |
| `org` | `multitext` | `["[[OO建築師事務所]]"]` | 公司／學校／機關連結（可串 `Companies.base`） |
| `department` | `text` | `"專案規劃部"` | 部門／處室 |
| `title` | `text` | `"主持建築師"` | 職稱／頭銜 |
| `mobile` | `text` | `"0912-345-678"` | 手機號碼 |
| `phone` | `text` | `"02-2345-6789 #102"` | 公司市話（含分機） |
| `email` | `text` | `"david@example.com"` | 電子郵件 |
| `line_id` | `text` | `"david_arch"` | LINE ID |
| `website` | `text` | `"https://example.com"` | 公司官網／個人頁 |
| `loc` | `multitext` | `["[[台北]]"]` | 所在縣市連結 |
| `address` | `text` | `"台北市信義區範例路一段100號"` | 名片完整地址 |
| `topics` | `multitext` | `["[[建築工程]]", "[[空間設計]]"]` | 對方專長或關注主題 |
| `introduced_by` | `multitext` | `["[[陳經理]]"]` | 介紹人／牽線人 |
| `cover` | `text` | `"[[Attachment/cards/2026-12-05_王大明_正.jpg]]"` | 名片正面原圖（供 Base 名片牆顯示封面） |
| `card_back` | `text` | `"[[Attachment/cards/2026-12-05_王大明_反.jpg]]"` | 名片反面原圖 |
| `description` | `text` | `"資深建築師，專長空間美學與老屋改造"` | 一句話記憶點（Base 表格快速辨識） |
| `related` | `multitext` | `["[[空間改造專案]]"]` | 關聯專案或事件 |
| `tags` | `tags` | `["contact"]` | 固定含 `contact` |

---

## 3. 建議人脈分類（`type`，可依個人需求自訂）

- `[[教育學術]]`：教師、教授、研究員、教育機構與教育基金會夥伴
- `[[客戶夥伴]]`：合作客戶、策略夥伴、專案聯絡人、在地社區與組織代表
- `[[公部門機關]]`：政府局處、公所、民意代表、公務與法人機構
- `[[廠商服務]]`：工程建築、資訊系統、出版印刷、設計行銷、設備維護等服務商
- `[[講師專家]]`：研習講師、顧問、作家、醫師、律師、會計師、各領域專家
- `[[社群協會]]`：開放源碼／AI 社群、公益團體、專業協會與同業公會夥伴
- `[[親友生活]]`：親友、同學、興趣同好、日常生活往來

> 若遇跨身份（例如某人既是協會夥伴又是合作廠商），直接在 `type` 複選 `["[[社群協會]]", "[[廠商服務]]"]` 即可。

---

## 4. `scripts/write_card.py` JSON Payload 格式

```json
{
  "name": "王大明",
  "filename": "王大明",
  "aliases": ["David Wang"],
  "type": ["[[廠商服務]]"],
  "org": ["[[範例建築師事務所]]"],
  "department": "專案規劃組",
  "title": "主持建築師",
  "mobile": "0912-345-678",
  "phone": "02-2345-6789 #102",
  "email": "david@example.com",
  "line_id": "david_arch",
  "website": "https://example.com",
  "loc": ["[[台北]]"],
  "address": "台北市信義區範例路一段100號",
  "topics": ["[[建築工程]]", "[[空間設計]]"],
  "introduced_by": ["[[陳經理]]"],
  "related": ["[[空間改造專案]]"],
  "meeting_date": "2026-12-05",
  "meeting_label": "初次見面",
  "met_context": "空間改造專案場勘",
  "meeting_summary": "討論空間採光與木質書架規劃，風格務實好溝通。",
  "followup": "下週五前提供初步平面構想圖",
  "description": "資深建築師，專長空間美學與老屋改造",
  "remarks": [
    "喜歡攝影與爬山",
    "LINE 聯絡回應很快"
  ],
  "front_image": "/path/to/front.jpg",
  "back_image": "/path/to/back.jpg",
  "inbox_source_files": [
    "/path/to/your-vault/00inbox/cards/IMG_001.HEIC",
    "/path/to/your-vault/00inbox/cards/2026-12-05.md"
  ]
}
```

- 在 `update` 模式下：只需填入本次新見面的 `meeting_date`、`meeting_label`（預設 `再次見面`）、`met_context`、`meeting_summary`、`followup`、新的 `remarks` 以及有變動的欄位（若有換新名片再傳入 `front_image`/`back_image`），未填入的舊欄位都會安全保留。

---

## 5. `Cards.base` 檢視總覽

1. **全部名片**：完整表格，含公式計算 `見面次數` (`met_count`) 與 `未聯繫天數` (`days_since_met`)。
2. **依分類檢視**：依 `type` 自動分組（`groupBy`）。
3. **名片牆**：Cards View，使用 `cover` 搭配 `imageFit: contain` 呈現完整名片原圖，像實體名片冊翻閱。
4. **近期見面**：依 `last` 降冪取前 30 筆。
5. **依地區與專長**：快速依 `loc`、`topics`、`introduced_by` 找人。
6. **久未聯繫（超過90天）**：自動篩出超過 90 天未聯繫的名片。
7. **依單一分類篩選**：可在任意分類筆記（如 `廠商服務.md`）中嵌入 `![[Cards.base#依單一分類篩選]]` 自動帶出該分類所有名片。
