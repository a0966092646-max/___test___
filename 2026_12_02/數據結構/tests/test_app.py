"""房產特徵與標籤視覺化 Streamlit 應用程式單元與 UI 測試。"""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

import pandas as pd
from streamlit.testing.v1 import AppTest

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from charts import (  # noqa: E402
    build_correlation_heatmap,
    build_correlation_ranking_chart,
    build_district_boxplot,
    build_district_mean_bar_chart,
    build_feature_vs_label_chart,
    build_mini_feature_chart,
)
from data_utils import (  # noqa: E402
    FEATURE_COLUMNS,
    LABEL_COLUMN,
    build_structure_summary,
    compute_correlation_matrix,
    compute_district_summary,
    compute_label_correlations,
    load_housing_dataset,
    sanitize_edited_dataframe,
    split_features_and_label,
)


class TestDataUtilsAndCharts(unittest.TestCase):
    """測試資料處理邏輯與 Altair 圖表規格建構。"""

    def setUp(self) -> None:
        self.df = load_housing_dataset()

    def test_load_and_split_features_labels(self) -> None:
        self.assertEqual(self.df.shape, (10, 5))
        X, y = split_features_and_label(self.df)
        self.assertEqual(X.shape, (10, 4))
        self.assertEqual(y.shape, (10,))
        self.assertEqual(list(X.columns), FEATURE_COLUMNS)
        self.assertEqual(y.name, LABEL_COLUMN)

    def test_sanitize_drops_incomplete_rows_and_casts_types(self) -> None:
        dirty = pd.concat(
            [
                self.df,
                pd.DataFrame(
                    [
                        {
                            "建築坪數": None,
                            "屋齡_年": 5,
                            "行政區域": "中山區",
                            "捷運距離_公尺": 200,
                            "房屋總價_萬元": 2000,
                        },
                        {
                            "建築坪數": 35.5,
                            "屋齡_年": 4,
                            "行政區域": " 中山區 ",
                            "捷運距離_公尺": 120,
                            "房屋總價_萬元": 2800,
                        },
                    ]
                ),
            ],
            ignore_index=True,
        )
        cleaned = sanitize_edited_dataframe(dirty)
        self.assertEqual(len(cleaned), 11)
        self.assertEqual(str(cleaned.iloc[-1]["行政區域"]), "中山區")

    def test_correlations_and_summaries(self) -> None:
        X, y = split_features_and_label(self.df)
        summary = build_structure_summary(X, y)
        self.assertEqual(len(summary), 5)

        corr_rank = compute_label_correlations(self.df)
        self.assertEqual(len(corr_rank), 3)
        self.assertIn("建築坪數", corr_rank["特徵名稱"].tolist())

        corr_matrix = compute_correlation_matrix(self.df)
        self.assertEqual(len(corr_matrix), 16)

        district_summary = compute_district_summary(self.df)
        self.assertEqual(set(district_summary["行政區域"]), {"大安區", "信義區", "板橋區"})

    def test_chart_builders_produce_valid_specs(self) -> None:
        for feat in FEATURE_COLUMNS:
            chart = build_feature_vs_label_chart(self.df, feat)
            spec = chart.to_dict()
            self.assertIn("layer", spec)

        district_summary = compute_district_summary(self.df)
        self.assertIn("layer", build_district_boxplot(self.df).to_dict())
        self.assertIn("layer", build_district_mean_bar_chart(district_summary).to_dict())
        self.assertIn("layer", build_mini_feature_chart(self.df, "建築坪數").to_dict())
        self.assertIn(
            "layer",
            build_correlation_ranking_chart(compute_label_correlations(self.df)).to_dict(),
        )
        self.assertIn(
            "layer",
            build_correlation_heatmap(compute_correlation_matrix(self.df)).to_dict(),
        )


class TestStreamlitAppUI(unittest.TestCase):
    """以 AppTest 測試 Streamlit 應用程式完整互動流程。"""

    def test_initial_render_and_feature_switching(self) -> None:
        at = AppTest.from_file(str(APP_DIR / "app.py"), default_timeout=10).run()
        self.assertFalse(at.exception)
        self.assertEqual(at.metric[0].value, "10 / 10 筆")
        self.assertEqual(len(at.get("vega_lite_chart")), 8)

        at.segmented_control(key="selected_feature_ctrl").set_value("行政區域").run()
        self.assertFalse(at.exception)
        self.assertTrue(at.toggle(key="toggle_trendline").disabled)

        at.segmented_control(key="selected_feature_ctrl").set_value("屋齡_年").run()
        self.assertFalse(at.exception)
        self.assertFalse(at.toggle(key="toggle_trendline").disabled)

    def test_sidebar_filter_and_simulation_reset(self) -> None:
        at = AppTest.from_file(str(APP_DIR / "app.py"), default_timeout=10).run()
        self.assertFalse(at.exception)

        # 模擬在資料編輯器新增一筆資料
        at.session_state["house_editor_0"] = {
            "edited_rows": {},
            "added_rows": [
                {
                    "建築坪數": 40.0,
                    "屋齡_年": 6,
                    "行政區域": "大安區",
                    "捷運距離_公尺": 180,
                    "房屋總價_萬元": 3500,
                }
            ],
            "deleted_rows": [],
        }
        at.run()
        self.assertFalse(at.exception)
        self.assertEqual(at.metric[0].value, "11 / 11 筆")

        # 僅篩選大安區（原本 4 筆 + 新增 1 筆 = 5 筆）
        at.pills(key="district_pills_0").set_value(["大安區"]).run()
        self.assertFalse(at.exception)
        self.assertEqual(at.metric[0].value, "5 / 11 筆")

        # 點擊重置按鈕應恢復原始 10 筆資料與全區篩選
        at.button(key="reset_data_btn").click().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.metric[0].value, "10 / 10 筆")


if __name__ == "__main__":
    unittest.main()
