"""第 1 頁：資料總覽。"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from ml_pipeline import (
    QUALITY_A,
    QUALITY_B,
    QUALITY_C,
    TARGET_COL_DEFAULT,
    compute_dataset_overview,
)

df: pd.DataFrame = st.session_state["dataset_df"]
target_col: str = str(st.session_state.get("target_col", TARGET_COL_DEFAULT))
overview = compute_dataset_overview(df, target_col=target_col)

st.title("資料總覽")
st.caption("確認資料品質、切分方式與欄位角色後，再進入建模設定。")

kpi_cols = st.columns(4)
with kpi_cols[0]:
    st.metric("總筆數", f"{overview.row_count:,}", border=True, height="stretch")
with kpi_cols[1]:
    st.metric("欄位數", f"{overview.col_count:,}", border=True, height="stretch")
with kpi_cols[2]:
    has_dates = overview.date_min != "—" and overview.date_max != "—"
    date_span = f"{overview.date_min[:4]} – {overview.date_max[:4]}" if has_dates else "—"
    date_detail = f"{overview.date_min} ~ {overview.date_max}" if has_dates else None
    st.metric(
        "日期區間",
        date_span,
        delta=date_detail,
        delta_color="off",
        delta_arrow="off",
        help=f"完整日期區間：{date_detail}" if date_detail else None,
        border=True,
        height="stretch",
    )
with kpi_cols[3]:
    st.metric(
        "缺值欄位",
        f"{overview.missing_col_count:,}",
        border=True,
        height="stretch",
    )

top_left, top_right = st.columns(2)

with top_left:
    with st.container(border=True, height="stretch"):
        st.markdown("**資料集切分**")
        split_df = overview.split_summary
        if not split_df.empty and len(split_df) >= 2:
            dev_pct = float(split_df.iloc[0]["占比"])
            test_pct = round(100.0 - dev_pct, 1)
            bar_df = pd.DataFrame(
                {
                    "類別": ["資料集占比"],
                    str(split_df.iloc[0]["資料集"]): [dev_pct],
                    str(split_df.iloc[1]["資料集"]): [test_pct],
                }
            )
            st.echarts_chart(
                {
                    "tooltip": {"trigger": "item", "valueFormatter": "%.1f%%"},
                    "grid": {"top": 6, "bottom": 6, "left": 4, "right": 4},
                    "dataset": {"source": bar_df},
                    "xAxis": {"type": "value", "max": 100, "show": False},
                    "yAxis": {"type": "category", "show": False},
                    "series": [
                        {
                            "type": "bar",
                            "stack": "total",
                            "barWidth": 14,
                            "itemStyle": {"color": "#2563EB", "borderRadius": [6, 0, 0, 6]},
                        },
                        {
                            "type": "bar",
                            "stack": "total",
                            "barWidth": 14,
                            "itemStyle": {"color": "#D97706", "borderRadius": [0, 6, 6, 0]},
                        },
                    ],
                },
                height=34,
                alt=f"開發期占 {dev_pct:.1f}% 與保留測試期占 {test_pct:.1f}% 的切分比例",
            )
        st.dataframe(
            split_df[["資料集", "期間", "筆數", "建議建模=1"]],
            hide_index=True,
            column_config={
                "筆數": st.column_config.NumberColumn("筆數", format="%d"),
                "建議建模=1": st.column_config.NumberColumn("建議建模=1", format="%d"),
            },
            alt="開發期與保留測試期的期間、總筆數與建議建模筆數摘要",
        )

with top_right:
    with st.container(border=True, height="stretch"):
        st.markdown("**資料品質等級**")
        quality_display = overview.quality_summary.copy()
        quality_display["等級標籤"] = quality_display["等級"].map(lambda val: [val])
        quality_display = quality_display[["等級標籤", "筆數", "建議處理"]]
        st.dataframe(
            quality_display,
            hide_index=True,
            column_config={
                "等級標籤": st.column_config.MultiselectColumn(
                    "等級",
                    options=[QUALITY_A, QUALITY_B, QUALITY_C],
                    color=["#2563EB", "#D97706", "#64748B"],
                ),
                "筆數": st.column_config.NumberColumn("筆數", format="%d"),
            },
            alt="資料品質等級分佈與建議處理方式",
        )

mid_left, mid_right = st.columns(2)

with mid_left:
    with st.container(border=True, height="stretch"):
        st.markdown("**欄位角色**")
        st.dataframe(
            overview.column_roles,
            hide_index=True,
            alt="資料集各欄位的資料型別與建模角色說明",
        )

with mid_right:
    with st.container(border=True, height="stretch"):
        st.markdown("**目標 Y 與欄位相關係數**")
        st.dataframe(
            overview.correlation_summary,
            hide_index=True,
            column_config={
                "相關係數": st.column_config.NumberColumn("相關係數", format="%.2f"),
            },
            alt="目標 Y 與各數值欄位及公式基準的相關係數",
        )
        stats = overview.target_stats
        st.caption(
            f"Y 平均 {stats['mean']:.2f}、中位數 {stats['median']:.0f}、"
            f"標準差 {stats['std']:.2f}、最大 {stats['max']:,.0f}。"
        )

with st.container(border=True):
    st.markdown("**資料預覽（前 3 列）**")
    st.dataframe(
        df.head(3),
        hide_index=True,
        alt="建模資料集前 3 列內容預覽",
    )
