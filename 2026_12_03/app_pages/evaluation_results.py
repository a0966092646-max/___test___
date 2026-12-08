"""第 3 頁：評估結果。"""

from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from ml_pipeline import (
    BASELINE_COL,
    DATE_COL,
    TARGET_COL_DEFAULT,
    TrainingResult,
    compute_baseline_mae_recommended,
    compute_equal_scale_scatter_config,
)


def _render_placeholder_box(message: str) -> None:
    """在尚未訓練前顯示一致高度的圖表佔位框。"""
    with st.container(border=True, height=250, vertical_alignment="center"):
        st.caption(message)


df: pd.DataFrame = st.session_state["dataset_df"]
result: TrainingResult | None = st.session_state.get("latest_result")
history: list[dict[str, object]] = list(st.session_state.get("experiment_history", []))
baseline_rec_mae = compute_baseline_mae_recommended(
    df, target_col=str(st.session_state.get("target_col", TARGET_COL_DEFAULT))
)

header_left, header_right = st.columns([3.2, 1.0], vertical_alignment="center")
with header_left:
    st.title("評估結果")
    st.caption("訓練完成後，這裡顯示模型在保留測試期的表現，並與公式基準比較。")
with header_right:
    csv_bytes = (
        result.eval_df.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")
        if result is not None
        else b""
    )
    st.download_button(
        "下載預測結果 CSV",
        data=csv_bytes,
        file_name=f"ml_predictions_run_{result.run_id}.csv" if result else "ml_predictions.csv",
        mime="text/csv",
        width="stretch",
        disabled=(result is None),
        key="download_pred_csv",
    )

kpi_cols = st.columns(4)
if result is None:
    with kpi_cols[0]:
        st.metric(
            "基準 MAE (預測Y公式, 建議建模=1)",
            f"{baseline_rec_mae:.2f}" if baseline_rec_mae is not None else "—",
            border=True,
            height="stretch",
        )
    with kpi_cols[1]:
        st.metric("模型 MAE (測試期)", "—", border=True, height="stretch")
    with kpi_cols[2]:
        st.metric("RMSE", "—", border=True, height="stretch")
    with kpi_cols[3]:
        st.metric("R²", "—", border=True, height="stretch")
else:
    mae_delta = (
        f"{result.test_mae - result.baseline_test_mae:+.2f} vs 公式基準"
        if result.baseline_test_mae is not None
        else None
    )
    rmse_delta = (
        f"{result.test_rmse - result.baseline_test_rmse:+.2f} vs 公式基準"
        if result.baseline_test_rmse is not None
        else None
    )
    r2_delta = (
        f"{result.test_r2 - result.baseline_test_r2:+.4f} vs 公式基準"
        if result.baseline_test_r2 is not None
        else None
    )
    with kpi_cols[0]:
        st.metric(
            "基準 MAE (預測Y公式, 測試期)",
            f"{result.baseline_test_mae:.2f}" if result.baseline_test_mae is not None else "—",
            border=True,
            height="stretch",
        )
    with kpi_cols[1]:
        st.metric(
            "模型 MAE (測試期)",
            f"{result.test_mae:.2f}",
            delta=mae_delta,
            delta_color="inverse",
            border=True,
            height="stretch",
        )
    with kpi_cols[2]:
        st.metric(
            "RMSE",
            f"{result.test_rmse:.2f}",
            delta=rmse_delta,
            delta_color="inverse",
            border=True,
            height="stretch",
        )
    with kpi_cols[3]:
        st.metric(
            "R²",
            f"{result.test_r2:.4f}",
            delta=r2_delta,
            delta_color="normal",
            border=True,
            height="stretch",
        )
    rec_note = f" ｜ 全體建議建模=1 公式基準 MAE：{baseline_rec_mae:.2f}" if baseline_rec_mae is not None else ""
    st.caption(
        f"實驗 #{result.run_id}（{result.model_name}）｜ "
        f"{result.cv_folds} 折 TimeSeriesSplit CV 平均 MAE：{result.cv_mae_mean:.2f}、"
        f"RMSE：{result.cv_rmse_mean:.2f}、R²：{result.cv_r2_mean:.4f}{rec_note}"
    )

row1_left, row1_right = st.columns(2)

