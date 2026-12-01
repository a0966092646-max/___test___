"""廣告投放銷售預測 Streamlit 應用程式。"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from ml_pipeline import (
    DEFAULT_DATASET_PATH,
    MODEL_REGISTRY,
    FeatureSchema,
    TrainingResult,
    get_numeric_columns,
    load_csv,
    predict_batch,
    predict_single,
    train_regression_model,
)

PRIMARY_RED = "#C92A2A"

st.set_page_config(
    page_title="廣告投放銷售預測",
    page_icon=":material/monitoring:",
    layout="wide",
)


@st.cache_data(show_spinner=False)
def load_default_dataset(path_str: str) -> pd.DataFrame:
    """讀取專案預設的 advSale.csv 資料集並快取。"""
    return load_csv(Path(path_str))


@st.cache_data(show_spinner=False)
def load_uploaded_dataset(file_bytes: bytes, file_name: str) -> pd.DataFrame:
    """解析使用者上傳的 CSV 檔案位元組並快取。"""
    _ = file_name
    return load_csv(BytesIO(file_bytes))


def _sync_features_after_target_change() -> None:
    """當目標欄位變更時，自動從已選特徵中移除該目標欄位。"""
    target = st.session_state.get("target_col")
    current_features: list[str] = st.session_state.get("feature_cols", [])
    if target and target in current_features:
        st.session_state["feature_cols"] = [c for c in current_features if c != target]


def _default_input_map(schemas: list[FeatureSchema]) -> dict[str, float | str]:
    """依各特徵中位數或預設類別建立初始預測輸入值字典。"""
    defaults: dict[str, float | str] = {}
    for schema in schemas:
        if schema.kind == "numeric":
            defaults[schema.name] = float(schema.default_num or 0.0)
        else:
            defaults[schema.name] = str(schema.default_cat or "")
    return defaults


def _init_session_state() -> None:
    """集中初始化所有需要的 Session State 鍵值。"""
    defaults: dict[str, object] = {
        "training_result": None,
        "dataset_sig": None,
        "latest_prediction": None,
        "pred_inputs": {},
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _reset_prediction_widget_keys(schemas: list[FeatureSchema]) -> None:
    """重新訓練模型後清除舊的預測輸入元件狀態，讓預測值依新模型預設重置。"""
    for prefix in ("eval", "tab"):
        for schema in schemas:
            key = f"{prefix}_input_{schema.name}"
            if key in st.session_state:
                del st.session_state[key]


def _run_training(
    df: pd.DataFrame,
    feature_cols: list[str],
    target_col: str,
    model_name: str,
    test_pct: int,
    random_state: int,
) -> None:
    """執行模型訓練並更新 Session State 中的訓練結果與預設預測。"""
    result = train_regression_model(
        df=df,
        feature_cols=feature_cols,
        target_col=target_col,
        model_name=model_name,
        test_size=test_pct / 100.0,
        random_state=random_state,
    )
    st.session_state["training_result"] = result
    _reset_prediction_widget_keys(result.feature_schemas)
    pred_inputs = _default_input_map(result.feature_schemas)
    st.session_state["pred_inputs"] = pred_inputs
    st.session_state["latest_prediction"] = predict_single(result, pred_inputs)


def _render_actual_vs_pred_chart(eval_df: pd.DataFrame, target_col: str) -> None:
    """繪製預測值 vs 實際值散佈圖與 y=x 對角參考線。"""
    plot_df = (
        eval_df.sample(n=1500, random_state=42) if len(eval_df) > 1500 else eval_df
    )
    min_val = float(
        min(
            plot_df["實際值"].to_numpy(dtype=float).min(),
            plot_df["預測值"].to_numpy(dtype=float).min(),
        )
    )
    max_val = float(
        max(
            plot_df["實際值"].to_numpy(dtype=float).max(),
            plot_df["預測值"].to_numpy(dtype=float).max(),
        )
    )
    pad = (max_val - min_val) * 0.05 or 1.0
    domain = [min_val - pad, max_val + pad]

    diag_df = pd.DataFrame(
        {"實際值": [domain[0], domain[1]], "預測值": [domain[0], domain[1]]}
    )

    scatter = (
        alt.Chart(plot_df)
        .mark_circle(size=45, opacity=0.45, color=PRIMARY_RED)
        .encode(
            x=alt.X(
                "實際值:Q",
                title=f"實際{target_col}",
                scale=alt.Scale(domain=domain),
            ),
            y=alt.Y(
                "預測值:Q",
                title=f"預測{target_col}",
                scale=alt.Scale(domain=domain),
            ),
            tooltip=[
                alt.Tooltip("實際值:Q", title="實際值", format=",.2f"),
                alt.Tooltip("預測值:Q", title="預測值", format=",.2f"),
                alt.Tooltip("殘差:Q", title="殘差", format=",.2f"),
            ],
        )
    )

    diagonal = (
        alt.Chart(diag_df)
        .mark_line(strokeDash=[6, 4], color="#6B7280", strokeWidth=1.5)
        .encode(x="實際值:Q", y="預測值:Q")
    )

    chart = (diagonal + scatter).properties(height=320)
    st.altair_chart(
        chart,
        width="stretch",
        alt=f"預測{target_col}對實際{target_col}的散佈圖與理想對角參考線",
    )


def _render_feature_importance_chart(importance_df: pd.DataFrame) -> None:
    """繪製特徵重要性水平長條圖。"""
    bars = (
        alt.Chart(importance_df)
        .mark_bar(color=PRIMARY_RED, cornerRadiusEnd=4)
        .encode(
            x=alt.X("重要性:Q", title="相對重要性", axis=alt.Axis(format=".0%")),
            y=alt.Y("特徵:N", title=None, sort="-x"),
            tooltip=[
                alt.Tooltip("特徵:N", title="特徵"),
                alt.Tooltip("重要性:Q", title="重要性佔比", format=".2%"),
            ],
        )
    )

    labels = (
        alt.Chart(importance_df)
        .mark_text(align="left", baseline="middle", dx=6, color="#374151")
        .encode(
            x=alt.X("重要性:Q"),
            y=alt.Y("特徵:N", sort="-x"),
            text=alt.Text("重要性:Q", format=".1%"),
        )
    )

    max_imp = (
        float(importance_df["重要性"].to_numpy(dtype=float).max())
        if not importance_df.empty
        else 1.0
    )
    chart = (bars + labels).encode(
        x=alt.X(
            "重要性:Q",
            title="相對重要性",
            scale=alt.Scale(domain=[0, min(1.15, max_imp * 1.18)]),
            axis=alt.Axis(format=".0%"),
        )
    ).properties(height=320)

    top_feature = str(importance_df.iloc[0]["特徵"]) if not importance_df.empty else ""
    st.altair_chart(
        chart,
        width="stretch",
        alt=f"模型特徵重要性長條圖，最高為{top_feature}",
    )


def _render_prediction_card(
    result: TrainingResult,
    key_prefix: str,
    show_comparison: bool = False,
) -> None:
    """渲染單筆銷售額預測互動卡片（共用元件，以 key_prefix 區隔元件鍵）。"""
    with st.container(border=True):
        st.subheader("銷售預測", anchor=False)
        left_col, right_col = st.columns([2, 1], gap="large")

        saved_inputs: dict[str, float | str] = dict(
            st.session_state.get("pred_inputs", {})
        )
        current_inputs: dict[str, float | str] = {}

        with left_col:
            for schema in result.feature_schemas:
                widget_key = f"{key_prefix}_input_{schema.name}"
                if schema.kind == "numeric":
                    min_v = float(schema.min_val or 0.0)
                    max_v = float(schema.max_val or 100.0)
                    if widget_key not in st.session_state:
                        raw_val = float(
                            saved_inputs.get(schema.name, schema.default_num or min_v)
                        )
                        st.session_state[widget_key] = min(max(raw_val, min_v), max_v)
                    current_inputs[schema.name] = st.slider(
                        schema.name,
                        min_value=min_v,
                        max_value=max_v,
                        step=float(schema.step or 1.0),
                        key=widget_key,
                    )
                else:
                    cats = schema.categories or [""]
                    if widget_key not in st.session_state or st.session_state[widget_key] not in cats:
                        default_cat = str(
                            saved_inputs.get(schema.name, schema.default_cat or cats[0])
                        )
                        st.session_state[widget_key] = (
                            default_cat if default_cat in cats else cats[0]
                        )
                    current_inputs[schema.name] = st.selectbox(
                        schema.name,
                        options=cats,
                        key=widget_key,
                    )

        with right_col:
            with st.container(border=True):
                if st.session_state.get("latest_prediction") is None:
                    st.session_state["latest_prediction"] = predict_single(
                        result, current_inputs
                    )

                pred_value = float(st.session_state["latest_prediction"])
                delta_str: str | None = None
                if show_comparison and result.target_mean > 0:
                    diff_pct = (pred_value - result.target_mean) / result.target_mean * 100
                    delta_str = f"{diff_pct:+.1f}% vs 平均"

                st.metric(
                    label=f"預測{result.target_col}",
                    value=f"{pred_value:,.1f}",
                    delta=delta_str,
                    border=False,
                )

                if st.button(
                    "預測",
                    type="primary",
                    icon=":material/bolt:",
                    width="stretch",
                    key=f"{key_prefix}_predict_btn",
                ):
                    st.session_state["pred_inputs"] = current_inputs
                    new_pred = predict_single(result, current_inputs)
                    st.session_state["latest_prediction"] = new_pred
                    st.rerun()

                st.caption(f"目前使用模型：{result.model_name}")


def _render_overview_tab(df: pd.DataFrame, target_col: str) -> None:
    """渲染資料概覽分頁。"""
    numeric_cols = get_numeric_columns(df)
    missing_count = int(df.isna().sum().sum())

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("總資料筆數", f"{len(df):,}", border=True)
    c2.metric("欄位總數", f"{df.shape[1]}", border=True)
    c3.metric("數值欄位數", f"{len(numeric_cols)}", border=True)
    c4.metric("缺失值總數", f"{missing_count:,}", border=True)

    st.space("small")

    left, right = st.columns([3, 2])
    with left:
        with st.container(border=True):
            st.subheader("資料預覽（前 100 筆）", anchor=False)
            st.dataframe(
                df.head(100),
                hide_index=True,
                width="stretch",
                alt="廣告投放與銷售額原始資料集前 100 筆預覽",
            )
    with right:
        with st.container(border=True):
            st.subheader("數值欄位統計摘要", anchor=False)
            stats_df = df.describe().T.round(2).reset_index(names="欄位")
            st.dataframe(
                stats_df,
                hide_index=True,
                width="stretch",
                alt="各數值欄位的筆數、平均數、標準差與四分位數統計",
            )

    st.space("small")

    explore_cols = [c for c in df.columns if c != target_col]
    if explore_cols:
        with st.container(border=True):
            st.subheader(f"特徵與{target_col}關係探索", anchor=False)
            chosen_col = st.segmented_control(
                "選擇要檢視的特徵",
                options=explore_cols,
                default=explore_cols[0],
                selection_mode="single",
                key="overview_explore_col",
            )
            selected = chosen_col or explore_cols[0]

            if pd.api.types.is_numeric_dtype(df[selected]):
                sample_df = df.sample(n=1500, random_state=42) if len(df) > 1500 else df
                scatter = (
                    alt.Chart(sample_df)
                    .mark_circle(size=40, opacity=0.45, color=PRIMARY_RED)
                    .encode(
                        x=alt.X(f"{selected}:Q", title=selected),
                        y=alt.Y(f"{target_col}:Q", title=target_col),
                        tooltip=[selected, target_col],
                    )
                    .properties(height=300)
                )
                st.altair_chart(
                    scatter,
                    width="stretch",
                    alt=f"{selected}與{target_col}的散佈關係圖",
                )
            else:
                grouped = (
                    df.loc[:, [selected, target_col]]
                    .groupby(selected, as_index=False)
                    .mean()
                    .rename(columns={target_col: f"平均{target_col}"})
                )
                bar = (
                    alt.Chart(grouped)
                    .mark_bar(color=PRIMARY_RED, cornerRadiusEnd=4)
                    .encode(
                        x=alt.X(f"{selected}:N", title=selected),
                        y=alt.Y(f"平均{target_col}:Q", title=f"平均{target_col}"),
                        tooltip=[selected, alt.Tooltip(f"平均{target_col}:Q", format=",.2f")],
                    )
                    .properties(height=300)
                )
                st.altair_chart(
                    bar,
                    width="stretch",
                    alt=f"不同{selected}類別的平均{target_col}長條圖",
                )


def _render_evaluation_tab(result: TrainingResult) -> None:
    """渲染模型訓練與評估分頁。"""
    m1, m2, m3, m4 = st.columns(4)
    m1.metric(
        "R²",
        f"{result.r2:.4f}",
        delta="測試集",
        delta_color="off",
        delta_arrow="off",
        border=True,
    )
    m2.metric(
        "RMSE",
        f"{result.rmse:.2f}",
        delta="測試集",
        delta_color="off",
        delta_arrow="off",
        border=True,
    )
    m3.metric(
        "MAE",
        f"{result.mae:.2f}",
        delta="測試集",
        delta_color="off",
        delta_arrow="off",
        border=True,
    )
    m4.metric(
        "訓練筆數",
        f"{result.train_count:,}",
        delta=f"測試 {result.test_count:,}",
        delta_color="off",
        delta_arrow="off",
        border=True,
    )

    st.space("small")

    chart_left, chart_right = st.columns(2)
    with chart_left:
        with st.container(border=True):
            st.subheader("預測值 vs 實際值", anchor=False)
            _render_actual_vs_pred_chart(result.eval_df, result.target_col)

    with chart_right:
        with st.container(border=True):
            st.subheader("特徵重要性", anchor=False)
            _render_feature_importance_chart(result.importance_df)

    st.space("small")

    _render_prediction_card(result, key_prefix="eval", show_comparison=False)

    st.space("small")

    residual_exp = st.expander(
        "查看測試集預測明細與殘差",
        icon=":material/table_view:",
        on_change="rerun",
        key="eval_residual_expander",
    )
    if residual_exp.open:
        with residual_exp:
            st.dataframe(
                result.eval_df.head(200).round(2),
                hide_index=True,
                width="stretch",
                alt="測試集前 200 筆實際值、預測值與殘差比較表",
            )


def _render_prediction_tab(result: TrainingResult) -> None:
    """渲染獨立銷售預測分頁（含單筆即時預測與批次 CSV 預測）。"""
    _render_prediction_card(result, key_prefix="tab", show_comparison=True)

    st.space("small")

    with st.container(border=True):
        st.subheader("批次 CSV 預測", anchor=False)
        st.caption(
            f"上傳包含特徵欄位（{', '.join(result.feature_cols)}）的 CSV 檔案，批次產出預測{result.target_col}並下載結果。"
        )
        batch_file = st.file_uploader(
            "上傳待預測 CSV",
            type=["csv"],
            key="batch_predict_uploader",
        )
        if batch_file is not None:
            try:
                batch_df = load_uploaded_dataset(batch_file.getvalue(), batch_file.name)
                predicted_df = predict_batch(result, batch_df)
                st.success(f"已完成 {len(predicted_df):,} 筆資料預測。", title="批次預測成功")
                st.dataframe(
                    predicted_df.head(100),
                    hide_index=True,
                    width="stretch",
                    alt="批次預測結果前 100 筆預覽",
                )
                csv_bytes = predicted_df.to_csv(index=False).encode("utf-8-sig")
                st.download_button(
                    "下載預測結果 CSV",
                    data=csv_bytes,
                    file_name="sales_predictions.csv",
                    mime="text/csv",
                    icon=":material/download:",
                    type="primary",
                )
            except Exception as exc:
                st.error(f"批次預測失敗：{exc}", title="資料格式錯誤")


_init_session_state()

with st.sidebar:
    st.header("設定", anchor=False)
    uploaded_file = st.file_uploader("上傳 CSV", type=["csv"], key="csv_uploader")

    if uploaded_file is not None:
        df = load_uploaded_dataset(uploaded_file.getvalue(), uploaded_file.name)
        dataset_name = uploaded_file.name
        dataset_sig = (uploaded_file.name, len(uploaded_file.getvalue()))
    else:
        df = load_default_dataset(str(DEFAULT_DATASET_PATH))
        dataset_name = DEFAULT_DATASET_PATH.name
        dataset_sig = (DEFAULT_DATASET_PATH.name, len(df))

    with st.container(border=True):
        st.caption(f"{dataset_name} • {len(df):,} 筆 × {df.shape[1]} 欄")

    numeric_cols = get_numeric_columns(df)
    if not numeric_cols:
        st.error("此 CSV 沒有可用的數值型欄位作為預測目標。", title="無法訓練模型")
        st.stop()

    default_target = "銷售額" if "銷售額" in numeric_cols else numeric_cols[-1]
    if st.session_state.get("dataset_sig") != dataset_sig:
        st.session_state["dataset_sig"] = dataset_sig
        st.session_state["target_col"] = default_target
        st.session_state["feature_cols"] = [
            c for c in df.columns if c != default_target
        ]
        st.session_state["training_result"] = None

    current_target = st.session_state.get("target_col", default_target)
    if current_target not in numeric_cols:
        current_target = default_target
        st.session_state["target_col"] = current_target

    candidate_features = [c for c in df.columns if c != current_target]
    saved_features = st.session_state.get("feature_cols")
    if saved_features is None or any(
        c not in candidate_features for c in saved_features
    ):
        st.session_state["feature_cols"] = [
            c for c in (saved_features or candidate_features) if c in candidate_features
        ]

    feature_cols: list[str] = st.multiselect(
        "特徵欄位",
        options=candidate_features,
        key="feature_cols",
    )

    target_col = st.selectbox(
        "目標欄位",
        options=numeric_cols,
        key="target_col",
        on_change=_sync_features_after_target_change,
    )

    model_name = st.selectbox(
        "模型",
        options=list(MODEL_REGISTRY.keys()),
        index=0,
        key="model_name",
    )

    test_pct = st.slider(
        "測試集比例",
        min_value=10,
        max_value=40,
        value=20,
        step=5,
        format="%d%%",
        key="test_pct",
    )

    random_state = st.slider(
        "隨機種子",
        min_value=0,
        max_value=100,
        value=42,
        step=1,
        key="random_state",
    )

    train_clicked = st.button(
        "開始訓練",
        type="primary",
        icon=":material/model_training:",
        width="stretch",
        key="train_btn",
    )

st.title("廣告投放銷售預測", anchor=False)
st.caption("用電視、廣播、社群與網紅廣告預算，訓練迴歸模型並預測銷售額。")

if train_clicked or st.session_state.get("training_result") is None:
    if not feature_cols:
        st.warning("請在左側側邊欄至少選擇一個特徵欄位。", title="尚未選擇特徵")
    else:
        try:
            with st.spinner("正在訓練迴歸模型..."):
                _run_training(
                    df=df,
                    feature_cols=feature_cols,
                    target_col=target_col,
                    model_name=model_name,
                    test_pct=test_pct,
                    random_state=random_state,
                )
            if train_clicked:
                st.toast(f"已完成「{model_name}」模型訓練！", icon=":material/check_circle:")
        except Exception as exc:
            st.error(f"訓練失敗：{exc}", title="模型訓練錯誤")

tab_overview, tab_eval, tab_predict = st.tabs(
    ["資料概覽", "模型訓練與評估", "銷售預測"],
    default="模型訓練與評估",
    on_change="rerun",
    key="main_tabs",
)

result: TrainingResult | None = st.session_state.get("training_result")

if tab_overview.open:
    with tab_overview:
        _render_overview_tab(df, target_col)

if tab_eval.open:
    with tab_eval:
        if result is None:
            st.info("請選擇特徵欄位並點擊左側「開始訓練」按鈕。", title="等待訓練")
        else:
            _render_evaluation_tab(result)

if tab_predict.open:
    with tab_predict:
        if result is None:
            st.info("請先在左側完成模型訓練後再進行銷售預測。", title="尚未訓練模型")
        else:
            _render_prediction_tab(result)
