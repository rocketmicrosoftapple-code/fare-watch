# Bug 機票監控與 LINE 通知

## 專案架構

```text
fare-watch/
├── .github/
│   └── workflows/
│       └── monitor.yml    # 每 15 分鐘排程及手動執行
├── .gitignore             # 排除本機設定與暫存資料
├── requirements.txt       # Python 依賴
├── sources.yaml           # 多語來源與初篩詞
├── state.json             # 去重與待送訊息
├── scanner.py             # RSS、HTML、關鍵字
├── judge.py               # Gemini、OpenAI、翻譯
├── notify.py              # LINE 配額與推播
├── main.py                # 執行流程與 Git 寫回
└── README.md              # 安裝及部署
```

## requirements.txt

```text
requests==2.34.2
feedparser==6.0.14
beautifulsoup4==4.15.0
PyYAML==6.0.5
deep-translator==1.11.4
```

## 安裝與本機預覽

解壓縮後進入 `fare-watch`，使用 Python 3.12。Windows 若只有 Microsoft Store 捷徑，先從 [Python 官網](https://www.python.org/downloads/windows/) 安裝 Python 3.12 與 Python Launcher。PowerShell 執行下列命令。

```powershell
cd fare-watch
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py --dry-run
```

macOS / Linux 使用 `python3.12 -m venv .venv`，後兩行把 Python 路徑換成 `.venv/bin/python`。預覽只抓公開清單、初篩和計算新增篇數，無須任何金鑰。正常時會列出各來源篇數。單一來源失敗會記錄警告，全部失敗才以錯誤結束。

## 申請 LINE Messaging API

1. 登入 [LINE Official Account Manager](https://manager.line.biz/)，建立台灣官方帳號，選擇輕用量方案。確認管理後台顯示每月 200 則。每次推播給一人計一則，帳號其他活動也可能占用配額。 [台灣方案](https://tw.linebiz.com/faq/oa-price/message-price-list/) · [計費方式](https://developers.line.biz/en/docs/messaging-api/pricing/)
2. 在該帳號的「設定 → Messaging API」啟用服務。選擇或建立 Provider，完成同意流程。系統會建立 Messaging API Channel。 [官方開通說明](https://developers.line.biz/en/docs/messaging-api/getting-started/)
3. 用相同帳號登入 [LINE Developers Console](https://developers.line.biz/console/)，選擇該 Provider 與 Channel。進入 **Messaging API** 頁籤，找到 **Channel access token (long-lived)**，按 **Issue**，將值存入 GitHub Secret `LINE_CHANNEL_ACCESS_TOKEN`。 [權杖說明](https://developers.line.biz/en/docs/basics/channel-access-token/)
4. 切到 **Basic settings**，找到 **Your user ID**，將 U 開頭、後面 32 個小寫十六進位字元的完整值存入 `LINE_USER_ID`。這是自己在該 Provider 的識別碼。 [取得 User ID](https://developers.line.biz/en/docs/messaging-api/getting-user-ids/)
5. 用手機 LINE 掃描 Messaging API 頁籤的 QR Code，將官方帳號加為好友。只用 Push Message 時，Webhook URL 可留空。測試請使用下方的 test-line。

## 申請 Gemini API Key

1. 登入 [Google AI Studio](https://aistudio.google.com/api-keys)，同意條款。選擇或建立專用專案，按 **Create API key**，複製金鑰至 `GEMINI_API_KEY`。 [金鑰說明](https://ai.google.dev/gemini-api/docs/api-key)
2. 確認專案為 Free Tier，維持未啟用付費帳單。預設模型是 `gemini-3.5-flash-lite`，官方列有免費輸入與輸出。若專案已可用 `gemini-2.5-flash`，可透過 GitHub Variable `GEMINI_MODEL` 改用。 [模型價格](https://ai.google.dev/gemini-api/docs/pricing) · [速率限制](https://ai.google.dev/gemini-api/docs/rate-limits)
3. 免費額度依專案而異。程式每輪最多判讀 5 篇，HTTP 429 會停止本輪 AI 呼叫。只送出公開文章標題與摘要，免費服務的資料處理條件請參閱 [Gemini API 條款](https://ai.google.dev/gemini-api/terms)。

## GitHub Actions 部署

1. 在 [GitHub](https://github.com/new) 建立空白 **Public** repository，例如 `fare-watch`，不要勾選初始化 README。公開 repo 使用標準 GitHub-hosted Linux runner 免費。每 15 分鐘約每月 2,880～2,976 次，私人 repo 需另核對分鐘配額。 [GitHub Actions 計費](https://docs.github.com/en/actions/concepts/billing-and-usage)
2. 安裝 Git，使用已登入 GitHub 的 Git Credential Manager。從解壓後的 `fare-watch` 根目錄執行以下命令，將 YOUR_NAME 換成自己的帳號。若瀏覽器跳出授權，依畫面完成登入。

```bash
git init -b main
git add .github/workflows/monitor.yml .gitignore requirements.txt sources.yaml state.json main.py scanner.py judge.py notify.py README.md
git commit -m "Add fare monitor"
git remote add origin https://github.com/YOUR_NAME/fare-watch.git
git push -u origin main
```

3. 選擇 repo 的 **Settings → Secrets and variables → Actions → Secrets → New repository secret**。逐一填入名稱及值，按 **Add secret**。 [GitHub Secrets 說明](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets)

| 名稱 | 值 |
|---|---|
| LINE_CHANNEL_ACCESS_TOKEN | LINE Channel access token |
| LINE_USER_ID | 你的 U 開頭識別碼 |
| GEMINI_API_KEY | 預設 Gemini 模式必填 |
| OPENAI_API_KEY | 選用 OpenAI 模式才填 |

4. 同頁 **Variables → New repository variable** 可設定下表。預設 Gemini 模式可全部留空。

| 名稱 | 預設值 | 其他選項 |
|---|---|---|
| AI_PROVIDER | gemini | keyword 或 openai |
| GEMINI_MODEL | gemini-3.5-flash-lite | 專案可用的 Gemini 模型 |
| OPENAI_MODEL | gpt-4o-mini | 支援 Chat Completions JSON mode 的模型 |

5. 確認 **Settings → Actions → General** 允許 Actions 執行。工作流程已要求 `contents: write`，預設分支要允許 Actions bot 寫入 `state.json`。若分支規則禁止直接 push，先處理寫入規則。程式使用 GitHub 自動提供的 GITHUB_TOKEN，無需另建 PAT。
6. 開啟 **Actions → Fare monitor → Run workflow**，選預設分支。先執行 **preview**，展開 Run monitor 查看來源。接著執行 **test-line**，手機應收到一則測試訊息，會占用一則額度。最後選 **monitor** 正式掃描，有新候選文章時才呼叫 AI。若設定尚未完成，排程可能先執行一次，完成後重新執行即可。
7. 排程已寫在 `.github/workflows/monitor.yml`，每小時第 7、22、37、52 分執行，台灣時間的分鐘數相同。排程只在預設分支執行，尖峰時可能延遲或漏跑。公開 repo 連續 60 天無活動可能停用排程，可在 Actions 重新啟用。 [GitHub 排程文件](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

## 運作方式與限制

- **成本**　公開 repo、免費 Gemini 專案、LINE 輕用量和單人推播的預期月費為 NT$0。OpenAI 為選用付費服務，程式沒有替付費 API 設定台幣預算上限。要維持零成本，使用 gemini 免費層級或 keyword 模式。
- **掃描範圍**　RSS 取標題與摘要，PTT 和 Secret Flying 首頁備援取標題。只有帶日期的 RSS 項目會套用 48 小時限制。首次執行會評估目前清單中的符合項目。缺少的欄位顯示「未提供」。AI 只判斷貼文線索，實際價格、稅金和是否仍可訂位須自行確認。
- **關鍵字模式**　設定 `AI_PROVIDER=keyword` 後，使用 deep-translator 翻譯標題並附原文連結，翻譯失敗時保留原標題。此模式沒有 AI 判定或欄位擷取。預設模式使用 Gemini，OpenAI 只在明確選用時呼叫。
- **防重複**　URL 去除片段後以 SHA-256 儲存 90 天。已判定為一般促銷的文章也會記錄。相同網址的後續編輯會被略過。每輪合併最多 5 篇，訊息超長時留到下一輪。額度耗盡時略過 AI 與推播，過期文章可能因此錯過。
- **寫回與重試**　先 commit 並 push 待送訊息與 UUID，再呼叫 LINE。成功後清除 pending 並再次寫回。若中斷，下一輪優先重送同一批，該輪只處理待送訊息。帶已接受識別碼的 409 視為成功。超過 23 小時放棄重試並保留去重紀錄。 [LINE 重試規則](https://developers.line.biz/en/docs/messaging-api/retrying-api-request/)
- **公開資料**　Git 歷史會保留公開文章連結、摘要、去重雜湊、時間及重試鍵。程式不將 LINE 收件人或 API 金鑰寫進狀態檔。不要在公開 repo 放入私人論壇或私人連結。
- **擴充來源**　編輯 `sources.yaml`，在 sources 下新增 name 與 url 即可讀 RSS。HTML 清單多加 selector，選取含 href 的文章標題連結。可用 fallback 指定備用網址。keywords 每行新增一個詞，支援大小寫、全半形、空格與連字號差異。請遵守來源網站的存取規則。
- **故障排查**　FlyerTalk 實測回傳 403，程式會略過並在下一輪再試。Secret Flying 的 feed 曾轉回首頁，已加入首頁備援。若 LINE 測試失敗，確認 token、User ID、好友關係及額度。若 Git push 被拒，查看分支規則和 workflow 權限。若 AI 回傳 404，確認模型可用性。未成功判讀的文章會留待後續掃描。
