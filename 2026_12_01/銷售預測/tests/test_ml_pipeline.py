"""廣告投放銷售預測 ML 管線與 Streamlit AppTest 測試。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from ml_pipeline import (  # noqa: E402
    DEFAULT_DATASET_PATH,
    MODEL_REGISTRY,
    load_csv,
    predict_batch,
    predict_single,
    train_regression_model,
)


class TestMLPipeline(unittest.TestCase):
    """測試資料載入、迴歸模型訓練、特徵重要性彙總與預測流程。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.df = load_csv(DEFAULT_DATASET_PATH)
        cls.features = ["電視廣告", "廣播廣告", "社群媒體廣告", "網紅廣告"]
        cls.target = "銷售額"

    def test_dataset_shape_and_columns(self) -> None:
        self.assertEqual(self.df.shape, (4500, 5))
        for col in self.features + [self.target]:
            self.assertIn(col, self.df.columns)

    def test_train_all_supported_models(self) -> None:
        for model_name in MODEL_REGISTRY:
            with self.subTest(model_name=model_name):
                result = train_regression_model(
                    df=self.df,
                    feature_cols=self.features,
                    target_col=self.target,
                    model_name=model_name,
                    test_size=0.2,
                    random_state=42,
                )
                self.assertEqual(result.train_count, 3600)
                self.assertEqual(result.test_count, 900)
                self.assertGreater(result.r2, 0.99)
                self.assertLess(result.rmse, 10.0)
                self.assertLess(result.mae, 10.0)
                self.assertEqual(len(result.importance_df), len(self.features))
                self.assertAlmostEqual(
                    float(result.importance_df["重要性"].to_numpy(dtype=float).sum()),
                    1.0,
                    places=5,
                )
                self.assertEqual(result.importance_df.iloc[0]["特徵"], "電視廣告")

    def test_single_and_batch_prediction(self) -> None:
        result = train_regression_model(
            df=self.df,
            feature_cols=self.features,
            target_col=self.target,
            model_name="隨機森林",
            test_size=0.2,
            random_state=42,
        )
        pred = predict_single(
            result,
            {
                "電視廣告": 80.0,
                "廣播廣告": 25.0,
                "社群媒體廣告": 5.0,
                "網紅廣告": "一萬到十萬",
            },
        )
        self.assertGreater(pred, 250.0)
        self.assertLess(pred, 320.0)

        batch_in = self.df.loc[:, self.features].head(5)
        batch_out = predict_batch(result, batch_in)
        self.assertIn("預測_銷售額", batch_out.columns)
        self.assertEqual(len(batch_out), 5)

    def test_validation_errors(self) -> None:
        with self.assertRaises(ValueError):
            train_regression_model(
                df=self.df,
                feature_cols=[],
                target_col=self.target,
            )
        with self.assertRaises(ValueError):
            train_regression_model(
                df=self.df,
                feature_cols=[self.target],
                target_col=self.target,
            )


class TestStreamlitApp(unittest.TestCase):
    """使用 Streamlit AppTest 驗證頁面初始渲染、重新訓練與預測互動。"""

    def test_app_initial_render_and_retrain(self) -> None:
        at = AppTest.from_file(str(APP_DIR / "app.py"), default_timeout=30)
        at.run()
        self.assertFalse(at.exception, msg=f"App raised exception: {at.exception}")

        # 確認標題與 4 張 KPI 指標存在
        self.assertTrue(any("廣告投放銷售預測" in t.value for t in at.title))
        metric_labels = [m.label for m in at.metric]
        for expected in ("R²", "RMSE", "MAE", "訓練筆數"):
            self.assertIn(expected, metric_labels)

        # 切換模型為線性迴歸並點擊「開始訓練」
        at.sidebar.selectbox(key="model_name").select("線性迴歸").run()
        at.sidebar.button(key="train_btn").click().run()
        self.assertFalse(at.exception, msg=f"Retrain raised exception: {at.exception}")
        self.assertEqual(at.session_state["training_result"].model_name, "線性迴歸")

        # 調整電視廣告預算並點擊「預測」
        at.slider(key="eval_input_電視廣告").set_value(90.0).run()
        at.button(key="eval_predict_btn").click().run()
        self.assertFalse(at.exception, msg=f"Predict raised exception: {at.exception}")
        self.assertGreater(float(at.session_state["latest_prediction"]), 300.0)


if __name__ == "__main__":
    unittest.main()
