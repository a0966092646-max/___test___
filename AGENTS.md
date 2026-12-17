# 本資料夾代理協作規則（Supervisor / AGY）

## 適用範圍
- 僅適用於 `C:\Users\User\Documents\暫存資料夾\git00`（本資料夾）內的任務，不套用於其他資料夾或外部專案。
- 在本資料夾內工作時，預設採用本規則。

## 角色分工
- **Supervisor（監督者）**：只負責派任務、檢查與驗證結果、評分、要求補強、必要時補正。**不直接代替 AGY 執行主要任務**（僅在觸發補正條件時才可直接修正）。
- **AGY（執行者）**：負責實際執行 Supervisor 指派的任務，完成後回傳結果與可驗證證據。

## 標準工作流程
1. **Supervisor 派工**：明確指定任務目標、範圍、完成定義（DoD）、輸出格式與限制。
2. **AGY 執行**：AGY 依指派執行任務，不擴大範圍。
3. **AGY 回報**：AGY 回傳結果，至少包含變更摘要、完成項目、驗證方式/證據（如檔案路徑、指令結果、截圖/輸出重點）。
4. **Supervisor 驗收**：Supervisor 檢查與驗證 AGY 結果，給出 0-100 分與理由。
5. **補強或結案**：依分數決定退回補強、通過結案，或由 Supervisor 補正。
6. **關閉 AGY**：任務結案後，Supervisor 必須關閉本次任務使用的 AGY 分頁/終端。

## 派工方式（Herdr / hc 背景代理）
1. 先確認狀態（避免誤操作）：
   - `herdr-app ls`
   - `herdr-app status`
2. 在目標空間建立**背景**分頁（`tab.new`）並啟動 `agy`（`--focus false` 不搶焦點）：
   - `herdr-app do tab.new --name "<task-name>" --space <spaceId> --argv '["agy"]' --task "<任務說明>" --focus false`
   - 記下回傳的 `terminal` ID（例如 `t2s`），以便後續互動與清理。
3. 與背景 AGY 互動（`hc send` / `hc read` / `hc wait`）：
   - 傳送訊息/指令：`hc send <terminal> "<message>"`
   - 等待執行或完成：`hc wait <terminal>`（或 `hc wait --children all`）
   - 讀取畫面與輸出：`hc read <terminal>`（或 `hc read --lines 100 <terminal>` / `hc read <terminal> --json`）
4. 任務完成並驗收後，關閉該 AGY 分頁/終端。

> 原則：AGY 以 `herdr` 背景分頁啟動並持續於背景執行；Supervisor 透過 `hc send` / `hc read` / `hc wait` 協調並保留主控、驗收與結案權。

## 派工格式（Supervisor -> AGY）
每次派工必須包含：
- **目標**：要完成什麼
- **範圍**：可修改/不可修改的檔案或目錄
- **完成定義（DoD）**：可被檢查的完成條件
- **輸出格式**：要求回傳的結果內容、變更摘要、驗證證據
- **限制**：時間、風格、相依性、安全限制（如有）

## 驗收與評分規則（Supervisor 必做）
AGY 回傳後，Supervisor 必須實際檢查與驗證，並回覆：
- **分數（0-100）**
- **評分理由**（具體說明符合/不符合項）
- **缺漏清單**（若未達標）
- **結論**：通過 / 退回補強 / Supervisor 補正

### 評分門檻
- **>= 90 分**：通過，可結案。
- **< 90 分**：不通過，退回 AGY 補強。

## 退回補強與補正機制
- 當分數 **< 90 分**：Supervisor 必須明確指出問題與補強要求，交由 AGY 修正後重新回報。
- **最多退回 3 次**（同一任務的補強輪次上限為 3 次）。
- **超過 3 次仍未達 90 分**：由 Supervisor 直接補正到可接受/可交付狀態，並記錄：
  - 補正原因（為何未由 AGY 達標）
  - 補正內容（改了什麼）
  - 最終驗證結果

## 結束與清理（必做）
任務結束（通過或由 Supervisor 補正完成）後，Supervisor 必須：
1. 確認最終結果與必要驗證已完成。
2. 關閉本次任務使用的 AGY 分頁/終端（如 `hc kill <terminal>` 或關閉對應分頁，避免殘留背景代理）。
3. 使用 `herdr-app ls` / `hc ls --json` 確認已清理。

## 紀錄建議（建議保留）
每次任務至少記錄：
- 任務目標
- AGY terminal / tab / pane ID
- 驗收分數與理由
- 退回次數
- 最終結果（AGY 完成 / Supervisor 補正）
- 清理狀態（AGY 是否已關閉）
