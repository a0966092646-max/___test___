"""時間序列振幅預測機器學習管線模組。

提供雙來源 CSV（訓練集／測試集）載入與基準公式合併、資料總覽統計、
時間切分、TimeSeriesSplit 交叉驗證、Scikit-Learn 迴歸訓練與基準公式比較功能。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import math
from pathlib import Path
from time import perf_counter
from typing import Any, Literal, TypedDict

import numpy as np
import pandas as pd
from sklearn.ensemble import (
    GradientBoostingRegressor,
    HistGradientBoostingRegressor,
    RandomForestRegressor,
)
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

TRAIN_DATASET_PATH = Path(__file__).resolve().parent / "英鎊期貨_訓練集.csv"
DEFAULT_DATASET_PATH = TRAIN_DATASET_PATH
TEST_DATASET_PATH = TRAIN_DATASET_PATH.with_name("英鎊期貨_測試集.csv")
BASELINE_REF_PATH = TRAIN_DATASET_PATH.with_name("特徵工程X3_建模資料.csv")
LAST_DEV_LABEL_DATE = "2019-12-31"

DATE_COL = "日期"
SPLIT_COL = "資料集"
TARGET_COL_DEFAULT = "Y_次日振幅(點)"
BASELINE_COL = "預測Y（公式）"

FEATURE_CANDIDATES: tuple[str, ...] = (
    "range_ma20",
    "range_pts",
    "regime_post_2011",
)

DEV_SPLIT_VALUE = "開發期(≤2019)"
TEST_SPLIT_VALUE = "保留測試期(≥2020)"

SUPPORTED_MODELS: tuple[str, ...] = (
    "Random Forest",
    "Gradient Boosting",
    "HistGradientBoosting",
    "Ridge",
    "Linear Regression",
)


class SourceFileInfo(TypedDict):
    """單一來源 CSV 檔案的名稱、用途、維度與期間資訊。"""

    檔名: str
    用途: str
    資料集: str
    原始列數: int
    原始欄數: int
    期間: str
    備註: str


@dataclass(frozen=True)
class DatasetOverview:
    """封裝第 1 頁「資料總覽」所需之完整摘要統計與表格。"""

    row_count: int
    col_count: int
    date_min: str
    date_max: str
    missing_col_count: int
    source_files: pd.DataFrame
    split_summary: pd.DataFrame
    column_roles: pd.DataFrame
    correlation_summary: pd.DataFrame
    target_stats: dict[str, float]
    baseline_mae: float | None


@dataclass(frozen=True)
class SplitConfig:
    """封裝訓練/測試切分與時間序列交叉驗證設定。"""

    mode: Literal["dataset_col", "custom_date"] = "dataset_col"
    custom_split_date: date | None = None
    cv_folds: int = 5


@dataclass(frozen=True)
class ModelConfig:
    """封裝目標欄位、特徵清單、模型種類與超參數設定。"""

    model_name: str = "Random Forest"
    target_col: str = TARGET_COL_DEFAULT
    feature_cols: tuple[str, ...] = FEATURE_CANDIDATES
    n_estimators: int = 300
    max_depth: int | None = 8
    min_samples_leaf: int = 5
    learning_rate: float = 0.05
    alpha: float = 1.0
    random_state: int = 42


@dataclass
class TrainingResult:
    """封裝單次模型訓練、CV 與保留測試期評估的完整結果。"""

    run_id: int
    timestamp: str
    model_name: str
    target_col: str
    feature_cols: list[str]
    train_count: int
    test_count: int
    train_label: str
    test_label: str
    cv_folds: int
    cv_mae_mean: float
    cv_rmse_mean: float
    cv_r2_mean: float
    cv_fold_metrics: pd.DataFrame
    test_mae: float
    test_rmse: float
    test_r2: float
    baseline_test_mae: float | None
    baseline_test_rmse: float | None
    baseline_test_r2: float | None
    eval_df: pd.DataFrame
    importance_df: pd.DataFrame
    duration_sec: float
    pipeline: Pipeline


def get_source_files_summary(
    train_path: Path | str = TRAIN_DATASET_PATH,
    test_path: Path | str = TEST_DATASET_PATH,
) -> list[SourceFileInfo]:
    """讀取訓練集與測試集兩份來源 CSV 的檔名、原始維度與日期區間。"""
    specs = (
        (Path(train_path), "訓練集", DEV_SPLIT_VALUE, "略過「驗證折」欄位"),
        (Path(test_path), "測試集", TEST_SPLIT_VALUE, "保留測試期"),
    )
    summaries: list[SourceFileInfo] = []
    for file_path, role, split_label, note in specs:
        raw_df = pd.read_csv(file_path, encoding="utf-8-sig")
        dates = pd.to_datetime(raw_df[DATE_COL], errors="coerce").dropna()
        date_range = (
            f"{dates.min().strftime('%Y-%m-%d')} ~ {dates.max().strftime('%Y-%m-%d')}"
            if not dates.empty
            else "—"
        )
        summaries.append(
            {
                "檔名": file_path.name,
                "用途": role,
                "資料集": split_label,
                "原始列數": int(raw_df.shape[0]),
                "原始欄數": int(raw_df.shape[1]),
                "期間": date_range,
                "備註": note,
            }
        )
    return summaries


def load_modeling_data(
    path: Path | str = TRAIN_DATASET_PATH,
    test_path: Path | str = TEST_DATASET_PATH,
    ref_path: Path | str | None = BASELINE_REF_PATH,
) -> pd.DataFrame:
    """合併訓練集與測試集 CSV，並依日期對齊合併公式基準欄位。"""
    train_file = Path(path)
    test_file = Path(test_path)
    resolved_ref = (
        Path(ref_path)
        if ref_path is not None
        else train_file.with_name(BASELINE_REF_PATH.name)
    )

    parts: list[pd.DataFrame] = []
    for file, split in ((train_file, DEV_SPLIT_VALUE), (test_file, TEST_SPLIT_VALUE)):
        part = pd.read_csv(file, encoding="utf-8-sig")
        part = part.drop(columns="驗證折", errors="ignore")
        parts.append(
            part.rename(columns={"y_next_range": TARGET_COL_DEFAULT}).assign(
                **{SPLIT_COL: split}
            )
        )
    df = pd.concat(parts, ignore_index=True)
    parsed_dates = pd.to_datetime(df[DATE_COL], errors="raise")
    df = df.assign(_sort_date=parsed_dates).sort_values("_sort_date").drop(
        columns=["_sort_date"]
    )
    df[DATE_COL] = pd.to_datetime(df[DATE_COL], errors="raise").dt.strftime("%Y-%m-%d")

    if resolved_ref.exists():
        ref = pd.read_csv(resolved_ref, encoding="utf-8-sig")
        ref[DATE_COL] = pd.to_datetime(ref[DATE_COL]).dt.strftime("%Y-%m-%d")
        df = df.merge(
            ref[[DATE_COL, BASELINE_COL]],
            on=DATE_COL,
            how="left",
            validate="one_to_one",
        )
    df = df.reset_index(drop=True)
    df.attrs["last_dev_label_date"] = LAST_DEV_LABEL_DATE
    return df


def get_numeric_target_candidates(df: pd.DataFrame) -> list[str]:
    """回傳可作為目標 Y 的數值型欄位名稱，預設將 Y_次日振幅(點) 排在首位。"""
    excluded = {BASELINE_COL}
    numeric_cols = [
        str(col)
        for col in df.select_dtypes(include=[np.number]).columns
        if col not in excluded
    ]
    if TARGET_COL_DEFAULT in numeric_cols:
        numeric_cols.remove(TARGET_COL_DEFAULT)
        return [TARGET_COL_DEFAULT, *numeric_cols]
    return numeric_cols


def get_feature_candidates(df: pd.DataFrame, target_col: str) -> list[str]:
    """回傳可用於訓練的特徵欄位清單。"""
    base = [col for col in FEATURE_CANDIDATES if col in df.columns and col != target_col]
    extra = [
        str(col)
        for col in df.select_dtypes(include=[np.number]).columns
        if col not in set(base) and col not in {target_col, BASELINE_COL}
    ]
    return base + extra


def compute_baseline_mae(
    df: pd.DataFrame, target_col: str = TARGET_COL_DEFAULT
) -> float | None:
    """計算全體有效資料列中，預測Y（公式）相對於目標 Y 的 MAE。"""
    if BASELINE_COL not in df.columns or target_col not in df.columns:
        return None
    sub = df.dropna(subset=[target_col, BASELINE_COL])
    if sub.empty:
        return None
    return float(
        mean_absolute_error(
            sub[target_col].to_numpy(dtype=float),
            sub[BASELINE_COL].to_numpy(dtype=float),
        )
    )


def _format_dtype_label(series: pd.Series) -> str:
    """將 pandas dtype 轉換為簡潔的型別名稱。"""
    if pd.api.types.is_integer_dtype(series):
        return "int"
    if pd.api.types.is_float_dtype(series):
        return "float"
    return "str"


def compute_dataset_overview(
    df: pd.DataFrame,
    target_col: str = TARGET_COL_DEFAULT,
    source_summaries: list[SourceFileInfo] | None = None,
) -> DatasetOverview:
    """計算第 1 頁「資料總覽」所需的指標、來源切分統計、欄位角色與相關係數。"""
    row_count, col_count = df.shape
    date_min = str(df[DATE_COL].min()) if DATE_COL in df.columns and row_count else "—"
    date_max = str(df[DATE_COL].max()) if DATE_COL in df.columns and row_count else "—"
    missing_col_count = int((df.isna().sum() > 0).sum())

    if source_summaries is None:
        source_summaries = (
            get_source_files_summary()
            if TRAIN_DATASET_PATH.exists() and TEST_DATASET_PATH.exists()
            else []
        )
    source_files = pd.DataFrame(source_summaries)
    split_to_file = {
        str(item["資料集"]): str(item["檔名"])
        for item in source_summaries
        if "資料集" in item and "檔名" in item
    }

    split_rows: list[dict[str, Any]] = []
    if SPLIT_COL in df.columns:
        order = [DEV_SPLIT_VALUE, TEST_SPLIT_VALUE]
        seen = [s for s in order if s in set(df[SPLIT_COL].astype(str))]
        others = [s for s in df[SPLIT_COL].astype(str).unique() if s not in seen]
        for split_name in seen + others:
            sub = df[df[SPLIT_COL].astype(str) == split_name]
            period = f"{sub[DATE_COL].min()} ~ {sub[DATE_COL].max()}"
            split_rows.append(
                {
                    "資料集": split_name,
                    "來源檔案": split_to_file.get(split_name, "—"),
                    "期間": period,
                    "筆數": int(len(sub)),
                    "占比": round(len(sub) / row_count * 100.0, 1) if row_count else 0.0,
                }
            )
    split_summary = pd.DataFrame(split_rows)

    present_features = [c for c in FEATURE_CANDIDATES if c in df.columns]
    role_rows: list[dict[str, str]] = [
        {
            "欄位": DATE_COL,
            "型別": _format_dtype_label(df[DATE_COL]) if DATE_COL in df.columns else "str",
            "角色": "時間索引",
        },
        {
            "欄位": SPLIT_COL,
            "型別": _format_dtype_label(df[SPLIT_COL]) if SPLIT_COL in df.columns else "str",
            "角色": "訓練／測試切分",
        },
        {
            "欄位": "、".join(present_features or FEATURE_CANDIDATES),
            "型別": " / ".join(_format_dtype_label(df[c]) for c in present_features)
            if present_features
            else "float / int / int",
            "角色": "特徵",
        },
        {
            "欄位": target_col,
            "型別": _format_dtype_label(df[target_col])
            if target_col in df.columns
            else "float",
            "角色": "目標 Y",
        },
    ]
    if BASELINE_COL in df.columns:
        role_rows.append(
            {
                "欄位": BASELINE_COL,
                "型別": _format_dtype_label(df[BASELINE_COL]),
                "角色": "基準比較",
            }
        )
    column_roles = pd.DataFrame(role_rows)

    corr_cols = [c for c in [BASELINE_COL, *FEATURE_CANDIDATES] if c in df.columns]
    corr_rows: list[dict[str, Any]] = []
    if target_col in df.columns and corr_cols:
        target_series = pd.to_numeric(df[target_col], errors="coerce")
        for col in corr_cols:
            col_series = pd.to_numeric(df[col], errors="coerce")
            corr_val = float(target_series.corr(col_series))
            corr_rows.append({"欄位": col, "相關係數": round(corr_val, 4)})
    correlation_summary = pd.DataFrame(corr_rows)
    if not correlation_summary.empty:
        correlation_summary = correlation_summary.sort_values(
            by="相關係數", key=lambda s: s.abs(), ascending=False
        ).reset_index(drop=True)

    target_vals = pd.to_numeric(df[target_col], errors="coerce").dropna()
    target_stats = {
        "mean": float(target_vals.mean()) if not target_vals.empty else 0.0,
        "median": float(target_vals.median()) if not target_vals.empty else 0.0,
        "std": float(target_vals.std()) if not target_vals.empty else 0.0,
        "max": float(target_vals.max()) if not target_vals.empty else 0.0,
        "min": float(target_vals.min()) if not target_vals.empty else 0.0,
    }

    return DatasetOverview(
        row_count=row_count,
        col_count=col_count,
        date_min=date_min,
        date_max=date_max,
        missing_col_count=missing_col_count,
        source_files=source_files,
        split_summary=split_summary,
        column_roles=column_roles,
        correlation_summary=correlation_summary,
        target_stats=target_stats,
        baseline_mae=compute_baseline_mae(df, target_col),
    )


def split_train_test(
    df: pd.DataFrame, split_cfg: SplitConfig
) -> tuple[pd.DataFrame, pd.DataFrame, str, str]:
    """依資料集欄位或自訂日期切分點將資料拆分為訓練集與保留測試集。"""
    if split_cfg.mode == "dataset_col":
        if SPLIT_COL not in df.columns:
            raise ValueError(f"資料集中找不到切分欄位：{SPLIT_COL}")
        train_df = df[df[SPLIT_COL] == DEV_SPLIT_VALUE].reset_index(drop=True)
        test_df = df[df[SPLIT_COL] == TEST_SPLIT_VALUE].reset_index(drop=True)
        return train_df, test_df, "開發期", "保留測試期"

    if split_cfg.custom_split_date is None:
        raise ValueError("選擇自訂日期切分時，必須指定切分日期。")
    split_str = split_cfg.custom_split_date.strftime("%Y-%m-%d")
    date_series = pd.to_datetime(df[DATE_COL], errors="raise").dt.date
    train_df = df[date_series < split_cfg.custom_split_date].reset_index(drop=True)
    test_df = df[date_series >= split_cfg.custom_split_date].reset_index(drop=True)
    return train_df, test_df, f"< {split_str}", f"≥ {split_str}"


def build_pipeline(model_cfg: ModelConfig) -> Pipeline:
    """依模型設定建立包含缺值補齊與必要標準化的 Scikit-Learn Pipeline。"""
    name = model_cfg.model_name
    if name not in SUPPORTED_MODELS:
        raise ValueError(f"不支援的模型類型：{name}")

    steps: list[tuple[str, Any]] = [("imputer", SimpleImputer(strategy="median"))]
    if name == "Random Forest":
        estimator: Any = RandomForestRegressor(
            n_estimators=model_cfg.n_estimators,
            max_depth=model_cfg.max_depth,
            min_samples_leaf=model_cfg.min_samples_leaf,
            random_state=model_cfg.random_state,
            n_jobs=-1,
        )
    elif name == "Gradient Boosting":
        estimator = GradientBoostingRegressor(
            n_estimators=model_cfg.n_estimators,
            learning_rate=model_cfg.learning_rate,
            max_depth=model_cfg.max_depth or 3,
            min_samples_leaf=model_cfg.min_samples_leaf,
            random_state=model_cfg.random_state,
        )
    elif name == "HistGradientBoosting":
        estimator = HistGradientBoostingRegressor(
            max_iter=model_cfg.n_estimators,
            learning_rate=model_cfg.learning_rate,
            max_depth=model_cfg.max_depth,
            min_samples_leaf=model_cfg.min_samples_leaf,
            random_state=model_cfg.random_state,
        )
    elif name == "Ridge":
        steps.append(("scaler", StandardScaler()))
        estimator = Ridge(alpha=model_cfg.alpha)
    else:
        steps.append(("scaler", StandardScaler()))
        estimator = LinearRegression()

    steps.append(("regressor", estimator))
    return Pipeline(steps=steps)


def _compute_feature_importance(
    pipeline: Pipeline, feature_cols: list[str], x_train: pd.DataFrame
) -> pd.DataFrame:
    """萃取特徵重要度並正規化為總和 1.0；若模型不提供則回退為排列/變異數貢獻。"""
    regressor = pipeline.named_steps["regressor"]
    if hasattr(regressor, "feature_importances_"):
        raw_scores = np.asarray(regressor.feature_importances_, dtype=float)
    elif hasattr(regressor, "coef_"):
        raw_scores = np.abs(np.asarray(regressor.coef_, dtype=float).ravel())
    else:
        # HistGradientBoostingRegressor 無內建 feature_importances_，改以置換重要度估計
        from sklearn.inspection import permutation_importance

        y_hat = pipeline.predict(x_train)
        perm = permutation_importance(
            pipeline,
            x_train,
            y_hat,
            n_repeats=5,
            random_state=42,
            scoring="neg_mean_absolute_error",
        )
        raw_scores = np.maximum(np.asarray(perm.importances_mean, dtype=float), 0.0)

    total = float(np.sum(raw_scores))
    rows = [
        {
            "特徵": col,
            "重要性": float(score / total) if total > 0 else (1.0 / len(feature_cols)),
        }
        for col, score in zip(feature_cols, raw_scores)
    ]
    return pd.DataFrame(rows).sort_values("重要性", ascending=False).reset_index(drop=True)


def _run_time_series_cv(
    x_train: pd.DataFrame,
    y_train: pd.Series,
    model_cfg: ModelConfig,
    cv_folds: int,
    feature_dates: pd.Series | None = None,
    label_dates: pd.Series | None = None,
) -> pd.DataFrame:
    """在時間序列訓練集上執行 TimeSeriesSplit 交叉驗證並回傳各折指標。"""
    tscv = TimeSeriesSplit(n_splits=cv_folds)
    fold_rows: list[dict[str, Any]] = []
    for fold_idx, (tr_idx, val_idx) in enumerate(tscv.split(x_train), start=1):
        if label_dates is not None and feature_dates is not None:
            known = label_dates.iloc[tr_idx] < feature_dates.iloc[val_idx[0]]
            tr_idx = tr_idx[known.to_numpy()]
            if not len(tr_idx):
                raise ValueError("隔離跨期標籤後，交叉驗證的訓練樣本不足。")
        pipe = build_pipeline(model_cfg)
        pipe.fit(x_train.iloc[tr_idx], y_train.iloc[tr_idx])
        val_pred = np.asarray(pipe.predict(x_train.iloc[val_idx]), dtype=float)
        val_true = np.asarray(y_train.iloc[val_idx], dtype=float)
        fold_rows.append(
            {
                "折次": fold_idx,
                "訓練筆數": int(len(tr_idx)),
                "驗證筆數": int(len(val_idx)),
                "MAE": float(mean_absolute_error(val_true, val_pred)),
                "RMSE": float(root_mean_squared_error(val_true, val_pred)),
                "R²": float(r2_score(val_true, val_pred)),
            }
        )
    return pd.DataFrame(fold_rows)


def train_and_evaluate(
    df: pd.DataFrame,
    split_cfg: SplitConfig,
    model_cfg: ModelConfig,
    run_id: int = 1,
) -> TrainingResult:
    """執行切分、時間序列交叉驗證、模型訓練與保留測試期評估。"""
    start_ts = perf_counter()
    feature_cols = list(model_cfg.feature_cols)
    if not feature_cols:
        raise ValueError("請至少選擇一個特徵欄位。")
    if model_cfg.target_col in feature_cols:
        raise ValueError("目標欄位不可同時作為特徵欄位。")
    if model_cfg.target_col not in df.columns:
        raise ValueError(f"資料集中找不到目標欄位：{model_cfg.target_col}")

    # 先在完整交易日序列對齊目標，再套用切分與缺值排除。
    label_date_col = "_target_available_date"
    if model_cfg.target_col == TARGET_COL_DEFAULT:
        dates = pd.to_datetime(df[DATE_COL], errors="raise")
        if dates.isna().any() or dates.duplicated().any():
            raise ValueError("次日振幅模型需要每個交易日恰有一列，且日期不可空白。")
        df = df.loc[dates.sort_values().index].reset_index(drop=True)
        dates = pd.to_datetime(df[DATE_COL])
        label_dates = dates.shift(-1)
        known = df.attrs.get("last_dev_label_date")
        if known is None and SPLIT_COL in df.columns and DEV_SPLIT_VALUE in set(df[SPLIT_COL]):
            known = LAST_DEV_LABEL_DATE
        if known and SPLIT_COL in df.columns:
            dev_indices = df.index[df[SPLIT_COL] == DEV_SPLIT_VALUE]
            if len(dev_indices):
                label_dates.loc[dev_indices[-1]] = pd.Timestamp(known)
        df = df.assign(**{label_date_col: label_dates})
    train_df, test_df, train_label, test_label = split_train_test(df, split_cfg)
    if model_cfg.target_col == TARGET_COL_DEFAULT:
        # 內建開發期截至 2019 年底；自訂日期為測試期起日。
        boundary = pd.Timestamp(
            "2020-01-01" if split_cfg.mode == "dataset_col" else split_cfg.custom_split_date
        )
        train_df = train_df.loc[train_df[label_date_col] < boundary]

    required_cols = [model_cfg.target_col, *feature_cols]
    train_df = train_df.dropna(subset=required_cols).reset_index(drop=True)
    test_df = test_df.dropna(subset=required_cols).reset_index(drop=True)

    min_required = max(10, split_cfg.cv_folds + 5)
    if len(train_df) < min_required:
        raise ValueError(
            f"訓練資料筆數不足（目前 {len(train_df)} 筆，至少需要 {min_required} 筆）。"
        )
    if len(test_df) < 5:
        raise ValueError(f"測試資料筆數不足（目前 {len(test_df)} 筆，至少需要 5 筆）。")

    x_train = train_df[feature_cols]
    y_train = pd.to_numeric(train_df[model_cfg.target_col], errors="raise")
    x_test = test_df[feature_cols]
    y_test = pd.to_numeric(test_df[model_cfg.target_col], errors="raise")

    cv_df = _run_time_series_cv(
        x_train, y_train, model_cfg, split_cfg.cv_folds,
        feature_dates=pd.to_datetime(train_df[DATE_COL]) if model_cfg.target_col == TARGET_COL_DEFAULT else None,
        label_dates=train_df[label_date_col] if model_cfg.target_col == TARGET_COL_DEFAULT else None,
    )

    final_pipe = build_pipeline(model_cfg)
    final_pipe.fit(x_train, y_train)
    y_pred = np.asarray(final_pipe.predict(x_test), dtype=float)
    y_true = np.asarray(y_test, dtype=float)

    test_mae = float(mean_absolute_error(y_true, y_pred))
    test_rmse = float(root_mean_squared_error(y_true, y_pred))
    test_r2 = float(r2_score(y_true, y_pred))

    baseline_test_mae: float | None = None
    baseline_test_rmse: float | None = None
    baseline_test_r2: float | None = None
    has_baseline = BASELINE_COL in test_df.columns and not test_df[BASELINE_COL].isna().all()
    if has_baseline:
        y_base = pd.to_numeric(test_df[BASELINE_COL], errors="coerce").to_numpy(dtype=float)
        valid_mask = ~np.isnan(y_base)
        if valid_mask.any():
            baseline_test_mae = float(
                mean_absolute_error(y_true[valid_mask], y_base[valid_mask])
            )
            baseline_test_rmse = float(
                root_mean_squared_error(y_true[valid_mask], y_base[valid_mask])
            )
            baseline_test_r2 = float(r2_score(y_true[valid_mask], y_base[valid_mask]))

    eval_data: dict[str, Any] = {
        DATE_COL: test_df[DATE_COL] if DATE_COL in test_df.columns else np.arange(len(test_df)),
        SPLIT_COL: test_df[SPLIT_COL] if SPLIT_COL in test_df.columns else test_label,
    }
    for col in feature_cols:
        eval_data[col] = test_df[col]
    eval_data["實際值"] = y_true
    eval_data["預測值"] = np.round(y_pred, 2)
    eval_data["殘差"] = np.round(y_true - y_pred, 2)
    if has_baseline:
        y_base_arr = pd.to_numeric(test_df[BASELINE_COL], errors="coerce").to_numpy(dtype=float)
        eval_data[BASELINE_COL] = np.round(y_base_arr, 2)
        eval_data["公式殘差"] = np.round(y_true - y_base_arr, 2)

    eval_df = pd.DataFrame(eval_data)
    importance_df = _compute_feature_importance(final_pipe, feature_cols, x_train)
    duration_sec = round(perf_counter() - start_ts, 3)

    return TrainingResult(
        run_id=run_id,
        timestamp=datetime.now(timezone(timedelta(hours=8))).strftime("%H:%M:%S"),
        model_name=model_cfg.model_name,
        target_col=model_cfg.target_col,
        feature_cols=feature_cols,
        train_count=len(train_df),
        test_count=len(test_df),
        train_label=train_label,
        test_label=test_label,
        cv_folds=split_cfg.cv_folds,
        cv_mae_mean=float(cv_df["MAE"].mean()),
        cv_rmse_mean=float(cv_df["RMSE"].mean()),
        cv_r2_mean=float(cv_df["R²"].mean()),
        cv_fold_metrics=cv_df,
        test_mae=test_mae,
        test_rmse=test_rmse,
        test_r2=test_r2,
        baseline_test_mae=baseline_test_mae,
        baseline_test_rmse=baseline_test_rmse,
        baseline_test_r2=baseline_test_r2,
        eval_df=eval_df,
        importance_df=importance_df,
        duration_sec=duration_sec,
        pipeline=final_pipe,
    )


def _nice_axis_bound(value: float, *, upper: bool) -> float:
    """將座標軸極值對齊至整齊刻度邊界。"""
    if value == 0.0:
        return 0.0
    magnitude = 10.0 ** math.floor(math.log10(abs(value)))
    step = magnitude / 5.0 if abs(value) / magnitude < 2.0 else magnitude
    if upper:
        return round(math.ceil(value / step) * step, 6)
    return round(math.floor(value / step) * step, 6)


def _fit_equal_scale_grid(
    x_span: float, y_span: float, max_grid_width: int, max_grid_height: int
) -> tuple[int, int]:
    """依座標跨度計算維持 1:1 像素比例的最大網格寬高。"""
    scale = min(max_grid_width / x_span, max_grid_height / y_span)
    return max(100, round(x_span * scale)), max(100, round(y_span * scale))


def compute_equal_scale_scatter_config(
    actual_vals: pd.Series | np.ndarray,
    pred_vals: pd.Series | np.ndarray,
    *,
    max_grid_width: int = 590,
    max_grid_height: int = 228,
) -> dict[str, Any]:
    """計算橫軸與縱軸每單位像素距離一致的散佈圖刻度、網格尺寸與響應式斷點。"""
    actual_arr = np.asarray(actual_vals, dtype=float)
    pred_arr = np.asarray(pred_vals, dtype=float)
    actual_min = float(np.nanmin(actual_arr))
    actual_max = float(np.nanmax(actual_arr))
    pred_min = float(np.nanmin(pred_arr))
    pred_max = float(np.nanmax(pred_arr))

    x_min = 0.0 if actual_min >= 0.0 else _nice_axis_bound(actual_min, upper=False)
    y_min = 0.0 if pred_min >= 0.0 else _nice_axis_bound(pred_min, upper=False)
    x_max = _nice_axis_bound(actual_max, upper=True)
    y_max = _nice_axis_bound(pred_max, upper=True)
    if x_max <= x_min:
        x_max = x_min + 1.0
    if y_max <= y_min:
        y_max = y_min + 1.0

    x_span = x_max - x_min
    y_span = y_max - y_min
    grid_width, grid_height = _fit_equal_scale_grid(
        x_span, y_span, max_grid_width, max_grid_height
    )

    base_top = 42
    media: list[dict[str, Any]] = [
        {
            "query": {"minWidth": 661},
            "option": {
                "grid": {
                    "top": base_top,
                    "left": "center",
                    "width": grid_width,
                    "height": grid_height,
                }
            },
        }
    ]
    for max_container_w in (660, 580, 500, 420):
        gw, gh = _fit_equal_scale_grid(
            x_span, y_span, max_container_w - 140, max_grid_height
        )
        media.append(
            {
                "query": {"maxWidth": max_container_w},
                "option": {
                    "grid": {
                        "top": base_top + max(0, (max_grid_height - gh) // 2),
                        "left": "center",
                        "width": gw,
                        "height": gh,
                    }
                },
            }
        )

    line_start = max(x_min, y_min)
    line_end = min(x_max, y_max)
    return {
        "x_min": x_min,
        "x_max": x_max,
        "y_min": y_min,
        "y_max": y_max,
        "line_start": line_start,
        "line_end": line_end,
        "grid_width": grid_width,
        "grid_height": grid_height,
        "grid_top": base_top,
        "media": media,
    }


def build_experiment_record(result: TrainingResult) -> dict[str, Any]:
    """將 TrainingResult 轉為實驗紀錄表單列字典。"""
    return {
        "實驗": f"#{result.run_id}",
        "時間": result.timestamp,
        "模型": result.model_name,
        "特徵": ", ".join(result.feature_cols),
        "切分 (訓/測)": f"{result.train_count:,} / {result.test_count:,}",
        "CV MAE": round(result.cv_mae_mean, 2),
        "測試 MAE": round(result.test_mae, 2),
        "基準 MAE": round(result.baseline_test_mae, 2)
        if result.baseline_test_mae is not None
        else None,
        "RMSE": round(result.test_rmse, 2),
        "R²": round(result.test_r2, 4),
    }