with row1_left:
    with st.container(border=True, height="stretch"):
        st.markdown("**預測值 vs 實際值**")
        if result is None:
            _render_placeholder_box("訓練後顯示散佈圖")
        else:
            eval_df = result.eval_df
            scatter_df = eval_df[["實際值", "預測值", DATE_COL]].copy()
            layout = compute_equal_scale_scatter_config(
                scatter_df["實際值"], scatter_df["預測值"]
            )
            grid_w = int(layout["grid_width"])
            grid_h = int(layout["grid_height"])
            grid_top = int(layout["grid_top"])

            scatter_series: list[dict[str, object]] = [
                {
                    "name": "測試樣本",
                    "type": "scatter",
                    "symbolSize": 6,
                    "itemStyle": {"color": "#2563EB", "opacity": 0.65},
                    "encode": {
                        "x": "實際值",
                        "y": "預測值",
                        "tooltip": [DATE_COL, "實際值", "預測值"],
                    },
                }
            ]
            line_start = float(layout["line_start"])
            line_end = float(layout["line_end"])
            if line_end > line_start:
                scatter_series.append(
                    {
                        "name": "預測 Y = 實際 Y",
                        "type": "line",
                        "silent": True,
                        "showSymbol": False,
                        "lineStyle": {"color": "#DC2626", "type": "dashed", "width": 1.5},
                        "data": [[line_start, line_start], [line_end, line_end]],
                    }
                )

            st.echarts_chart(
                {
                    "baseOption": {
                        "tooltip": {"trigger": "item"},
                        "legend": {"top": 0},
                        "grid": {
                            "top": grid_top,
                            "left": "center",
                            "width": grid_w,
                            "height": grid_h,
                        },
                        "dataset": {"source": scatter_df},
                        "xAxis": {
                            "type": "value",
                            "name": "實際 Y",
                            "nameLocation": "middle",
                            "nameGap": 26,
                            "min": layout["x_min"],
                            "max": layout["x_max"],
                        },
                        "yAxis": {
                            "type": "value",
                            "name": "預測 Y",
                            "min": layout["y_min"],
                            "max": layout["y_max"],
                        },
                        "series": scatter_series,
                    },
                    "media": layout["media"],
                },
                width="stretch",
                height=316,
                alt=f"{result.model_name} 測試期預測值與實際值散佈圖及 45 度預測 Y 等於實際 Y 虛線",
            )

with row1_right:
    with st.container(border=True, height="stretch"):
        header_ts_left, header_ts_right = st.columns([1.8, 1.0], vertical_alignment="center")
        with header_ts_left:
            st.markdown("**時間序列：實際 Y 與預測 Y**")
        with header_ts_right:
            show_formula = st.toggle(
                "顯示公式基準",
                value=True,
                key="show_formula_ts",
                disabled=(result is None or BASELINE_COL not in (result.eval_df.columns if result else [])),
            )
        if result is None:
            _render_placeholder_box("訓練後顯示折線圖（保留測試期 2020–2023）")
        else:
            eval_df = result.eval_df
            ts_cols = [DATE_COL, "實際值", "預測值"]
            series_spec: list[dict[str, object]] = [
                {
                    "name": "實際 Y",
                    "type": "line",
                    "showSymbol": False,
                    "lineStyle": {"width": 1.5, "color": "#64748B"},
                    "encode": {"x": DATE_COL, "y": "實際值"},
                },
                {
                    "name": "模型預測 Y",
                    "type": "line",
                    "showSymbol": False,
                    "lineStyle": {"width": 2, "color": "#2563EB"},
                    "encode": {"x": DATE_COL, "y": "預測值"},
                },
            ]
            if show_formula and BASELINE_COL in eval_df.columns:
                ts_cols.append(BASELINE_COL)
                series_spec.append(
                    {
                        "name": "公式基準 Y",
                        "type": "line",
                        "showSymbol": False,
                        "lineStyle": {"width": 1.5, "type": "dashed", "color": "#D97706"},
                        "encode": {"x": DATE_COL, "y": BASELINE_COL},
                    }
                )
            ts_df = eval_df[ts_cols].copy()
            st.echarts_chart(
                {
                    "tooltip": {"trigger": "axis"},
                    "legend": {"top": 0},
                    "grid": {"top": 34, "right": 18, "bottom": 62, "left": 48},
                    "dataset": {"source": ts_df},
                    "xAxis": {"type": "category", "boundaryGap": False},
                    "yAxis": {"type": "value", "name": "振幅(點)"},
                    "dataZoom": [
                        {"type": "inside"},
                        {"type": "slider", "height": 18, "bottom": 8},
                    ],
                    "series": series_spec,
                },
                height=300,
                alt=f"{result.test_label} 時間序列實際 Y 與模型預測 Y 走勢比較",
            )

