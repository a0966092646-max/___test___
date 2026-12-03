"""房產特徵與標籤 Altair 互動圖表建構模組。"""

from __future__ import annotations

import altair as alt
import pandas as pd

from data_utils import (
    FEATURE_UNITS,
    LABEL_COLUMN,
    NUMERIC_COLUMNS,
    NUMERIC_FEATURES,
)


def _prepare_plot_df(df: pd.DataFrame) -> pd.DataFrame:
    """建立供 Altair 使用的乾淨 DataFrame（轉為純字串與數值避免 Arrow 序列問題）。"""
    plot_df = df.copy()
    plot_df["行政區域"] = plot_df["行政區域"].astype(str)
    plot_df["單價_萬元每坪"] = (
        plot_df[LABEL_COLUMN] / plot_df["建築坪數"].where(plot_df["建築坪數"] > 0)
    ).round(1)
    plot_df["筆次"] = [f"#{i + 1}" for i in range(len(plot_df))]
    return plot_df


def _common_tooltips() -> list[alt.Tooltip]:
    """回傳房屋資料標準懸停提示欄位。"""
    return [
        alt.Tooltip("筆次:N", title="樣本編號"),
        alt.Tooltip("行政區域:N", title="行政區域"),
        alt.Tooltip("建築坪數:Q", title="建築坪數 (坪)", format=".1f"),
        alt.Tooltip("屋齡_年:Q", title="屋齡 (年)", format="d"),
        alt.Tooltip("捷運距離_公尺:Q", title="捷運距離 (公尺)", format="d"),
        alt.Tooltip(f"{LABEL_COLUMN}:Q", title="房屋總價 (萬元)", format=",.0f"),
        alt.Tooltip("單價_萬元每坪:Q", title="估算單價 (萬/坪)", format=".1f"),
    ]


def build_feature_vs_label_chart(
    df: pd.DataFrame,
    feature_col: str,
    color_by_district: bool = True,
    show_trendline: bool = True,
) -> alt.Chart | alt.LayerChart:
    """繪製單一特徵 (X) 與標籤房屋總價 (Y) 的互動比較圖。"""
    plot_df = _prepare_plot_df(df)
    unit = FEATURE_UNITS.get(feature_col, "")
    x_title = f"{feature_col} ({unit})" if unit and feature_col != "行政區域" else feature_col

    if feature_col == "行政區域":
        box = (
            alt.Chart(plot_df)
            .mark_boxplot(size=36, opacity=0.45)
            .encode(
                x=alt.X("行政區域:N", title="行政區域", sort="-y"),
                y=alt.Y(f"{LABEL_COLUMN}:Q", title="房屋總價 (萬元)"),
                color=alt.Color("行政區域:N", legend=alt.Legend(title="行政區域")),
            )
        )
        points = (
            alt.Chart(plot_df)
            .mark_circle(size=120, opacity=0.9)
            .encode(
                x=alt.X("行政區域:N", sort="-y"),
                y=alt.Y(f"{LABEL_COLUMN}:Q"),
                color=alt.Color("行政區域:N", legend=None),
                tooltip=_common_tooltips(),
            )
        )
        return (
            alt.layer(box, points)
            .properties(
                title=f"{feature_col} 與 {LABEL_COLUMN} 分佈比較",
                height=380,
            )
            .interactive()
        )

    color_encoding = (
        alt.Color("行政區域:N", legend=alt.Legend(title="行政區域"))
        if color_by_district
        else alt.value("#0F766E")
    )

    scatter = (
        alt.Chart(plot_df)
        .mark_circle(size=140, opacity=0.9)
        .encode(
            x=alt.X(f"{feature_col}:Q", title=x_title, scale=alt.Scale(zero=False)),
            y=alt.Y(f"{LABEL_COLUMN}:Q", title="房屋總價 (萬元)", scale=alt.Scale(zero=False)),
            color=color_encoding,
            tooltip=_common_tooltips(),
        )
    )

    layers: list[alt.Chart] = [scatter]
    if show_trendline and len(plot_df) >= 2 and plot_df[feature_col].nunique() > 1:
        trend = (
            alt.Chart(plot_df)
            .transform_regression(feature_col, LABEL_COLUMN)
            .mark_line(color="#0F172A", strokeDash=[6, 4], strokeWidth=2)
            .encode(
                x=alt.X(f"{feature_col}:Q"),
                y=alt.Y(f"{LABEL_COLUMN}:Q"),
            )
        )
        layers.append(trend)

    return (
        alt.layer(*layers)
        .properties(
            title=f"{feature_col} 與 {LABEL_COLUMN} 關係散佈圖",
            height=380,
        )
        .interactive()
    )


