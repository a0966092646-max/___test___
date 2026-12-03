"""第 2 頁：特徵與模型設定。"""

from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from ml_pipeline import (
    DATE_COL,
    SUPPORTED_MODELS,
    FilterConfig,
    ModelConfig,
    SplitConfig,
    apply_data_filters,
    build_experiment_record,
    compute_filter_counts,
    get_feature_candidates,
    get_numeric_target_candidates,
    split_train_test,
    train_and_evaluate,
)

df: pd.DataFrame = st.session_state["dataset_df"]
filter_counts = compute_filter_counts(df)
target_options = get_numeric_target_candidates(df)

date_min = pd.to_datetime(df[DATE_COL]).min().date()
date_max = pd.to_datetime(df[DATE_COL]).max().date()

st.title("特徵與模型設定")
st.caption("設定資料篩選、特徵、切分與模型，右側即時顯示本次實驗摘要。")

left_col, right_col = st.columns([1.05, 1.0], gap="large")

with left_col:
    with st.container(border=True):
        st.markdown("**目標與特徵**")
        target_col = str(
            st.selectbox(
                "目標欄位 Y",
                options=target_options,
                key="target_col",
                persist_state="session",
            )
        )
        feature_candidates = get_feature_candidates(df, target_col)
        selected_features: list[str] = []
        for col in feature_candidates:
            feat_key = f"feat_{col}"
            if feat_key not in st.session_state:
                st.session_state[feat_key] = False
            checked = st.checkbox(
                col,
                key=feat_key,
                persist_state="session",
            )
            if checked:
                selected_features.append(col)

    with st.container(border=True):
        st.markdown("**資料篩選**")
        only_recommended = st.checkbox(
            f"僅使用 建議建模 = 1 ({filter_counts['recommended_1']:,} 筆)",
            key="only_recommended",
            persist_state="session",
        )
        exclude_low_liquidity = st.checkbox(
            f"排除 C-低流動性(慎用) ({filter_counts['low_liquidity']:,} 筆)",
            key="exclude_low_liquidity",
            persist_state="session",
        )
        exclude_anomaly = st.checkbox(
            f"排除 B-疑似異常(待確認) ({filter_counts['anomaly']:,} 筆)",
            key="exclude_anomaly",
            persist_state="session",
        )

    with st.container(border=True):
        st.markdown("**切分與驗證**")
        split_options = [
            "依資料集欄位：開發期(≤2019) 訓練，保留測試期(≥2020) 測試",
            "自訂日期切分點",
        ]
        split_choice = st.radio(
            "切分方式",
            options=split_options,
            key="split_mode",
            persist_state="session",
            label_visibility="collapsed",
        )
        is_custom_split = split_choice == "自訂日期切分點"
        custom_split_date: date | None = None
        if is_custom_split:
            picked_date = st.date_input(
                "切分日期（此日期起為測試期）",
                min_value=date_min,
                max_value=date_max,
                key="custom_split_date",
                persist_state="session",
            )
            if isinstance(picked_date, date):
                custom_split_date = picked_date
        cv_folds = int(
            st.number_input(
                "交叉驗證（時間序列）折數",
                min_value=2,
                max_value=10,
                step=1,
                key="cv_folds",
                persist_state="session",
            )
        )

