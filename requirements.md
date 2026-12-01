建立日期：2026-12-01

## 重點摘要
本文件紀錄專案透過 `uv` 管理的主要 Python 套件與版本規範，每次執行 `uv add <套件名稱>` 時同步更新。

---

# 專案套件清單

## 主要依賴（Dependencies）
- `streamlit >= 1.67.0`：互動式 Web 應用與儀表板介面框架
- `scikit-learn >= 1.9.1`：迴歸模型訓練、前處理管線與評估指標（透過 `uv add scikit-learn` 安裝，連帶包含 `scipy`、`joblib`、`cloudpickle`、`threadpoolctl`）

## 開發工具（Dev Dependencies）
- `basedpyright >= 1.40.2`：Python 靜態型別檢查
- `jupyterlab-lsp >= 5.3.0`：JupyterLab 語言伺服器支援
