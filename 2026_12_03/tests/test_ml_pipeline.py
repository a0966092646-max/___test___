"""2026_12_03 ML 建模管線與 Streamlit 三頁工作台測試。"""

from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from ml_pipeline import (  # noqa: E402
    DEFAULT_DATASET_PATH,
    FEATURE_CANDIDATES,
    SUPPORTED_MODELS,
    TARGET_COL_DEFAULT,
    FilterConfig,
    ModelConfig,
    SplitConfig,
    apply_data_filters,
    compute_dataset_overview,
    compute_equal_scale_scatter_config,
    load_modeling_data,
    split_train_test,
    train_and_evaluate,
)


class TestMLPipeline(unittest.TestCase):
    """驗證資料載入、總覽統計、篩選切分、CV 與多模型評估邏輯。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.df = load_modeling_data(DEFAULT_DATASET_PATH)

    def test_load_and_overview(self) -> None:
        self.assertEqual(self.df.shape, (5350, 9))
        self.assertTrue(self.df["日期"].is_monotonic_increasing)

        overview = compute_dataset_overview(self.df, TARGET_COL_DEFAULT)
        self.assertEqual(overview.row_count, 5350)
        self.assertEqual(overview.col_count, 9)
        self.assertEqual(overview.date_min, "2003-01-16")
        self.assertEqual(overview.date_max, "2023-10-19")
        self.assertEqual(overview.missing_col_count, 0)
        self.assertIsNotNone(overview.baseline_mae_recommended)
        self.assertAlmostEqual(float(overview.baseline_mae_recommended or 0.0), 40.547, places=2)

        split_counts = dict(zip(overview.split_summary["資料集"], overview.split_summary["筆數"]))
        self.assertEqual(split_counts["開發期(≤2019)"], 4367)
        self.assertEqual(split_counts["保留測試期(≥2020)"], 983)

        quality_counts = dict(zip(overview.quality_summary["等級"], overview.quality_summary["筆數"]))
        self.assertEqual(quality_counts["A-正常"], 5168)
        self.assertEqual(quality_counts["B-疑似異常(待確認)"], 24)
        self.assertEqual(quality_counts["C-低流動性(慎用)"], 158)

    def test_filters_and_splits(self) -> None:
        rec_df = apply_data_filters(self.df, FilterConfig(only_recommended=True))
        self.assertEqual(len(rec_df), 4846)

        tr_df, te_df, _, _ = split_train_test(rec_df, SplitConfig(mode="dataset_col"))
        self.assertEqual(len(tr_df), 3894)
        self.assertEqual(len(te_df), 952)

        no_bc_df = apply_data_filters(
            self.df,
            FilterConfig(
                only_recommended=False,
                exclude_low_liquidity=True,
                exclude_anomaly=True,
            ),
        )
        self.assertEqual(len(no_bc_df), 5168)

        custom_tr, custom_te, _, _ = split_train_test(
            rec_df,
            SplitConfig(mode="custom_date", custom_split_date=date(2020, 1, 1)),
        )
        self.assertEqual(len(custom_tr), 3894)
        self.assertEqual(len(custom_te), 952)

    def test_train_all_supported_models(self) -> None:
        filter_cfg = FilterConfig(only_recommended=True)
        split_cfg = SplitConfig(mode="dataset_col", cv_folds=5)

        for idx, model_name in enumerate(SUPPORTED_MODELS, start=1):
            with self.subTest(model_name=model_name):
                model_cfg = ModelConfig(
                    model_name=model_name,
                    target_col=TARGET_COL_DEFAULT,
                    feature_cols=FEATURE_CANDIDATES,
                    n_estimators=60,
                    max_depth=6,
                    min_samples_leaf=5,
                    random_state=42,
                )
                result = train_and_evaluate(
                    self.df,
                    filter_cfg=filter_cfg,
                    split_cfg=split_cfg,
                    model_cfg=model_cfg,
                    run_id=idx,
                )
                self.assertEqual(result.train_count, 3894)
                self.assertEqual(result.test_count, 952)
                self.assertEqual(len(result.cv_fold_metrics), 5)
                self.assertIsNotNone(result.baseline_test_mae)
                self.assertAlmostEqual(float(result.baseline_test_mae or 0.0), 35.2498, places=2)
                self.assertGreater(result.test_r2, 0.0)
                self.assertAlmostEqual(
                    float(result.importance_df["重要性"].sum()),
                    1.0,
                    places=5,
                )
                for col in ("日期", "實際值", "預測值", "殘差", "預測Y（公式）"):
                    self.assertIn(col, result.eval_df.columns)

    def test_validation_errors(self) -> None:
        with self.assertRaises(ValueError):
            train_and_evaluate(
                self.df,
                filter_cfg=FilterConfig(),
                split_cfg=SplitConfig(),
                model_cfg=ModelConfig(feature_cols=()),
            )
        with self.assertRaises(ValueError):
            train_and_evaluate(
                self.df,
                filter_cfg=FilterConfig(),
                split_cfg=SplitConfig(),
                model_cfg=ModelConfig(feature_cols=(TARGET_COL_DEFAULT,)),
            )
        with self.assertRaises(ValueError):
            train_and_evaluate(
                self.df,
                filter_cfg=FilterConfig(),
                split_cfg=SplitConfig(mode="custom_date", custom_split_date=date(2003, 1, 1)),
                model_cfg=ModelConfig(),
            )

    def test_equal_scale_scatter_config(self) -> None:
        cfg = compute_equal_scale_scatter_config([37.0, 678.0], [67.98, 292.12])
        self.assertEqual(cfg["x_min"], 0.0)
        self.assertEqual(cfg["x_max"], 700.0)
        self.assertEqual(cfg["y_min"], 0.0)
        self.assertEqual(cfg["y_max"], 300.0)
        self.assertEqual(cfg["line_start"], 0.0)
        self.assertEqual(cfg["line_end"], 300.0)
        px_per_unit_x = float(cfg["grid_width"]) / (float(cfg["x_max"]) - float(cfg["x_min"]))
        px_per_unit_y = float(cfg["grid_height"]) / (float(cfg["y_max"]) - float(cfg["y_min"]))
        self.assertAlmostEqual(px_per_unit_x, px_per_unit_y, places=4)
        for entry in cfg["media"]:
            grid = entry["option"]["grid"]
            media_px_x = float(grid["width"]) / (float(cfg["x_max"]) - float(cfg["x_min"]))
            media_px_y = float(grid["height"]) / (float(cfg["y_max"]) - float(cfg["y_min"]))
            self.assertAlmostEqual(media_px_x, media_px_y, places=2)


class TestStreamlitWorkbench(unittest.TestCase):
    """使用 Streamlit AppTest 驗證 3 頁導覽、設定訓練與評估結果呈現。"""

    def test_three_page_workflow(self) -> None:
        at = AppTest.from_file(str(APP_DIR / "streamlit_app.py"), default_timeout=45)
        at.run()
        self.assertFalse(at.exception, msg=f"Overview page failed: {at.exception}")
        self.assertEqual([m.label for m in at.metric], ["總筆數", "欄位數", "日期區間", "缺值欄位"])
        self.assertEqual(at.metric[0].value, "5,350")
        self.assertEqual(at.metric[2].value, "2003 – 2023")
        self.assertEqual(at.metric[2].delta, "2003-01-16 ~ 2023-10-19")

        # 訓練前進入第 3 頁：基準 MAE 應為 40.55，其餘指標為 —
        at.switch_page("app_pages/evaluation_results.py").run()
        self.assertFalse(at.exception, msg=f"Eval pre-train failed: {at.exception}")
        self.assertEqual(at.metric[0].value, "40.55")
        self.assertEqual(at.metric[1].value, "—")

        # 進入第 2 頁設定並點擊「開始訓練」
        at.switch_page("app_pages/model_config.py").run()
        self.assertFalse(at.exception, msg=f"Config page failed: {at.exception}")
        at.slider(key="rf_n_estimators").set_value(100).run()
        at.button(key="train_btn").click().run()
        self.assertFalse(at.exception, msg=f"Training failed: {at.exception}")
        self.assertIsNotNone(at.session_state["latest_result"])
        self.assertEqual(len(at.session_state["experiment_history"]), 1)

        # 切回第 3 頁驗證評估結果與實驗紀錄
        at.switch_page("app_pages/evaluation_results.py").run()
        self.assertFalse(at.exception, msg=f"Eval post-train failed: {at.exception}")
        self.assertEqual(at.metric[0].value, "35.25")
        self.assertNotEqual(at.metric[1].value, "—")
        self.assertNotEqual(at.metric[2].value, "—")
        self.assertNotEqual(at.metric[3].value, "—")


if __name__ == "__main__":
    unittest.main()