with right_col:
    with st.container(border=True):
        st.markdown("**模型與超參數**")
        model_name = str(
            st.selectbox(
                "模型",
                options=list(SUPPORTED_MODELS),
                key="model_name",
                persist_state="session",
            )
        )

        n_estimators = int(st.session_state.get("rf_n_estimators", 300))
        max_depth: int | None = int(st.session_state.get("rf_max_depth", 8))
        min_samples_leaf = int(st.session_state.get("rf_min_samples_leaf", 5))
        learning_rate = float(st.session_state.get("gb_learning_rate", 0.05))
        alpha = float(st.session_state.get("ridge_alpha", 1.0))

        if model_name == "Random Forest":
            n_estimators = int(
                st.slider(
                    "n_estimators",
                    min_value=50,
                    max_value=500,
                    step=50,
                    key="rf_n_estimators",
                    persist_state="session",
                )
            )
            max_depth = int(
                st.slider(
                    "max_depth",
                    min_value=2,
                    max_value=20,
                    step=1,
                    key="rf_max_depth",
                    persist_state="session",
                )
            )
            min_samples_leaf = int(
                st.slider(
                    "min_samples_leaf",
                    min_value=1,
                    max_value=20,
                    step=1,
                    key="rf_min_samples_leaf",
                    persist_state="session",
                )
            )
        elif model_name in ("Gradient Boosting", "HistGradientBoosting"):
            n_estimators = int(
                st.slider(
                    "n_estimators / max_iter",
                    min_value=50,
                    max_value=500,
                    step=50,
                    key="gb_n_estimators",
                    persist_state="session",
                )
            )
            learning_rate = float(
                st.slider(
                    "learning_rate",
                    min_value=0.01,
                    max_value=0.30,
                    step=0.01,
                    key="gb_learning_rate",
                    persist_state="session",
                )
            )
            max_depth = int(
                st.slider(
                    "max_depth",
                    min_value=2,
                    max_value=12,
                    step=1,
                    key="gb_max_depth",
                    persist_state="session",
                )
            )
            min_samples_leaf = int(
                st.slider(
                    "min_samples_leaf",
                    min_value=1,
                    max_value=20,
                    step=1,
                    key="rf_min_samples_leaf",
                    persist_state="session",
                )
            )
        elif model_name == "Ridge":
            alpha = float(
                st.slider(
                    "alpha（L2 正則化強度）",
                    min_value=0.01,
                    max_value=20.0,
                    step=0.1,
                    key="ridge_alpha",
                    persist_state="session",
                )
            )
        else:
            st.caption("Linear Regression 使用標準化數值特徵進行最小平方擬合，無須額外超參數。")

        random_state = int(
            st.number_input(
                "random_state",
                min_value=0,
                max_value=9999,
                step=1,
                key="random_state",
                persist_state="session",
            )
        )

    filter_cfg = FilterConfig(
        only_recommended=only_recommended,
        exclude_low_liquidity=exclude_low_liquidity,
        exclude_anomaly=exclude_anomaly,
    )
    split_cfg = SplitConfig(
        mode="custom_date" if is_custom_split else "dataset_col",
        custom_split_date=custom_split_date,
        cv_folds=cv_folds,
    )
    model_cfg = ModelConfig(
        model_name=model_name,
        target_col=target_col,
        feature_cols=tuple(selected_features),
        n_estimators=n_estimators,
        max_depth=max_depth,
        min_samples_leaf=min_samples_leaf,
        learning_rate=learning_rate,
        alpha=alpha,
        random_state=random_state,
    )

    filtered_preview = apply_data_filters(df, filter_cfg)
    train_preview, test_preview, train_label, test_label = split_train_test(
        filtered_preview, split_cfg
    )

    with st.container(border=True):
        st.markdown("**本次實驗摘要**")
        st.markdown(f"目標：{target_col}")
        st.markdown(f"特徵：{len(selected_features)} 個")
        st.markdown(f"訓練資料：{train_label} {len(train_preview):,} 筆")
        st.markdown(f"測試資料：{test_label} {len(test_preview):,} 筆")
        model_row_left, model_row_right = st.columns([1.2, 1.0], vertical_alignment="center")
        with model_row_left:
            st.markdown(f"模型：{model_name}")
        with model_row_right:
            st.badge("基準：預測Y（公式）", color="blue")

        st.space("small")
        train_clicked = st.button(
            "開始訓練",
            type="primary",
            width="stretch",
            key="train_btn",
            disabled=(len(selected_features) == 0),
        )

        if len(selected_features) == 0:
            st.warning("請至少勾選一個特徵欄位才能開始訓練。", title="尚未選擇特徵")

        if train_clicked:
            try:
                next_run_id = int(st.session_state.get("run_counter", 0)) + 1
                with st.spinner("正在執行時間序列交叉驗證與模型訓練..."):
                    result = train_and_evaluate(
                        df=df,
                        filter_cfg=filter_cfg,
                        split_cfg=split_cfg,
                        model_cfg=model_cfg,
                        run_id=next_run_id,
                    )
                st.session_state["run_counter"] = next_run_id
                st.session_state["latest_result"] = result
                history: list[dict[str, object]] = list(
                    st.session_state.get("experiment_history", [])
                )
                history.insert(0, build_experiment_record(result))
                st.session_state["experiment_history"] = history
                st.success(
                    f"實驗 #{result.run_id} 完成！測試期 MAE = {result.test_mae:.2f}、R² = {result.test_r2:.4f}。",
                    title="訓練完成",
                )
                st.page_link(
                    "app_pages/evaluation_results.py",
                    label="前往「3 評估結果」查看完整圖表",
                    icon=":material/monitoring:",
                )
            except ValueError as err:
                st.error(str(err), title="無法執行訓練")