def build_district_boxplot(df: pd.DataFrame) -> alt.LayerChart:
    """繪製各行政區域的房屋總價盒鬚與樣本分佈圖。"""
    plot_df = _prepare_plot_df(df)
    box = (
        alt.Chart(plot_df)
        .mark_boxplot(size=34, opacity=0.45)
        .encode(
            x=alt.X("行政區域:N", title="行政區域", sort="-y"),
            y=alt.Y(f"{LABEL_COLUMN}:Q", title="房屋總價 (萬元)"),
            color=alt.Color("行政區域:N", legend=None),
        )
    )
    points = (
        alt.Chart(plot_df)
        .mark_circle(size=100, opacity=0.9)
        .encode(
            x=alt.X("行政區域:N", sort="-y"),
            y=alt.Y(f"{LABEL_COLUMN}:Q"),
            color=alt.Color("行政區域:N", legend=None),
            tooltip=_common_tooltips(),
        )
    )
    return (
        alt.layer(box, points)
        .properties(title="各行政區域總價分佈（盒鬚圖＋樣本點）", height=320)
    )


def build_district_mean_bar_chart(summary_df: pd.DataFrame) -> alt.LayerChart:
    """繪製各行政區域平均房屋總價長條圖與數值標註。"""
    bars = (
        alt.Chart(summary_df)
        .mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6, size=48)
        .encode(
            x=alt.X("行政區域:N", title="行政區域", sort="-y"),
            y=alt.Y("平均總價_萬元:Q", title="平均房屋總價 (萬元)"),
            color=alt.Color("行政區域:N", legend=None),
            tooltip=[
                alt.Tooltip("行政區域:N", title="行政區域"),
                alt.Tooltip("件數:Q", title="樣本件數"),
                alt.Tooltip("平均總價_萬元:Q", title="平均總價 (萬元)", format=",.1f"),
                alt.Tooltip("中位數總價_萬元:Q", title="中位數總價 (萬元)", format=",.1f"),
                alt.Tooltip("平均單價_萬元每坪:Q", title="平均單價 (萬/坪)", format=".1f"),
            ],
        )
    )
    labels = (
        alt.Chart(summary_df)
        .mark_text(dy=-8, fontSize=12, fontWeight="bold", color="#0F172A")
        .encode(
            x=alt.X("行政區域:N", sort="-y"),
            y=alt.Y("平均總價_萬元:Q"),
            text=alt.Text("平均總價_萬元:Q", format=",.0f"),
        )
    )
    return alt.layer(bars, labels).properties(title="各行政區域平均房屋總價", height=320)


def build_mini_feature_chart(df: pd.DataFrame, feature_col: str) -> alt.LayerChart:
    """繪製全特徵並排總覽用的單一數值特徵對照圖。"""
    plot_df = _prepare_plot_df(df)
    unit = FEATURE_UNITS.get(feature_col, "")
    x_title = f"{feature_col} ({unit})" if unit else feature_col

    scatter = (
        alt.Chart(plot_df)
        .mark_circle(size=105, opacity=0.9)
        .encode(
            x=alt.X(f"{feature_col}:Q", title=x_title, scale=alt.Scale(zero=False)),
            y=alt.Y(f"{LABEL_COLUMN}:Q", title="總價 (萬元)", scale=alt.Scale(zero=False)),
            color=alt.Color("行政區域:N", legend=alt.Legend(title="行政區域", orient="bottom")),
            tooltip=_common_tooltips(),
        )
    )

    layers: list[alt.Chart] = [scatter]
    if len(plot_df) >= 2 and plot_df[feature_col].nunique() > 1:
        trend = (
            alt.Chart(plot_df)
            .transform_regression(feature_col, LABEL_COLUMN)
            .mark_line(color="#334155", strokeDash=[5, 3], strokeWidth=1.8)
            .encode(
                x=alt.X(f"{feature_col}:Q"),
                y=alt.Y(f"{LABEL_COLUMN}:Q"),
            )
        )
        layers.append(trend)

    return alt.layer(*layers).properties(title=f"{feature_col} vs {LABEL_COLUMN}", height=280)


