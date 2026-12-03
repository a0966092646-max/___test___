"""房產資料集讀取、清理、特徵／標籤分割與統計摘要工具模組。"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

DATASET_PATH = Path(__file__).resolve().parent / "房產資料集.csv"

FEATURE_COLUMNS: list[str] = ["建築坪數", "屋齡_年", "行政區域", "捷運距離_公尺"]
NUMERIC_FEATURES: list[str] = ["建築坪數", "屋齡_年", "捷運距離_公尺"]
CATEGORICAL_FEATURES: list[str] = ["行政區域"]
LABEL_COLUMN: str = "房屋總價_萬元"
NUMERIC_COLUMNS: list[str] = [*NUMERIC_FEATURES, LABEL_COLUMN]

COLUMN_DESCRIPTIONS: dict[str, str] = {
    "建築坪數": "數值型特徵（坪）",
    "屋齡_年": "數值型特徵（年）",
    "行政區域": "類別型特徵（區域）",
    "捷運距離_公尺": "數值型特徵（公尺）",
    "房屋總價_萬元": "數值型標籤（萬元）",
}

FEATURE_UNITS: dict[str, str] = {
    "建築坪數": "坪",
    "屋齡_年": "年",
    "行政區域": "區",
    "捷運距離_公尺": "公尺",
    "房屋總價_萬元": "萬元",
}

DEFAULT_DISTRICTS: list[str] = ["大安區", "信義區", "板橋區"]


def load_housing_dataset(path: Path = DATASET_PATH) -> pd.DataFrame:
    """從 CSV 讀取房產資料集並標準化欄位順序與型態。"""
    df = pd.read_csv(path)
    expected = [*FEATURE_COLUMNS, LABEL_COLUMN]
    return sanitize_edited_dataframe(df[expected].copy())


def sanitize_edited_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """清理使用者編輯或新增後的資料表，移除無效列並確保數值型態正確。"""
    expected = [*FEATURE_COLUMNS, LABEL_COLUMN]
    cleaned = df.reindex(columns=expected).copy()

    for col in NUMERIC_COLUMNS:
        cleaned[col] = pd.to_numeric(cleaned[col], errors="coerce")

    cleaned["行政區域"] = (
        cleaned["行政區域"]
        .astype("string")
        .fillna("")
        .str.strip()
    )

    valid_mask = (
        cleaned["行政區域"].ne("")
        & cleaned[NUMERIC_COLUMNS].notna().all(axis=1)
    )
    cleaned = cleaned.loc[valid_mask].copy()

    if cleaned.empty:
        return pd.DataFrame(
            {
                "建築坪數": pd.Series(dtype="float64"),
                "屋齡_年": pd.Series(dtype="int64"),
                "行政區域": pd.Series(dtype="string"),
                "捷運距離_公尺": pd.Series(dtype="int64"),
                "房屋總價_萬元": pd.Series(dtype="int64"),
            }
        )

    cleaned["建築坪數"] = cleaned["建築坪數"].astype("float64")
    cleaned["屋齡_年"] = cleaned["屋齡_年"].round().astype("int64")
    cleaned["捷運距離_公尺"] = cleaned["捷運距離_公尺"].round().astype("int64")
    cleaned["房屋總價_萬元"] = cleaned["房屋總價_萬元"].round().astype("int64")
    cleaned["行政區域"] = cleaned["行政區域"].astype("string")
    return cleaned.reset_index(drop=True)


def split_features_and_label(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """將資料集拆分為特徵矩陣 X（2D DataFrame）與標籤向量 y（1D Series）。"""
    X = df[FEATURE_COLUMNS].copy()
    y = df[LABEL_COLUMN].copy()
    return X, y


def build_structure_summary(X: pd.DataFrame, y: pd.Series) -> pd.DataFrame:
    """建立特徵矩陣 X 與標籤向量 y 的欄位型態與範圍摘要表。"""
    rows: list[dict[str, str | int]] = []

    for col in X.columns:
        series = X[col]
        is_numeric = col in NUMERIC_FEATURES
        range_text = "-"
        if not series.empty:
            if is_numeric:
                range_text = f"{series.min():g} ~ {series.max():g}"
            else:
                uniques = [str(v) for v in series.dropna().unique()]
                range_text = "、".join(uniques)
        rows.append(
            {
                "欄位名稱": col,
                "資料角色": "特徵 (Feature X)",
                "變數類型": "數值型" if is_numeric else "類別型",
                "Pandas 型態": str(series.dtype),
                "有效筆數": int(series.notna().sum()),
                "數值範圍／類別": range_text,
            }
        )

    y_range = f"{y.min():g} ~ {y.max():g}" if not y.empty else "-"
    rows.append(
        {
            "欄位名稱": str(y.name or LABEL_COLUMN),
            "資料角色": "標籤 (Label y)",
            "變數類型": "數值型",
            "Pandas 型態": str(y.dtype),
            "有效筆數": int(y.notna().sum()),
            "數值範圍／類別": y_range,
        }
    )
    return pd.DataFrame(rows)


def compute_correlation_matrix(df: pd.DataFrame) -> pd.DataFrame:
    """計算數值特徵與標籤的 Pearson 相關係數矩陣（長表格格式）。"""
    if len(df) < 2:
        return pd.DataFrame(columns=["變數X", "變數Y", "相關係數"])

    corr = df[NUMERIC_COLUMNS].corr(numeric_only=True)
    melted = (
        corr.reset_index(names="變數X")
        .melt(id_vars="變數X", var_name="變數Y", value_name="相關係數")
    )
    melted["相關係數"] = melted["相關係數"].fillna(0.0).round(3)
    return melted


def compute_label_correlations(df: pd.DataFrame) -> pd.DataFrame:
    """計算各數值特徵與標籤（房屋總價_萬元）的相關係數並依強度排序。"""
    if len(df) < 2:
        return pd.DataFrame(columns=["特徵名稱", "相關係數", "絕對強度", "關聯方向"])

    corr_series = df[NUMERIC_COLUMNS].corr(numeric_only=True)[LABEL_COLUMN]
    rows: list[dict[str, str | float]] = []
    for feat in NUMERIC_FEATURES:
        val = float(corr_series.get(feat, 0.0))
        if pd.isna(val):
            val = 0.0
        rows.append(
            {
                "特徵名稱": feat,
                "相關係數": round(val, 3),
                "絕對強度": round(abs(val), 3),
                "關聯方向": "正相關" if val >= 0 else "負相關",
            }
        )
    result = pd.DataFrame(rows)
    return result.sort_values("絕對強度", ascending=False).reset_index(drop=True)


def compute_district_summary(df: pd.DataFrame) -> pd.DataFrame:
    """彙整各行政區域的房屋件數、總價與單價統計指標。"""
    if df.empty:
        return pd.DataFrame(
            columns=["行政區域", "件數", "平均總價_萬元", "中位數總價_萬元", "平均坪數", "平均單價_萬元每坪"]
        )

    temp = df.copy()
    temp["行政區域"] = temp["行政區域"].astype(str)
    grouped = (
        temp.groupby("行政區域", as_index=False)
        .agg(
            件數=("房屋總價_萬元", "count"),
            平均總價_萬元=("房屋總價_萬元", "mean"),
            中位數總價_萬元=("房屋總價_萬元", "median"),
            平均坪數=("建築坪數", "mean"),
        )
    )
    grouped["平均單價_萬元每坪"] = (
        grouped["平均總價_萬元"] / grouped["平均坪數"].where(grouped["平均坪數"] > 0)
    ).round(1)
    grouped["平均總價_萬元"] = grouped["平均總價_萬元"].round(1)
    grouped["中位數總價_萬元"] = grouped["中位數總價_萬元"].round(1)
    grouped["平均坪數"] = grouped["平均坪數"].round(1)
    return grouped.sort_values("平均總價_萬元", ascending=False).reset_index(drop=True)
