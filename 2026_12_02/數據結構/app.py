"""房產特徵（Feature）與標籤（Label）視覺化比較 Streamlit 應用程式。"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from charts import (
    build_correlation_heatmap,
    build_correlation_ranking_chart,
    build_district_boxplot,
    build_district_mean_bar_chart,
    build_feature_vs_label_chart,
    build_mini_feature_chart,
)
from data_utils import (
    DATASET_PATH,
    FEATURE_COLUMNS,
    LABEL_COLUMN,
    NUMERIC_FEATURES,
    build_structure_summary,
    compute_correlation_matrix,
    compute_district_summary,
    compute_label_correlations,
    load_housing_dataset,
    sanitize_edited_dataframe,
    split_features_and_label,
)

st.set_page_config(
    page_title="房產特徵與標籤視覺化分析",
    page_icon=":material/analytics:",
    layout="wide",
)


@st.cache_data(show_spinner=False)
def get_base_dataset() -> pd.DataFrame:
    """讀取並快取原始房產資料集 CSV。"""
    return load_housing_dataset(DATASET_PATH)


def _init_session_state() -> None:
    """集中初始化頁面所需的 Session State 鍵值。"""
    if "editor_version" not in st.session_state:
        st.session_state["editor_version"] = 0
    if "filter_version" not in st.session_state:
        st.session_state["filter_version"] = 0


def _reset_simulation_data() -> None:
    """重置編輯表格與篩選條件至原始資料集狀態（不覆寫磁碟 CSV）。"""
    old_editor_key = f"house_editor_{st.session_state['editor_version']}"
    if old_editor_key in st.session_state:
        del st.session_state[old_editor_key]
    st.session_state["editor_version"] += 1
    st.session_state["filter_version"] += 1


_init_session_state()
base_df = get_base_dataset()

st.title(":material/home_work: 房產特徵（Feature）與標籤（Label）視覺化比較")
st.caption(
    "資料來源：房產資料集.csv ｜ 以特徵矩陣 X（建築坪數、屋齡_年、行政區域、捷運距離_公尺）對照標籤向量 y（房屋總價_萬元）"
)

kpi_slot = st.container()

tab_compare, tab_overview, tab_structure = st.tabs(
    [
        ":material/scatter_plot: Feature vs Label 互動圖表",
        ":material/grid_view: 全特徵與相關性總覽",
        ":material/table_chart: 數據結構 X/y 與資料編輯",
    ]
)

# 先處理分頁 3 的互動編輯表，讓側邊欄篩選器與前兩個分頁能即時反映最新模擬資料
with tab_structure:
    st.subheader("互動式模擬資料編輯（僅暫存於目前工作階段）")
    st.caption(
        "可直接修改現有數值或點擊表格最下方「+」新增模擬房屋資料，所有圖表與數據結構摘要將即時更新，不會覆寫原始 CSV。"
    )
    editor_key = f"house_editor_{st.session_state['editor_version']}"
    raw_edited_df = st.data_editor(
        base_df,
        key=editor_key,
        num_rows="dynamic",
        hide_index=False,
        column_config={
            "建築坪數": st.column_config.NumberColumn(
                "建築坪數 (坪)",
                min_value=1.0,
                max_value=500.0,
                step=0.5,
                format="%.1f",
                required=True,
            ),
            "屋齡_年": st.column_config.NumberColumn(
                "屋齡_年",
                min_value=0,
                max_value=100,
                step=1,
                format="%d",
                required=True,
            ),
            "行政區域": st.column_config.TextColumn(
                "行政區域",
                max_chars=20,
                required=True,
            ),
            "捷運距離_公尺": st.column_config.NumberColumn(
                "捷運距離_公尺",
                min_value=0,
                max_value=10000,
                step=10,
                format="%d",
                required=True,
            ),
            "房屋總價_萬元": st.column_config.NumberColumn(
                "房屋總價_萬元 (Label y)",
                min_value=100,
                max_value=50000,
                step=10,
                format="%d",
                required=True,
            ),
        },
        alt="可編輯與新增模擬資料的房產資料表",
    )

working_df = sanitize_edited_dataframe(raw_edited_df)
has_sim_changes = not working_df.equals(base_df)

# 側邊欄篩選與重置控制項
with st.sidebar:
    st.header(":material/tune: 資料篩選與管理")

    filter_v = st.session_state["filter_version"]
    all_districts = sorted(working_df["行政區域"].astype(str).unique().tolist())

    if all_districts:
        if len(all_districts) <= 5:
            selected_districts = st.pills(
                "行政區域",
                options=all_districts,
                default=all_districts,
                selection_mode="multi",
                key=f"district_pills_{filter_v}",
            )
        else:
            selected_districts = st.multiselect(
                "行政區域",
                options=all_districts,
                default=all_districts,
                key=f"district_multi_{filter_v}",
            )
    else:
        selected_districts = []

    area_range: tuple[float, float] | None = None
    age_range: tuple[int, int] | None = None
    mrt_range: tuple[int, int] | None = None

    if not working_df.empty:
        area_min = float(working_df["建築坪數"].min())
        area_max = float(working_df["建築坪數"].max())
        if area_min < area_max:
            area_range = st.slider(
                "建築坪數範圍（坪）",
                min_value=area_min,
                max_value=area_max,
                value=(area_min, area_max),
                step=0.5,
                key=f"area_slider_{filter_v}",
            )

        age_min = int(working_df["屋齡_年"].min())
        age_max = int(working_df["屋齡_年"].max())
        if age_min < age_max:
            age_range = st.slider(
                "屋齡範圍（年）",
                min_value=age_min,
                max_value=age_max,
                value=(age_min, age_max),
                step=1,
                key=f"age_slider_{filter_v}",
            )

        mrt_min = int(working_df["捷運距離_公尺"].min())
        mrt_max = int(working_df["捷運距離_公尺"].max())
        if mrt_min < mrt_max:
            mrt_range = st.slider(
                "捷運距離範圍（公尺）",
                min_value=mrt_min,
                max_value=mrt_max,
                value=(mrt_min, mrt_max),
                step=10,
                key=f"mrt_slider_{filter_v}",
            )

    st.divider()
    if has_sim_changes:
        st.info(
            f"目前已套用模擬變更（原始 {len(base_df)} 筆 → 目前 {len(working_df)} 筆）。",
            title="工作階段模擬狀態",
        )
    else:
        st.caption(f"目前顯示原始資料集（共 {len(working_df)} 筆）。")

    st.button(
        "重置資料與篩選",
        icon=":material/restart_alt:",
        width="stretch",
        key="reset_data_btn",
        on_click=_reset_simulation_data,
    )

# 套用側邊欄篩選條件
filtered_df = working_df.copy()
if not filtered_df.empty:
    if selected_districts is not None:
        filtered_df = filtered_df[filtered_df["行政區域"].astype(str).isin(selected_districts)]
    if area_range is not None:
        filtered_df = filtered_df[
            filtered_df["建築坪數"].between(area_range[0], area_range[1])
        ]
    if age_range is not None:
        filtered_df = filtered_df[
            filtered_df["屋齡_年"].between(age_range[0], age_range[1])
        ]
    if mrt_range is not None:
        filtered_df = filtered_df[
            filtered_df["捷運距離_公尺"].between(mrt_range[0], mrt_range[1])
        ]
    filtered_df = filtered_df.reset_index(drop=True)

# 頂部 KPI 摘要列
with kpi_slot:
    if filtered_df.empty:
        st.warning(
            "目前的篩選條件或編輯內容沒有符合的有效資料，請調整側邊欄篩選或點擊「重置資料與篩選」。",
            title="無符合的資料",
        )
    else:
        avg_price = float(filtered_df[LABEL_COLUMN].mean())
        avg_area = float(filtered_df["建築坪數"].mean())
        avg_unit_price = float(
            (filtered_df[LABEL_COLUMN] / filtered_df["建築坪數"]).mean()
        )
        with st.container(horizontal=True):
            st.metric(
                "顯示樣本數",
                f"{len(filtered_df)} / {len(working_df)} 筆",
                border=True,
            )
            st.metric(
                "平均房屋總價 (Label)",
                f"{avg_price:,.0f} 萬元",
                border=True,
            )
            st.metric(
                "平均建築坪數",
                f"{avg_area:.1f} 坪",
                border=True,
            )
            st.metric(
                "平均估算單價",
                f"{avg_unit_price:.1f} 萬/坪",
                border=True,
            )

# 分頁 1：Feature vs Label 互動圖表
with tab_compare:
    if filtered_df.empty:
        st.info("請先在側邊欄放寬篩選條件或在分頁 3 補齊資料以檢視比較圖表。")
    else:
        with st.container(border=True):
            ctrl_left, ctrl_right = st.columns([3, 2], vertical_alignment="bottom")
            with ctrl_left:
                selected_feature = st.segmented_control(
                    "選擇比較特徵（X 軸）",
                    options=FEATURE_COLUMNS,
                    default="建築坪數",
                    key="selected_feature_ctrl",
                )
                active_feature = selected_feature or "建築坪數"
            with ctrl_right:
                is_categorical = active_feature == "行政區域"
                with st.container(horizontal=True, vertical_alignment="bottom"):
                    color_by_district = st.toggle(
                        "依行政區域著色",
                        value=True,
                        disabled=is_categorical,
                        key="toggle_color_district",
                    )
                    show_trendline = st.toggle(
                        "顯示線性趨勢線",
                        value=True,
                        disabled=is_categorical,
                        key="toggle_trendline",
                    )

            main_chart = build_feature_vs_label_chart(
                filtered_df,
                feature_col=active_feature,
                color_by_district=color_by_district,
                show_trendline=show_trendline,
            )
            st.altair_chart(
                main_chart,
                alt=f"{active_feature} 與 {LABEL_COLUMN} 的關係比較圖",
            )

        st.space("small")
        district_summary_df = compute_district_summary(filtered_df)
        col_box, col_bar = st.columns(2)
        with col_box:
            with st.container(border=True):
                st.altair_chart(
                    build_district_boxplot(filtered_df),
                    alt="各行政區域房屋總價盒鬚與樣本分佈圖",
                )
        with col_bar:
            with st.container(border=True):
                st.altair_chart(
                    build_district_mean_bar_chart(district_summary_df),
                    alt="各行政區域平均房屋總價長條圖",
                )

        with st.container(border=True):
            st.subheader("各行政區域統計摘要")
            st.dataframe(
                district_summary_df,
                hide_index=True,
                column_config={
                    "件數": st.column_config.NumberColumn("樣本件數", format="%d"),
                    "平均總價_萬元": st.column_config.NumberColumn("平均總價 (萬元)", format="%.1f"),
                    "中位數總價_萬元": st.column_config.NumberColumn("中位數總價 (萬元)", format="%.1f"),
                    "平均坪數": st.column_config.NumberColumn("平均坪數 (坪)", format="%.1f"),
                    "平均單價_萬元每坪": st.column_config.NumberColumn("平均單價 (萬/坪)", format="%.1f"),
                },
                alt="各行政區域房屋總價與單價統計摘要表",
            )

# 分頁 2：全特徵與相關性總覽
with tab_overview:
    if filtered_df.empty:
        st.info("請先在側邊欄放寬篩選條件或在分頁 3 補齊資料以檢視全特徵總覽。")
    else:
        with st.container(border=True):
            st.subheader("三個數值特徵 vs 房屋總價（並排對照）")
            st.caption("同時觀察建築坪數、屋齡與捷運距離對房屋總價的斜率方向與聚集型態。")
            feat_cols = st.columns(3)
            for idx, feat in enumerate(NUMERIC_FEATURES):
                with feat_cols[idx]:
                    st.altair_chart(
                        build_mini_feature_chart(filtered_df, feat),
                        alt=f"{feat} 對 {LABEL_COLUMN} 散佈圖",
                    )

        st.space("small")
        if len(filtered_df) < 2:
            st.info(
                "計算 Pearson 相關係數至少需要 2 筆以上的有效資料。",
                title="資料筆數不足",
            )
        else:
            corr_rank_df = compute_label_correlations(filtered_df)
            corr_matrix_df = compute_correlation_matrix(filtered_df)
            col_rank, col_heat = st.columns(2)
            with col_rank:
                with st.container(border=True):
                    st.altair_chart(
                        build_correlation_ranking_chart(corr_rank_df),
                        alt="數值特徵與房屋總價相關係數排行長條圖",
                    )
            with col_heat:
                with st.container(border=True):
                    st.altair_chart(
                        build_correlation_heatmap(corr_matrix_df),
                        alt="數值特徵與標籤相關係數熱力圖",
                    )

# 分頁 3 下半部：數據結構 X / y 即時對照區
with tab_structure:
    st.space("small")
    X_full, y_full = split_features_and_label(working_df)
    X_filtered, y_filtered = split_features_and_label(filtered_df)

    with st.container(border=True):
        st.subheader("特徵矩陣 X 與標籤向量 y 數據結構（同步對應 Notebook）")
        with st.container(horizontal=True):
            st.metric(
                "X.shape（目前篩選）",
                f"({X_filtered.shape[0]}, {X_filtered.shape[1]})",
                border=True,
            )
            st.metric(
                "y.shape（目前篩選）",
                f"({y_filtered.shape[0]},)",
                border=True,
            )
            st.metric(
                "完整工作集 X.shape",
                f"({X_full.shape[0]}, {X_full.shape[1]})",
                border=True,
            )
            st.metric(
                "完整工作集 y.shape",
                f"({y_full.shape[0]},)",
                border=True,
            )

        summary_df = build_structure_summary(X_filtered, y_filtered)
        st.dataframe(
            summary_df,
            hide_index=True,
            alt="特徵矩陣 X 與標籤向量 y 的欄位型態與數值範圍摘要",
        )

    st.space("small")
    col_x, col_y = st.columns([3, 1])
    with col_x:
        with st.container(border=True):
            st.markdown("**特徵矩陣 `X`（2D DataFrame，4 個特徵欄位）**")
            st.dataframe(
                X_filtered,
                alt="特徵矩陣 X 資料預覽",
            )
    with col_y:
        with st.container(border=True):
            st.markdown("**標籤向量 `y`（1D Series，`房屋總價_萬元`）**")
            st.dataframe(
                y_filtered.to_frame(name=LABEL_COLUMN),
                alt="標籤向量 y 資料預覽",
            )
