"""英鎊期貨 ML 平台 Streamlit 主程式入口。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from ml_pipeline import (
    DEFAULT_DATE_COL,
    DEFAULT_FEATURES,
    DEFAULT_TARGET_COL,
    DEFAULT_TEST_PATH,
    DEFAULT_TRAIN_PATH,
    SUPPORTED_MODELS,
    ModelConfig,
    get_date_candidates,
    get_feature_candidates,
    get_target_candidates,
    load_csv_data,
    train_and_evaluate,
)

st.set_page_config(
    page_title="英鎊期貨 ML 平台",
    page_icon=":material/candlestick_chart:",
    layout="wide",
)


@st.cache_data(show_spinner=False)
def load_default_csv(path_str: str, date_col: str) -> pd.DataFrame:
    """載入並快取預設訓練集或測試集 CSV。"""
    return load_csv_data(Path(path_str), date_col=date_col)


def _sync_feature_selection(candidates: list[str]) -> None:
    """依預設資料或新上傳資料重設特徵選取狀態。"""
    selected = [c for c in DEFAULT_FEATURES if c in candidates]
    if not selected and candidates:
        selected = candidates[: min(3, len(candidates))]
    st.session_state["selected_features"] = selected
    for col in candidates:
        st.session_state[f"feat_{col}"] = col in selected


def _ensure_session_defaults() -> None:
    """集中初始化跨頁面共享的 Session State 鍵值。"""
    if "train_df" not in st.session_state:
        st.session_state["train_df"] = load_default_csv(
            str(DEFAULT_TRAIN_PATH), DEFAULT_DATE_COL
        )
        st.session_state["train_name"] = DEFAULT_TRAIN_PATH.name
        st.session_state["train_source_sig"] = "default"

    if "test_df" not in st.session_state:
        st.session_state["test_df"] = load_default_csv(
            str(DEFAULT_TEST_PATH), DEFAULT_DATE_COL
        )
        st.session_state["test_name"] = DEFAULT_TEST_PATH.name
        st.session_state["test_source_sig"] = "default"

    train_df: pd.DataFrame = st.session_state["train_df"]
    date_candidates = get_date_candidates(train_df)
    default_date = (
        DEFAULT_DATE_COL
        if DEFAULT_DATE_COL in date_candidates
        else (date_candidates[0] if date_candidates else DEFAULT_DATE_COL)
    )
    if "date_col" not in st.session_state:
        st.session_state["date_col"] = default_date

    target_candidates = get_target_candidates(
        train_df, date_col=str(st.session_state["date_col"])
    )
    default_target = (
        DEFAULT_TARGET_COL
        if DEFAULT_TARGET_COL in target_candidates
        else (target_candidates[0] if target_candidates else DEFAULT_TARGET_COL)
    )
    if "target_col" not in st.session_state:
        st.session_state["target_col"] = default_target

    feature_candidates = get_feature_candidates(
        train_df,
        target_col=str(st.session_state["target_col"]),
        date_col=str(st.session_state["date_col"]),
    )
    if "selected_features" not in st.session_state:
        _sync_feature_selection(feature_candidates)

    scalar_defaults: dict[str, Any] = {
        "model_name": SUPPORTED_MODELS[0],
        "n_estimators": 300,
        "max_depth": 8,
        "min_samples_leaf": 5,
        "learning_rate": 0.05,
        "alpha": 1.0,
        "random_state": 42,
        "latest_result": None,
        "experiment_history": [],
        "run_counter": 0,
        "last_train_error": None,
    }
    for key, val in scalar_defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


_ensure_session_defaults()

page_setup = st.Page(
    "app_pages/data_setup.py",
    title="① 資料與設定",
    icon=":material/dataset:",
    help="檢視訓練與測試資料筆數、缺失值、前段資料預覽，並選擇建模特徵與確認時序驗證折。",
    default=True,
)
page_results = st.Page(
    "app_pages/training_results.py",
    title="② 訓練結果",
    icon=":material/monitoring:",
    help="檢視測試集 RMSE、MAE、R²、交叉驗證平均表現、實際與預測趨勢圖及特徵重要性。",
)
page_predict = st.Page(
    "app_pages/predict_export.py",
    title="③ 預測與匯出",
    icon=":material/download:",
    help="進行單筆與批次 CSV 推論、下載模型與預測結果，並比較同階段各次訓練實驗。",
)

current_page = st.navigation(
    [page_setup, page_results, page_predict],
    position="top",
)

with st.sidebar:
    st.markdown("## 英鎊期貨 ML 平台")

    uploaded_train = st.file_uploader(
        "訓練集 CSV",
        type=["csv"],
        key="train_csv_uploader",
        help="未上傳時自動使用預設的 英鎊期貨_訓練集.csv。",
    )
    if uploaded_train is not None:
        sig = f"upload:{uploaded_train.name}:{uploaded_train.size}"
        if st.session_state.get("train_source_sig") != sig:
            try:
                loaded_train = load_csv_data(
                    uploaded_train,
                    date_col=str(st.session_state.get("date_col", DEFAULT_DATE_COL)),
                )
                st.session_state["train_df"] = loaded_train
                st.session_state["train_name"] = uploaded_train.name
                st.session_state["train_source_sig"] = sig
                st.session_state["last_train_error"] = None
                d_cands = get_date_candidates(loaded_train)
                new_date = d_cands[0] if d_cands else DEFAULT_DATE_COL
                st.session_state["date_col"] = new_date
                t_cands = get_target_candidates(loaded_train, date_col=new_date)
                new_target = t_cands[0] if t_cands else DEFAULT_TARGET_COL
                st.session_state["target_col"] = new_target
                f_cands = get_feature_candidates(
                    loaded_train, target_col=new_target, date_col=new_date
                )
                _sync_feature_selection(f_cands)
            except Exception as err:  # noqa: BLE001
                st.error(f"訓練集解析失敗：{err}", title="檔案格式錯誤")
    elif st.session_state.get("train_source_sig") != "default":
        default_train = load_default_csv(str(DEFAULT_TRAIN_PATH), DEFAULT_DATE_COL)
        st.session_state["train_df"] = default_train
        st.session_state["train_name"] = DEFAULT_TRAIN_PATH.name
        st.session_state["train_source_sig"] = "default"
        st.session_state["date_col"] = DEFAULT_DATE_COL
        st.session_state["target_col"] = DEFAULT_TARGET_COL
        _sync_feature_selection(
            get_feature_candidates(
                default_train, target_col=DEFAULT_TARGET_COL, date_col=DEFAULT_DATE_COL
            )
        )

    train_df_curr: pd.DataFrame = st.session_state["train_df"]
    st.caption(f"{st.session_state['train_name']} · {len(train_df_curr):,} 列")

    uploaded_test = st.file_uploader(
        "測試集 CSV",
        type=["csv"],
        key="test_csv_uploader",
        help="未上傳時自動使用預設的 英鎊期貨_測試集.csv。",
    )
    if uploaded_test is not None:
        sig = f"upload:{uploaded_test.name}:{uploaded_test.size}"
        if st.session_state.get("test_source_sig") != sig:
            try:
                loaded_test = load_csv_data(
                    uploaded_test,
                    date_col=str(st.session_state.get("date_col", DEFAULT_DATE_COL)),
                )
                st.session_state["test_df"] = loaded_test
                st.session_state["test_name"] = uploaded_test.name
                st.session_state["test_source_sig"] = sig
            except Exception as err:  # noqa: BLE001
                st.error(f"測試集解析失敗：{err}", title="檔案格式錯誤")
    elif st.session_state.get("test_source_sig") != "default":
        st.session_state["test_df"] = load_default_csv(
            str(DEFAULT_TEST_PATH), DEFAULT_DATE_COL
        )
        st.session_state["test_name"] = DEFAULT_TEST_PATH.name
        st.session_state["test_source_sig"] = "default"

    test_df_curr: pd.DataFrame = st.session_state["test_df"]
    st.caption(f"{st.session_state['test_name']} · {len(test_df_curr):,} 列")

    date_options = get_date_candidates(train_df_curr)
    if st.session_state["date_col"] not in date_options and date_options:
        st.session_state["date_col"] = date_options[0]

    target_options = get_target_candidates(
        train_df_curr, date_col=str(st.session_state["date_col"])
    )
    if st.session_state["target_col"] not in target_options and target_options:
        st.session_state["target_col"] = target_options[0]

    st.selectbox(
        "目標欄位",
        options=target_options,
        key="target_col",
    )
    st.selectbox(
        "日期欄位",
        options=date_options,
        key="date_col",
    )
    st.selectbox(
        "模型",
        options=list(SUPPORTED_MODELS),
        key="model_name",
    )

    adv_exp = st.expander("模型超參數（選填）", on_change="rerun")
    if adv_exp.open:
        with adv_exp:
            model_choice = str(st.session_state["model_name"])
            if model_choice in ("Random Forest", "Gradient Boosting", "HistGradientBoosting"):
                st.number_input(
                    "樹數量 / 迭代數 (n_estimators)",
                    min_value=50,
                    max_value=1000,
                    step=50,
                    key="n_estimators",
                )
                st.number_input(
                    "最大深度 (max_depth)",
                    min_value=2,
                    max_value=30,
                    step=1,
                    key="max_depth",
                )
                st.number_input(
                    "葉節點最少樣本 (min_samples_leaf)",
                    min_value=1,
                    max_value=50,
                    step=1,
                    key="min_samples_leaf",
                )
            if model_choice in ("Gradient Boosting", "HistGradientBoosting"):
                st.number_input(
                    "學習率 (learning_rate)",
                    min_value=0.01,
                    max_value=0.5,
                    step=0.01,
                    format="%.2f",
                    key="learning_rate",
                )
            if model_choice == "Ridge":
                st.number_input(
                    "正則化係數 (alpha)",
                    min_value=0.01,
                    max_value=100.0,
                    step=0.5,
                    format="%.2f",
                    key="alpha",
                )
            st.number_input(
                "隨機種子 (random_state)",
                min_value=0,
                max_value=9999,
                step=1,
                key="random_state",
            )

    st.space("small")
    train_clicked = st.button(
        "開始訓練",
        type="primary",
        width="stretch",
        icon=":material/play_arrow:",
        key="start_training_btn",
    )

    if st.session_state.get("last_train_error"):
        st.error(str(st.session_state["last_train_error"]), title="訓練設定異常")

if train_clicked:
    selected_features: list[str] = [
        col
        for col in st.session_state.get("selected_features", [])
        if col != st.session_state["target_col"] and col != st.session_state["date_col"]
    ]
    if not selected_features:
        st.session_state["last_train_error"] = "請至少在「① 資料與設定」勾選一個特徵欄位。"
    else:
        st.session_state["last_train_error"] = None
        cfg = ModelConfig(
            model_name=str(st.session_state["model_name"]),
            target_col=str(st.session_state["target_col"]),
            feature_cols=tuple(selected_features),
            n_estimators=int(st.session_state["n_estimators"]),
            max_depth=int(st.session_state["max_depth"]),
            min_samples_leaf=int(st.session_state["min_samples_leaf"]),
            learning_rate=float(st.session_state["learning_rate"]),
            alpha=float(st.session_state["alpha"]),
            random_state=int(st.session_state["random_state"]),
        )
        next_run = int(st.session_state["run_counter"]) + 1
        try:
            with st.spinner("正在執行時序交叉驗證與測試集評估..."):
                result = train_and_evaluate(
                    train_df=st.session_state["train_df"],
                    test_df=st.session_state["test_df"],
                    config=cfg,
                    run_id=next_run,
                    date_col=str(st.session_state["date_col"]),
                )
        except Exception as err:  # noqa: BLE001
            st.session_state["last_train_error"] = str(err)
            st.rerun()
        else:
            st.session_state["run_counter"] = next_run
            st.session_state["latest_result"] = result
            history: list[dict[str, object]] = list(
                st.session_state.get("experiment_history", [])
            )
            history.append(
                {
                    "實驗編號": result.run_id,
                    "時間": result.timestamp,
                    "模型": result.model_name,
                    "目標欄位": result.target_col,
                    "特徵數": len(result.feature_cols),
                    "特徵清單": ", ".join(result.feature_cols),
                    "CV 平均 RMSE": round(result.cv_rmse_mean, 4),
                    "測試集 RMSE": round(result.test_rmse, 4),
                    "測試集 MAE": round(result.test_mae, 4),
                    "測試集 R²": round(result.test_r2, 4),
                    "耗時 (秒)": result.duration_sec,
                }
            )
            st.session_state["experiment_history"] = history
            st.switch_page(page_results)

current_page.run()
