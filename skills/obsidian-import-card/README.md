# obsidian-import-card

將實體名片照片（手機拍照同步或電腦既有圖檔）透過多模態 AI 辨識，自動整理進 Obsidian Vault 的人脈名片管理 Skill。採用 PARA 目錄慣例、Obsidian Bases 與統一小寫英文屬性規範，並支援指定任何 Obsidian Vault 路徑。

## 核心特色

- **兩大完整情境**：
  1. **手機拍照匯入**：手機透過 Obsidian App 或 iOS 捷徑將名片正反面與一句語音備註存至 `00inbox/cards/`（由 Obsidian Sync 同步），回電腦說一聲「處理收件匣名片」即可批次辨識歸檔。
  2. **電腦圖片匯入**：支援單張、雙面正反合併或整個資料夾批次匯入（支援 `.jpg` / `.png` / `.webp` / iPhone `.heic` 自動轉檔）。
- **重複聯絡人偵測 & 再次見面追蹤**：自動比對姓名、別名、手機、市話、Email、LINE ID；認識過的人會自動改為追加「見面與互動紀錄」、刷新 `last` 與 `met_dates`，若職稱或公司異動也會自動紀錄歷史脈絡。
- **Obsidian Bases 原生查詢**：內建 `Cards.base` 提供「全部名片、依分類檢視、名片牆（Cards View）、近期見面、依地區與專長、久未聯繫（>90天）」等多維檢視，並以公式自動統計見面次數與未聯繫天數。
- **安全與零外部依賴**：Python 腳本僅使用標準函式庫（搭配 macOS 內建 `sips` / `mdls`），寫入前強制預覽確認，絕不誤刪電腦原檔。

## 專案結構

```text
obsidian-import-card/
├── SKILL.md                       # Skill 核心操作指南
├── README.md                      # 專案說明
├── assets/
│   ├── Card Template.md           # Obsidian 名片筆記範本
│   ├── Cards.base                 # Obsidian Bases 多維查詢檔
│   └── 00人脈名片總覽.md            # 人脈資料夾總覽頁（嵌入 Cards.base）
├── references/
│   ├── mobile-workflow.md         # 手機拍照與 iOS 捷徑設定指南
│   └── schema-and-bases.md        # 屬性規格、分類清單與 JSON Payload 說明
└── scripts/
    ├── prepare_cards.py           # 掃描收件匣/電腦圖檔、讀 EXIF、HEIC 轉預覽 JPG
    ├── find_existing_cards.py     # 掃描現有名片，偵測重複聯絡人與再次見面
    └── write_card.py              # 安全建立/更新名片筆記、歸檔圖片與收件匣
```

## 快速使用範例

```text
# 情境 01：處理手機拍進 00inbox/cards/ 的名片
處理收件匣名片

# 情境 02：匯入電腦內的單張、雙面或資料夾名片
匯入名片 ~/Downloads/card_front.heic ~/Downloads/card_back.heic，今天在產業交流會認識的
匯入名片 ~/Downloads/名片批次/

# 情境 03：記錄既有聯絡人再次見面（無新名片照）
記錄再次見面：今天和王大明開會討論圖書館整修進度，下週五確認報價
```