row2_left, row2_right = st.columns(2)

with row2_left:
    with st.container(border=True, height="stretch"):
        st.markdown("**殘差分布**")
        if result is None:
            _render_placeholder_box("訓練後顯示直方圖")
        else:
            residuals = result.eval_df["殘差"].to_numpy(dtype=float)
            counts, edges = np.histogram(residuals, bins=24)
            centers = [round(float((edges[i] + edges[i + 1]) / 2.0), 1) for i in range(len(counts))]
            hist_df = pd.DataFrame(
                {
                    "殘差區間中點": [str(c) for c in centers],
                    "筆數": [int(c) for c in counts],
                }
            )
            st.echarts_chart(
                {
                    "tooltip": {"trigger": "axis"},
                    "grid": {"top": 24, "right": 16, "bottom": 42, "left": 48},
                    "dataset": {"source": hist_df},
                    "xAxis": {"type": "category", "name": "殘差 (實際 - 預測)", "nameLocation": "middle", "nameGap": 26},
                    "yAxis": {"type": "value", "name": "筆數"},
                    "series": [
                        {
                            "name": "樣本數",
                            "type": "bar",
                            "itemStyle": {"color": "#3B82F6", "borderRadius": [3, 3, 0, 0]},
                            "encode": {"x": "殘差區間中點", "y": "筆數"},
                        }
                    ],
                },
                height=280,
                alt="測試期預測殘差分布直方圖",
            )

with row2_right:
    with st.container(border=True, height="stretch"):
        st.markdown("**特徵重要度**")
        if result is None:
            _render_placeholder_box("訓練後顯示 range_ma20、range_pts、regime_post_2011 的重要度")
        else:
            imp_df = result.importance_df.sort_values("重要性", ascending=True).copy()
            imp_df["百分比"] = (imp_df["重要性"] * 100.0).round(2)
            st.echarts_chart(
                {
                    "tooltip": {"trigger": "axis", "valueFormatter": "%.2f%%"},
                    "grid": {"top": 18, "right": 28, "bottom": 34, "left": 125},
                    "dataset": {"source": imp_df[["特徵", "百分比"]]},
                    "xAxis": {"type": "value", "name": "重要度 (%)", "max": 100},
                    "yAxis": {"type": "category"},
                    "series": [
                        {
                            "name": "特徵重要度",
                            "type": "bar",
                            "barWidth": 20,
                            "itemStyle": {"color": "#2563EB", "borderRadius": [0, 4, 4, 0]},
                            "encode": {"x": "百分比", "y": "特徵"},
                        }
                    ],
                },
                height=280,
                alt="模型特徵重要度排序長條圖",
            )

with st.container(border=True):
    exp_header_left, exp_header_right = st.columns([1.0, 5.0], vertical_alignment="center")
    with exp_header_left:
        st.markdown("**實驗紀錄**")
    with exp_header_right:
        if not history:
            st.badge("尚無紀錄", color="blue")
        else:
            st.badge(f"{len(history)} 筆紀錄", color="blue")

    if not history:
        st.caption("每次訓練會在此新增一列（模型、特徵、MAE、RMSE、R²），方便比較不同設定。")
    else:
        hist_df = pd.DataFrame(history)
        st.dataframe(
            hist_df,
            hide_index=True,
            column_config={
                "CV MAE": st.column_config.NumberColumn("CV MAE", format="%.2f"),
                "測試 MAE": st.column_config.NumberColumn("測試 MAE", format="%.2f"),
                "基準 MAE": st.column_config.NumberColumn("基準 MAE", format="%.2f"),
                "RMSE": st.column_config.NumberColumn("RMSE", format="%.2f"),
                "R²": st.column_config.NumberColumn("R²", format="%.4f"),
            },
            alt="歷次訓練實驗設定與評估指標紀錄表",
        )