def build_correlation_ranking_chart(corr_rank_df: pd.DataFrame) -> alt.LayerChart:
    """繪製各數值特徵與房屋總價的相關係數排行長條圖。"""
    bars = (
        alt.Chart(corr_rank_df)
        .mark_bar(cornerRadius=4, size=28)
        .encode(
            x=alt.X(
                "相關係數:Q",
                title="Pearson 相關係數 (r)",
                scale=alt.Scale(domain=[-1.2, 1.2]),
            ),
            y=alt.Y("特徵名稱:N", title=None, sort="-x"),
            color=alt.Color(
                "關聯方向:N",
                scale=alt.Scale(domain=["正相關", "負相關"], range=["#0F766E", "#DC2626"]),
                legend=alt.Legend(title="關聯方向", orient="bottom"),
            ),
            tooltip=[
                alt.Tooltip("特徵名稱:N", title="特徵"),
                alt.Tooltip("相關係數:Q", title="相關係數 r", format=".3f"),
                alt.Tooltip("關聯方向:N", title="關聯方向"),
            ],
        )
    )
    pos_labels = (
        alt.Chart(corr_rank_df)
        .transform_filter(alt.datum["相關係數"] >= 0)
        .mark_text(align="left", dx=6, fontSize=12, fontWeight="bold", color="#0F172A")
        .encode(
            x=alt.X("相關係數:Q"),
            y=alt.Y("特徵名稱:N", sort="-x"),
            text=alt.Text("相關係數:Q", format="+.2f"),
        )
    )
    neg_labels = (
        alt.Chart(corr_rank_df)
        .transform_filter(alt.datum["相關係數"] < 0)
        .mark_text(align="right", dx=-6, fontSize=12, fontWeight="bold", color="#0F172A")
        .encode(
            x=alt.X("相關係數:Q"),
            y=alt.Y("特徵名稱:N", sort="-x"),
            text=alt.Text("相關係數:Q", format="+.2f"),
        )
    )
    zero_rule = (
        alt.Chart(pd.DataFrame({"x": [0]}))
        .mark_rule(color="#94A3B8", strokeDash=[4, 4])
        .encode(x="x:Q")
    )
    return alt.layer(zero_rule, bars, pos_labels, neg_labels).properties(
        title="數值特徵對「房屋總價_萬元」相關係數",
        height=320,
    )


def build_correlation_heatmap(corr_df: pd.DataFrame) -> alt.LayerChart:
    """繪製數值特徵與標籤的相關係數熱力圖。"""
    base = alt.Chart(corr_df).encode(
        x=alt.X("變數X:N", title=None, sort=NUMERIC_COLUMNS),
        y=alt.Y("變數Y:N", title=None, sort=NUMERIC_COLUMNS),
    )
    rects = base.mark_rect().encode(
        color=alt.Color(
            "相關係數:Q",
            scale=alt.Scale(domain=[-1, 0, 1], range=["#DC2626", "#F8FAFC", "#0F766E"]),
            legend=alt.Legend(title="相關係數"),
        ),
        tooltip=[
            alt.Tooltip("變數X:N", title="變數 X"),
            alt.Tooltip("變數Y:N", title="變數 Y"),
            alt.Tooltip("相關係數:Q", title="相關係數 r", format=".3f"),
        ],
    )
    text = base.mark_text(fontSize=12, fontWeight="bold").encode(
        text=alt.Text("相關係數:Q", format=".2f"),
        color=alt.condition(
            "abs(datum.相關係數) > 0.45",
            alt.value("#FFFFFF"),
            alt.value("#0F172A"),
        ),
    )
    return alt.layer(rects, text).properties(
        title="數值特徵與標籤相關係數熱力圖",
        height=320,
    )
