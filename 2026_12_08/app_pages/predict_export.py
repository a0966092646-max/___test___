"""第 3 頁：③ 預測與匯出。"""

from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from ml_pipeline import (
    TrainingResult,
    load_csv_data,
    predict_batch,
    serialize_model_bundle,
)

st.title("預測與匯出")
st.caption("使用最新訓練完成的模型進行單筆試算、批次 CSV 預測，並匯出模型檔案與實驗紀錄。")

result: TrainingResult | None = st.session_state.get("latest_result")
train_df: pd.DataFrame = st.session_state["train_df"]
history: list[dict[str, object]] = list(st.session_state.get("experiment_history", []))

if result is None:
    st.info(
        "尚未產生訓練模型，請先於左側欄點擊「開始訓練」，再回到本頁執行互動預測與檔案匯出。",
        title="尚無可用模型",
    )
else:
    left_col, right_col = st.columns(2)

    with left_col:
        with st.container(border=True, height="stretch"):
            st.markdown("**單筆互動預測**")
            st.caption(
                f"目前使用實驗 #{result.run_id}（{result.model_name}），目標欄位：{result.target_col}"
            )
            with st.form("single_predict_form"):
                input_values: dict[str, float] = {}
                for feat in result.feature_cols:
                    default_val = (
                        float(
                            np.nanmedian(
                                np.asarray(
                                    pd.to_numeric(train_df[feat], errors="coerce"),
                                    dtype=np.float64,
                                )
                            )
                        )
                        if feat in train_df.columns
                        else 0.0
                    )
                    input_values[feat] = st.number_input(
                        feat,
                        value=round(default_val, 4),
                        format="%.4f",
                        key=f"single_input_{feat}",
                    )
                submitted = st.form_submit_button(
                    "計算單筆預測",
                    type="primary",
                    width="stretch",
                    icon=":material/calculate:",
                )

            input_df = pd.DataFrame([input_values])
            pred_val = float(result.pipeline.predict(input_df)[0])
            st.metric(
                f"預測 {result.target_col}",
                f"{pred_val:.2f}",
                delta=f"測試集 MAE 參考 ±{result.test_mae:.2f}" if submitted or pred_val is not None else None,
                delta_color="off",
                border=True,
            )

    with right_col:
        with st.container(border=True, height="stretch"):
            st.markdown("**批次 CSV 推論**")
            st.caption(f"請上傳包含欄位 `{', '.join(result.feature_cols)}` 的 CSV 檔案。")
            batch_file = st.file_uploader(
                "上傳待預測 CSV",
                type=["csv"],
                key="batch_predict_uploader",
            )
            if batch_file is not None:
                try:
                    batch_df = load_csv_data(batch_file, date_col=result.date_col)
                    predicted_df = predict_batch(
                        result.pipeline,
                        batch_df,
                        result.feature_cols,
                        pred_col_name=f"預測_{result.target_col}",
                    )
                    st.success(
                        f"已完成 {len(predicted_df):,} 筆資料預測。",
                        title="批次推論完成",
                    )
                    st.dataframe(
                        predicted_df.head(50),
                        hide_index=True,
                        height=190,
                        alt="批次上傳 CSV 的前 50 筆模型預測結果預覽",
                    )
                    batch_csv = predicted_df.to_csv(
                        index=False, encoding="utf-8-sig"
                    ).encode("utf-8-sig")
                    st.download_button(
                        "下載批次預測 CSV",
                        data=batch_csv,
                        file_name=f"batch_predictions_run_{result.run_id}.csv",
                        mime="text/csv",
                        width="stretch",
                        icon=":material/download:",
                        key="download_batch_csv_btn",
                    )
                except Exception as err:  # noqa: BLE001
                    st.error(str(err), title="批次推論失敗")
            else:
                with st.container(height=190, vertical_alignment="center"):
                    st.caption("尚未上傳批次資料；也可以直接於下方匯出測試集預測或模型檔案。")

    with st.container(border=True):
        st.markdown("**模型與測試結果匯出**")
        test_csv = result.eval_df.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")
        model_pkl = serialize_model_bundle(result)
        with st.container(horizontal=True):
            st.download_button(
                "下載測試集預測結果 CSV",
                data=test_csv,
                file_name=f"gbp_futures_predictions_run_{result.run_id}.csv",
                mime="text/csv",
                icon=":material/download:",
                key="export_test_csv_btn",
            )
            st.download_button(
                "下載模型 (.pkl)",
                data=model_pkl,
                file_name=f"gbp_futures_model_run_{result.run_id}.pkl",
                mime="application/octet-stream",
                icon=":material/inventory_2:",
                key="export_model_pkl_btn",
            )

if history:
    with st.container(border=True):
        st.markdown("**實驗紀錄比較**")
        hist_df = pd.DataFrame(history).sort_values("實驗編號", ascending=False)
        st.dataframe(
            hist_df,
            hide_index=True,
            column_config={
                "CV 平均 RMSE": st.column_config.NumberColumn("CV 平均 RMSE", format="%.4f"),
                "測試集 RMSE": st.column_config.NumberColumn("測試集 RMSE", format="%.4f"),
                "測試集 MAE": st.column_config.NumberColumn("測試集 MAE", format="%.4f"),
                "測試集 R²": st.column_config.NumberColumn("測試集 R²", format="%.4f"),
                "耗時 (秒)": st.column_config.NumberColumn("耗時 (秒)", format="%.3f"),
            },
            alt="同一工作階段內各次訓練的模型設定與測試表現比較表",
        )
