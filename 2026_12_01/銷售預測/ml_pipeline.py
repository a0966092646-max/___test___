"""廣告投放銷售預測機器學習管線模組。

提供 CSV 資料載入、欄位型別解析、Scikit-Learn 前處理與迴歸模型訓練、
評估指標計算、特徵重要性彙總以及單筆/批次銷售額預測功能。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any, Callable, Literal

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.metrics import (
    mean_absolute_error,
    r2_score,
    root_mean_squared_error,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeRegressor

DEFAULT_DATASET_PATH = Path(__file__).resolve().parent / "advSale.csv"

KNOWN_CATEGORY_ORDERS: dict[str, list[str]] = {
    "網紅廣告": ["小於一萬", "一萬到十萬", "十萬到百萬", "大於百萬"],
}

ModelBuilder = Callable[[int], Any]

MODEL_REGISTRY: dict[str, ModelBuilder] = {
    "隨機森林": lambda seed: RandomForestRegressor(
        n_estimators=200,
        random_state=seed,
        n_jobs=-1,
    ),
    "梯度提升": lambda seed: GradientBoostingRegressor(random_state=seed),
    "決策樹": lambda seed: DecisionTreeRegressor(random_state=seed),
    "線性迴歸": lambda _seed: LinearRegression(),
    "Ridge 迴歸": lambda _seed: Ridge(alpha=1.0),
}


@dataclass(frozen=True)
class FeatureSchema:
    """描述單一輸入特徵在預測介面中的型別與值域。"""

    name: str
    kind: Literal["numeric", "categorical"]
    min_val: float | None = None
    max_val: float | None = None
    default_num: float | None = None
    step: float | None = None
    categories: list[str] | None = None
    default_cat: str | None = None


@dataclass
class TrainingResult:
    """封裝模型訓練後的 Pipeline、評估指標、圖表資料與特徵結構。"""

    model_name: str
    feature_cols: list[str]
    target_col: str
    test_size: float
    random_state: int
    train_count: int
    test_count: int
    r2: float
    rmse: float
    mae: float
    pipeline: Pipeline
    eval_df: pd.DataFrame
    importance_df: pd.DataFrame
    feature_schemas: list[FeatureSchema]
    target_mean: float


def load_csv(source: Path | str | IO[bytes]) -> pd.DataFrame:
    """從檔案路徑或上傳串流載入 CSV 為 DataFrame。"""
    if isinstance(source, (str, Path)):
        return pd.read_csv(source, encoding="utf-8-sig")
    if hasattr(source, "seek"):
        source.seek(0)
    return pd.read_csv(source, encoding="utf-8-sig")


def get_numeric_columns(df: pd.DataFrame) -> list[str]:
    """回傳 DataFrame 中所有數值型欄位名稱。"""
    return df.select_dtypes(include=[np.number]).columns.tolist()


def _order_categories(col_name: str, values: list[str]) -> list[str]:
    """依已知領域順序排列類別值，未知類別則按字母排序附於其後。"""
    preferred = KNOWN_CATEGORY_ORDERS.get(col_name, [])
    ordered = [item for item in preferred if item in values]
    remaining = sorted(item for item in values if item not in ordered)
    return ordered + remaining


def build_feature_schemas(
    df: pd.DataFrame, feature_cols: list[str]
) -> list[FeatureSchema]:
    """根據資料集統計各特徵型別、預設值與合理操作範圍。"""
    schemas: list[FeatureSchema] = []
    for col in feature_cols:
        series = df[col]
        if pd.api.types.is_numeric_dtype(series):
            clean = pd.Series(series.dropna(), dtype=float)
            arr = clean.to_numpy(dtype=float)
            min_v = float(arr.min()) if arr.size else 0.0
            max_v = float(arr.max()) if arr.size else 100.0
            med_v = float(np.median(arr)) if arr.size else 0.0
            if np.isclose(min_v, max_v):
                max_v = min_v + 1.0
            span = max_v - min_v
            step = 1.0 if span >= 20 else round(span / 100.0, 2) or 0.1
            schemas.append(
                FeatureSchema(
                    name=col,
                    kind="numeric",
                    min_val=round(min_v, 2),
                    max_val=round(max_v, 2),
                    default_num=round(med_v, 2),
                    step=step,
                )
            )
        else:
            raw_cats = [str(v) for v in series.dropna().unique().tolist()]
            cats = _order_categories(col, raw_cats)
            default_cat = cats[0] if cats else ""
            schemas.append(
                FeatureSchema(
                    name=col,
                    kind="categorical",
                    categories=cats,
                    default_cat=default_cat,
                )
            )
    return schemas


def _compute_feature_importance(
    pipeline: Pipeline,
    feature_cols: list[str],
    numeric_cols: list[str],
    categorical_cols: list[str],
) -> pd.DataFrame:
    """萃取模型特徵重要性並將 One-Hot 類別欄位加總回原始特徵名稱。"""
    regressor = pipeline.named_steps["regressor"]
    preprocessor: ColumnTransformer = pipeline.named_steps["preprocessor"]

    if hasattr(regressor, "feature_importances_"):
        raw_scores = np.asarray(regressor.feature_importances_, dtype=float)
    elif hasattr(regressor, "coef_"):
        raw_scores = np.abs(np.asarray(regressor.coef_, dtype=float).ravel())
    else:
        raw_scores = np.ones(len(feature_cols), dtype=float)

    aggregated: dict[str, float] = {col: 0.0 for col in feature_cols}
    cursor = 0

    for col in numeric_cols:
        if cursor < len(raw_scores):
            aggregated[col] += float(raw_scores[cursor])
            cursor += 1

    if categorical_cols:
        cat_pipe = preprocessor.named_transformers_["cat"]
        encoder: OneHotEncoder = cat_pipe.named_steps["encoder"]
        for col, cats in zip(categorical_cols, encoder.categories_):
            n_cats = len(cats)
            aggregated[col] += float(np.sum(raw_scores[cursor : cursor + n_cats]))
            cursor += n_cats

    total = sum(aggregated.values())
    rows = [
        {
            "特徵": col,
            "重要性": (score / total) if total > 0 else (1.0 / len(feature_cols)),
        }
        for col, score in aggregated.items()
    ]
    return pd.DataFrame(rows).sort_values("重要性", ascending=False).reset_index(drop=True)


def train_regression_model(
    df: pd.DataFrame,
    feature_cols: list[str],
    target_col: str,
    model_name: str = "隨機森林",
    test_size: float = 0.2,
    random_state: int = 42,
) -> TrainingResult:
    """訓練迴歸模型並回傳評估結果與可用於預測的 Pipeline。"""
    if not feature_cols:
        raise ValueError("請至少選擇一個特徵欄位。")
    if target_col in feature_cols:
        raise ValueError("目標欄位不可同時作為特徵欄位。")
    if target_col not in df.columns:
        raise ValueError(f"資料集中找不到目標欄位：{target_col}")
    if model_name not in MODEL_REGISTRY:
        raise ValueError(f"不支援的模型類型：{model_name}")
    if not 0.05 <= test_size <= 0.5:
        raise ValueError("測試集比例必須介於 5% 與 50% 之間。")

    work_df = df.loc[:, feature_cols + [target_col]].dropna(subset=[target_col]).copy()
    if len(work_df) < 10:
        raise ValueError("有效資料筆數過少（至少需要 10 筆），無法訓練模型。")

    work_df[target_col] = pd.to_numeric(work_df[target_col], errors="raise")

    numeric_cols = [
        col for col in feature_cols if pd.api.types.is_numeric_dtype(work_df[col])
    ]
    categorical_cols = [col for col in feature_cols if col not in numeric_cols]

    for col in categorical_cols:
        work_df[col] = work_df[col].astype(str)

    X = work_df[feature_cols]
    y = work_df[target_col]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=test_size, random_state=random_state
    )

    transformers: list[tuple[str, Pipeline, list[str]]] = []
    if numeric_cols:
        num_pipe = Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="median")),
                ("scaler", StandardScaler()),
            ]
        )
        transformers.append(("num", num_pipe, numeric_cols))
    if categorical_cols:
        cat_pipe = Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="most_frequent")),
                (
                    "encoder",
                    OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                ),
            ]
        )
        transformers.append(("cat", cat_pipe, categorical_cols))

    preprocessor = ColumnTransformer(transformers=transformers, remainder="drop")
    estimator = MODEL_REGISTRY[model_name](random_state)
    pipeline = Pipeline(
        steps=[
            ("preprocessor", preprocessor),
            ("regressor", estimator),
        ]
    )

    pipeline.fit(X_train, y_train)
    y_pred = np.asarray(pipeline.predict(X_test), dtype=float)
    y_true = np.asarray(y_test, dtype=float)

    r2 = float(r2_score(y_true, y_pred))
    rmse = float(root_mean_squared_error(y_true, y_pred))
    mae = float(mean_absolute_error(y_true, y_pred))

    eval_df = pd.DataFrame(
        {
            "實際值": y_true,
            "預測值": y_pred,
            "殘差": y_true - y_pred,
        }
    )

    importance_df = _compute_feature_importance(
        pipeline, feature_cols, numeric_cols, categorical_cols
    )
    schemas = build_feature_schemas(work_df, feature_cols)

    return TrainingResult(
        model_name=model_name,
        feature_cols=list(feature_cols),
        target_col=target_col,
        test_size=test_size,
        random_state=random_state,
        train_count=len(X_train),
        test_count=len(X_test),
        r2=r2,
        rmse=rmse,
        mae=mae,
        pipeline=pipeline,
        eval_df=eval_df,
        importance_df=importance_df,
        feature_schemas=schemas,
        target_mean=float(np.mean(y.to_numpy(dtype=float))),
    )


def predict_single(result: TrainingResult, inputs: dict[str, float | str]) -> float:
    """根據單筆特徵輸入進行銷售額預測。"""
    row: dict[str, list[Any]] = {}
    for schema in result.feature_schemas:
        if schema.name not in inputs:
            raise ValueError(f"缺少預測所需的特徵欄位：{schema.name}")
        val = inputs[schema.name]
        row[schema.name] = [float(val) if schema.kind == "numeric" else str(val)]

    input_df = pd.DataFrame(row)
    prediction = result.pipeline.predict(input_df)
    return float(prediction[0])


def predict_batch(result: TrainingResult, df: pd.DataFrame) -> pd.DataFrame:
    """針對上傳的多筆資料進行批次銷售額預測，並附加預測結果欄位。"""
    missing = [col for col in result.feature_cols if col not in df.columns]
    if missing:
        raise ValueError(f"待預測資料缺少以下必要欄位：{', '.join(missing)}")

    input_df = df[result.feature_cols].copy()
    for schema in result.feature_schemas:
        if schema.kind == "categorical":
            input_df[schema.name] = input_df[schema.name].astype(str)

    preds = result.pipeline.predict(input_df)
    output_df = df.copy()
    output_df[f"預測_{result.target_col}"] = np.round(np.asarray(preds, dtype=float), 2)
    return output_df
