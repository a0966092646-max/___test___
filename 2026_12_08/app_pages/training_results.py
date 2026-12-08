"""第 2 頁：② 訓練結果。"""

from __future__ import annotations

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from ml_pipeline import TrainingResult, serialize_model_bundle

st.title("模型評估")

result: TrainingResult | None = st.session_state.get("latest_result")

if result is None:
    st.info(
        "請確認左側欄的訓練集、目標欄位與模型設定後，點擊「開始訓練」，訓練完成將自動顯示評估結果與圖表。",
        title="尚未訓練模型",
    )

kpi_cols = st.columns(4)
if result is None:
    with kpi_cols[0]:
        st.metric("測試集 RMSE", "—", border=True, height="stretch")
    with kpi_cols[1]:
        st.metric("MAE", "—", border=True, height="stretch")
    with kpi_cols[2]:
        st.metric("R²", "—", border=True, height="stretch")
    with kpi_cols[3]:
        st.metric("交叉驗證平均", "—", border=True, height="stretch")
else:
    with kpi_cols[0]:
        st.metric(
            "測試集 RMSE",
            f"{result.test_rmse:.2f}",
            delta=f"{result.model_name}",
            delta_color="off",
            border=True,
            height="stretch",
        )
    with kpi_cols[1]:
        st.metric(
            "MAE",
            f"{result.test_mae:.2f}",
            delta=f"測試筆數 {result.test_count:,}",
            delta_color="off",
            border=True,
            height="stretch",
        )
    with kpi_cols[2]:
        st.metric(
            "R²",
            f"{result.test_r2:.4f}",
            delta=f"目標 {result.target_col}",
            delta_color="off",
            border=True,
            height="stretch",
        )
    with kpi_cols[3]:
        st.metric(
            "交叉驗證平均",
            f"{result.cv_rmse_mean:.2f}",
            delta=f"MAE {result.cv_mae_mean:.2f} · R² {result.cv_r2_mean:.3f}",
            delta_color="off",
            border=True,
            height="stretch",
        )

chart_left, chart_right = st.columns([2.0, 1.0])

with chart_left:
    with st.container(border=True, height="stretch"):
        st.markdown("**實際 vs 預測（測試集）**")
        if result is None:
            with st.container(height=280, vertical_alignment="center"):
                st.caption("訓練完成後，這裡會繪製測試集實際值（藍實線）與模型預測值（橘虛線）。")
        else:
            plot_df = result.eval_df[["序號", "日期", "實際值", "預測值"]].melt(
                id_vars=["序號", "日期"],
                value_vars=["實際值", "預測值"],
                var_name="序列",
                value_name="振幅 (點)",
            )
            color_scale = alt.Scale(
                domain=["實際值", "預測值"],
                range=["#1B4F9C", "#D97706"],
            )
            dash_scale = alt.Scale(
                domain=["實際值", "預測值"],
                range=[[1, 0], [5, 4]],
            )
            line_chart = (
                alt.Chart(plot_df)
                .mark_line(strokeWidth=1.8)
                .encode(
                    x=alt.X(
                        "日期:N",
                        title="日期",
                        sort=None,
                        axis=alt.Axis(labelAngle=-25, labelOverlap=True),
                    ),
                    y=alt.Y("振幅 (點):Q", title="次日振幅 (點)"),
                    color=alt.Color("序列:N", scale=color_scale, legend=None),
                    strokeDash=alt.StrokeDash("序列:N", scale=dash_scale, legend=None),
                    tooltip=[
                        alt.Tooltip("日期:N", title="日期"),
                        alt.Tooltip("序列:N", title="序列"),
                        alt.Tooltip("振幅 (點):Q", title="數值", format=".2f"),
                    ],
                )
                .properties(height=280)
                .interactive()
            )
            st.altair_chart(
                line_chart,
                alt=(
                    f"測試集實際值與 {result.model_name} 預測值時間序列折線圖，"
                    f"測試集 RMSE 為 {result.test_rmse:.2f}"
                ),
            )
            st.caption("藍：實際  橘虛線：預測")

with chart_right:
    with st.container(border=True, height="stretch"):
        st.markdown("**特徵重要性**")
        if result is None:
            with st.container(height=280, vertical_alignment="center"):
                st.caption("訓練完成後顯示各特徵重要度排序。")
        else:
            imp_df = result.importance_df.copy()
            max_imp = float(np.max(imp_df["重要性"].to_numpy(dtype=float)))
            bar_base = alt.Chart(imp_df).encode(
                y=alt.Y("特徵:N", sort="-x", title=None),
                x=alt.X(
                    "重要性:Q",
                    title="相對重要度",
                    scale=alt.Scale(domain=[0, max(max_imp * 1.18, 0.1)]),
                ),
                tooltip=[
                    alt.Tooltip("特徵:N", title="特徵"),
                    alt.Tooltip("占比 (%):Q", title="占比 (%)", format=".2f"),
                    alt.Tooltip("重要性:Q", title="正規化分數", format=".4f"),
                ],
            )
            bars = bar_base.mark_bar(
                color="#1B4F9C",
                cornerRadiusEnd=6,
                height=18,
            )
            labels = bar_base.mark_text(
                align="left",
                dx=6,
                color="#334155",
                fontSize=12,
            ).encode(text=alt.Text("占比 (%):Q", format=".1f"))
            imp_chart = (bars + labels).properties(height=260)
            st.altair_chart(
                imp_chart,
                alt="依模型計算之各特徵正規化重要度水平長條圖",
            )
            st.caption(result.importance_method)

csv_bytes = (
    result.eval_df.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")
    if result is not None
    else b""
)
model_bytes = serialize_model_bundle(result) if result is not None else b""

with st.container(horizontal=True):
    st.download_button(
        "下載預測結果 CSV",
        data=csv_bytes,
        file_name=f"gbp_futures_predictions_run_{result.run_id}.csv" if result else "predictions.csv",
        mime="text/csv",
        icon=":material/download:",
        disabled=(result is None),
        key="download_pred_csv_btn",
    )
    st.download_button(
        "下載模型 (.pkl)",
        data=model_bytes,
        file_name=f"gbp_futures_model_run_{result.run_id}.pkl" if result else "model.pkl",
        mime="application/octet-stream",
        icon=":material/inventory_2:",
        disabled=(result is None),
        key="download_model_pkl_btn",
    )

if result is not None:
    cv_exp = st.expander(
        f"檢視交叉驗證各折明細（{result.cv_mode_label}）",
        on_change="rerun",
    )
    if cv_exp.open:
        with cv_exp:
            st.dataframe(
                result.cv_fold_metrics,
                hide_index=True,
                column_config={
                    "RMSE": st.column_config.NumberColumn("RMSE", format="%.4f"),
                    "MAE": st.column_config.NumberColumn("MAE", format="%.4f"),
                    "R²": st.column_config.NumberColumn("R²", format="%.4f"),
                },
                alt="各驗證折訓練筆數、驗證筆數與 RMSE、MAE、R² 指標明細",
            )
