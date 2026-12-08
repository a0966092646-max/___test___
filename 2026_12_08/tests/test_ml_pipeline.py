"""2026_12_08 英鎊期貨 ML 平台單元與 Streamlit AppTest 整合測試。"""

from __future__ import annotations

import pickle
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
from streamlit.testing.v1 import AppTest

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from ml_pipeline import (  # noqa: E402
    DEFAULT_DATE_COL,
    DEFAULT_FEATURES,
    DEFAULT_TARGET_COL,
    DEFAULT_TEST_PATH,
    DEFAULT_TRAIN_PATH,
    SUPPORTED_MODELS,
    ModelConfig,
    build_cv_splits,
    compute_data_overview,
    load_csv_data,
    predict_batch,
    serialize_model_bundle,
    train_and_evaluate,
)


class TestMlPipeline(unittest.TestCase):
    """驗證資料載入、擴展窗口驗證折、五種模型訓練與序列化推論。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.train_df = load_csv_data(DEFAULT_TRAIN_PATH, date_col=DEFAULT_DATE_COL)
        cls.test_df = load_csv_data(DEFAULT_TEST_PATH, date_col=DEFAULT_DATE_COL)

    def test_default_data_overview(self) -> None:
        overview = compute_data_overview(
            train_df=self.train_df,
            test_df=self.test_df,
            feature_cols=list(DEFAULT_FEATURES),
            target_col=DEFAULT_TARGET_COL,
            date_col=DEFAULT_DATE_COL,
        )
        self.assertEqual(overview.train_count, 3893)
        self.assertEqual(overview.test_count, 952)
        self.assertEqual(overview.feature_count, 3)
        self.assertEqual(overview.missing_model_cells, 0)
        self.assertEqual(overview.missing_fold_cells, 653)
        self.assertTrue(overview.has_fold_cv)
        self.assertEqual(len(overview.fold_summary), 5)

    def test_expanding_window_fold_splits(self) -> None:
        splits, label = build_cv_splits(self.train_df)
        self.assertIn("驗證折", label)
        self.assertEqual(len(splits), 5)

        expected_train_sizes = [653, 1301, 1949, 2597, 3245]
        for (fold_name, tr_idx, va_idx), expected_tr in zip(
            splits, expected_train_sizes, strict=True
        ):
            self.assertTrue(fold_name.startswith("折 "))
            self.assertEqual(len(tr_idx), expected_tr)
            self.assertEqual(len(va_idx), 648)
            self.assertLess(int(tr_idx.max()), int(va_idx.min()))

    def test_fallback_timeseries_split_without_fold_col(self) -> None:
        no_fold_df = self.train_df.drop(columns=["驗證折"])
        splits, label = build_cv_splits(no_fold_df, n_splits=4)
        self.assertIn("TimeSeriesSplit", label)
        self.assertEqual(len(splits), 4)

    def test_all_supported_models_train_and_serialize(self) -> None:
        for idx, model_name in enumerate(SUPPORTED_MODELS, start=1):
            with self.subTest(model=model_name):
                cfg = ModelConfig(
                    model_name=model_name,
                    target_col=DEFAULT_TARGET_COL,
                    feature_cols=DEFAULT_FEATURES,
                    n_estimators=40,
                    max_depth=5,
                )
                result = train_and_evaluate(
                    train_df=self.train_df,
                    test_df=self.test_df,
                    config=cfg,
                    run_id=idx,
                    date_col=DEFAULT_DATE_COL,
                )
                self.assertEqual(result.train_count, 3893)
                self.assertEqual(result.test_count, 952)
                self.assertEqual(result.cv_folds, 5)
                self.assertTrue(np.isfinite(result.test_rmse))
                self.assertTrue(np.isfinite(result.test_mae))
                self.assertTrue(np.isfinite(result.cv_rmse_mean))
                self.assertAlmostEqual(
                    float(np.sum(result.importance_df["重要性"].to_numpy(dtype=np.float64))),
                    1.0,
                    places=4,
                )

                bundle_bytes = serialize_model_bundle(result)
                loaded = pickle.loads(bundle_bytes)
                self.assertEqual(loaded["model_name"], model_name)
                pred_df = predict_batch(
                    loaded["pipeline"],
                    self.test_df.head(10),
                    list(DEFAULT_FEATURES),
                )
                self.assertIn("預測值", pred_df.columns)
                np.testing.assert_allclose(
                    pred_df["預測值"].to_numpy(),
                    result.eval_df["預測值"].head(10).to_numpy(),
                    atol=1e-4,
                )

    def test_validation_errors(self) -> None:
        with self.assertRaises(ValueError):
            train_and_evaluate(
                train_df=self.train_df,
                test_df=self.test_df,
                config=ModelConfig(feature_cols=()),
            )
        with self.assertRaises(ValueError):
            train_and_evaluate(
                train_df=self.train_df,
                test_df=self.test_df,
                config=ModelConfig(target_col="不存在欄位"),
            )
        with self.assertRaises(ValueError):
            predict_batch(
                pipeline=train_and_evaluate(
                    train_df=self.train_df,
                    test_df=self.test_df,
                    config=ModelConfig(model_name="Linear Regression"),
                ).pipeline,
                df=pd.DataFrame({"range_ma20": [100.0]}),
                feature_cols=list(DEFAULT_FEATURES),
            )


class TestStreamlitPlatform(unittest.TestCase):
    """使用 AppTest 驗證三頁切換、特徵勾選、訓練執行與結果渲染。"""

    def test_end_to_end_ui_workflow(self) -> None:
        at = AppTest.from_file(str(APP_DIR / "streamlit_app.py"), default_timeout=60)
        at.run()
        self.assertFalse(at.exception, msg=f"Initial page error: {at.exception}")
        self.assertEqual(
            [m.label for m in at.metric],
            ["訓練筆數", "測試筆數", "特徵數", "缺失值"],
        )
        self.assertEqual(at.metric[0].value, "3,893")
        self.assertEqual(at.metric[1].value, "952")
        self.assertEqual(at.metric[2].value, "3")
        self.assertEqual(at.metric[3].value, "0")

        # 取消勾選一個特徵，確認「特徵數」KPI 即時連動更新為 2
        at.checkbox(key="feat_regime_post_2011").uncheck().run()
        self.assertFalse(at.exception, msg=f"Checkbox toggle error: {at.exception}")
        self.assertEqual(at.metric[2].value, "2")

        # 切換到第 2 頁（訓練前應顯示佔位 —）
        at.switch_page("app_pages/training_results.py").run()
        self.assertFalse(at.exception, msg=f"Pre-train results page error: {at.exception}")
        self.assertEqual(at.metric[0].value, "—")

        # 點擊側邊欄「開始訓練」，應執行訓練並切換至第 2 頁顯示指標
        at.sidebar.button(key="start_training_btn").click().run()
        self.assertFalse(at.exception, msg=f"Training run error: {at.exception}")
        self.assertIsNotNone(at.session_state["latest_result"])
        self.assertEqual(len(at.session_state["experiment_history"]), 1)
        self.assertEqual(
            [m.label for m in at.metric],
            ["測試集 RMSE", "MAE", "R²", "交叉驗證平均"],
        )
        self.assertNotEqual(at.metric[0].value, "—")

        # 切換至第 3 頁「③ 預測與匯出」並送出單筆預測表單
        at.switch_page("app_pages/predict_export.py").run()
        self.assertFalse(at.exception, msg=f"Predict page error: {at.exception}")
        self.assertTrue(len(at.metric) >= 1)
        self.assertTrue(at.metric[0].label.startswith("預測 "))


if __name__ == "__main__":
    unittest.main()
