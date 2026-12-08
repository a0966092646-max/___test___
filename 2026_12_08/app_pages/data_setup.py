"""第 1 頁：① 資料與設定。"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from ml_pipeline import (
    DEFAULT_FOLD_COL,
    compute_data_overview,
    get_feature_candidates,
)


def _on_feature_toggle(candidates: list[str]) -> None:
    """當特徵核取方塊異動時，同步更新全域選取特徵清單。"""
    st.session_state["selected_features"] = [
        col for col in candidates if bool(st.session_state.get(f"feat_{col}", False))
    ]


train_df: pd.DataFrame = st.session_state["train_df"]
test_df: pd.DataFrame = st.session_state["test_df"]
target_col = str(st.session_state["target_col"])
date_col = str(st.session_state["date_col"])

feature_candidates = get_feature_candidates(
    train_df,
    target_col=target_col,
    date_col=date_col,
)

saved_selected: list[str] = [
    c for c in st.session_state.get("selected_features", []) if c in feature_candidates
]
if not saved_selected and feature_candidates and "selected_features" not in st.session_state:
    saved_selected = feature_candidates[: min(3, len(feature_candidates))]
st.session_state["selected_features"] = saved_selected

for col in feature_candidates:
    if f"feat_{col}" not in st.session_state:
        st.session_state[f"feat_{col}"] = col in saved_selected

overview = compute_data_overview(
    train_df=train_df,
    test_df=test_df,
    feature_cols=saved_selected,
    target_col=target_col,
    date_col=date_col,
)

st.title("資料概覽")

kpi_cols = st.columns(4)
with kpi_cols[0]:
    st.metric(
        "訓練筆數",
        f"{overview.train_count:,}",
        border=True,
        height="stretch",
    )
with kpi_cols[1]:
    st.metric(
        "測試筆數",
        f"{overview.test_count:,}",
        border=True,
        height="stretch",
    )
with kpi_cols[2]:
    st.metric(
        "特徵數",
        f"{overview.feature_count:,}",
        border=True,
        height="stretch",
    )
with kpi_cols[3]:
    fold_note = (
        f"驗證折空值 {overview.missing_fold_cells:,}（初始訓練窗）"
        if overview.missing_fold_cells > 0
        else "全欄位無空值"
    )
    st.metric(
        "缺失值",
        f"{overview.missing_model_cells:,}",
        delta=fold_note,
        delta_color="off",
        border=True,
        height="stretch",
    )

with st.container(border=True):
    st.markdown("**訓練集預覽**")
    preview_df = train_df.head(100).copy()
    if DEFAULT_FOLD_COL in preview_df.columns:
        preview_df[DEFAULT_FOLD_COL] = preview_df[DEFAULT_FOLD_COL].map(
            lambda v: "—" if pd.isna(v) else str(int(v)) if float(v).is_integer() else str(v)
        )
        st.dataframe(
            preview_df,
            hide_index=True,
            height=240,
            column_config={
                DEFAULT_FOLD_COL: st.column_config.TextColumn(DEFAULT_FOLD_COL),
            },
            alt="訓練集前 100 列資料預覽，包含日期、驗證折、特徵欄位與目標欄位",
        )
    else:
        st.dataframe(
            preview_df,
            hide_index=True,
            height=240,
            alt="訓練集前 100 列資料預覽，包含日期、特徵欄位與目標欄位",
        )

with st.container(border=True):
    left_cfg, right_cfg = st.columns([1.25, 1.0])
    with left_cfg:
        st.markdown("**特徵欄位**")
        if not feature_candidates:
            st.warning(
                "訓練集目前沒有可用的數值型特徵欄位。",
                title="查無特徵欄位",
            )
        else:
            with st.container(horizontal=True):
                for col in feature_candidates:
                    st.checkbox(
                        col,
                        key=f"feat_{col}",
                        on_change=_on_feature_toggle,
                        args=(feature_candidates,),
                    )
            if not st.session_state["selected_features"]:
                st.warning(
                    "請至少勾選 1 個特徵欄位，才能在左側欄按下「開始訓練」。",
                    title="尚未選擇特徵",
                )

    with right_cfg:
        st.markdown("**驗證方式**")
        st.write(overview.cv_description)
        fold_exp = st.expander("檢視各驗證折期間明細", on_change="rerun")
        if fold_exp.open:
            with fold_exp:
                st.dataframe(
                    overview.fold_summary,
                    hide_index=True,
                    alt="各驗證折的訓練與驗證筆數及日期區間明細",
                )
