"""英鎊期貨次日振幅預測機器學習管線模組。

提供訓練集／測試集 CSV 載入、資料概覽統計、依「驗證折」欄位之擴展窗口
時序交叉驗證、Scikit-Learn 迴歸模型訓練、測試集評估、特徵重要度萃取與
模型序列化匯出功能。
"""

from __future__ import annotations

import io
import pickle
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from time import perf_counter
from typing import Any, BinaryIO

import numpy as np
import pandas as pd
from sklearn.ensemble import (
    GradientBoostingRegressor,
    HistGradientBoostingRegressor,
    RandomForestRegressor,
)
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_TRAIN_PATH = BASE_DIR / "英鎊期貨_訓練集.csv"
DEFAULT_TEST_PATH = BASE_DIR / "英鎊期貨_測試集.csv"

DEFAULT_DATE_COL = "日期"
DEFAULT_FOLD_COL = "驗證折"
DEFAULT_TARGET_COL = "y_next_range"
DEFAULT_FEATURES: tuple[str, ...] = (
    "range_ma20",
    "range_pts",
    "regime_post_2011",
)

SUPPORTED_MODELS: tuple[str, ...] = (
    "Random Forest",
    "Gradient Boosting",
    "HistGradientBoosting",
    "Ridge",
    "Linear Regression",
)

LINEAR_MODELS = {"Ridge", "Linear Regression"}


@dataclass(frozen=True)
class DataOverview:
    """封裝資料概覽頁所需之筆數、缺失值與驗證折摘要。"""

    train_count: int
    test_count: int
    feature_count: int
    missing_model_cells: int
    missing_fold_cells: int
    total_missing_cells: int
    has_fold_cv: bool
    cv_description: str
    fold_summary: pd.DataFrame


@dataclass(frozen=True)
class ModelConfig:
    """封裝訓練所需之模型種類、欄位名稱與超參數。"""

    model_name: str = "Random Forest"
    target_col: str = DEFAULT_TARGET_COL
    feature_cols: tuple[str, ...] = DEFAULT_FEATURES
    n_estimators: int = 300
    max_depth: int | None = 8
    min_samples_leaf: int = 5
    learning_rate: float = 0.05
    alpha: float = 1.0
    random_state: int = 42


@dataclass
class TrainingResult:
    """封裝單次訓練、交叉驗證、測試集評估與特徵重要度結果。"""

    run_id: int
    timestamp: str
    model_name: str
    target_col: str
    date_col: str
    feature_cols: list[str]
    train_count: int
    test_count: int
    cv_mode_label: str
    cv_folds: int
    cv_rmse_mean: float
    cv_mae_mean: float
    cv_r2_mean: float
    cv_fold_metrics: pd.DataFrame
    test_rmse: float
    test_mae: float
    test_r2: float
    eval_df: pd.DataFrame
    importance_df: pd.DataFrame
    importance_method: str
    duration_sec: float
    pipeline: Pipeline


def _read_csv_with_fallback(source: Path | str | BinaryIO) -> pd.DataFrame:
    """嘗試以常見編碼讀取 CSV，支援檔案路徑或記憶體串流。"""
    encodings = ("utf-8-sig", "utf-8", "cp950")
    if isinstance(source, (Path, str)):
        last_err: Exception | None = None
        for enc in encodings:
            try:
                return pd.read_csv(source, encoding=enc)
            except UnicodeDecodeError as err:
                last_err = err
        raise ValueError(f"無法解析 CSV 編碼：{source}") from last_err

    raw_bytes = source.read()
    if hasattr(source, "seek"):
        source.seek(0)
    last_err = None
    for enc in encodings:
        try:
            return pd.read_csv(io.BytesIO(raw_bytes), encoding=enc)
        except UnicodeDecodeError as err:
            last_err = err
    raise ValueError("無法解析上傳的 CSV 檔案編碼，請使用 UTF-8 編碼。") from last_err


def load_csv_data(
    source: Path | str | BinaryIO,
    date_col: str | None = DEFAULT_DATE_COL,
) -> pd.DataFrame:
    """載入 CSV 資料並依日期欄（若存在且可解析）升冪排序。"""
    df = _read_csv_with_fallback(source)
    if date_col and date_col in df.columns:
        parsed = pd.to_datetime(df[date_col], errors="coerce")
        if parsed.notna().all():
            df = df.assign(_sort_date=parsed).sort_values("_sort_date").drop(
                columns=["_sort_date"]
            )
            df[date_col] = parsed.loc[df.index].dt.strftime("%Y-%m-%d")
    return df.reset_index(drop=True)


def get_target_candidates(
    df: pd.DataFrame,
    date_col: str | None = None,
    fold_col: str = DEFAULT_FOLD_COL,
) -> list[str]:
    """回傳適合作為預測目標的數值欄位，預設將 y_next_range 置於首位。"""
    excluded = {fold_col}
    if date_col:
        excluded.add(date_col)
    numeric_cols = [
        str(col)
        for col in df.select_dtypes(include=[np.number]).columns
        if str(col) not in excluded
    ]
    if DEFAULT_TARGET_COL in numeric_cols:
        numeric_cols.remove(DEFAULT_TARGET_COL)
        return [DEFAULT_TARGET_COL, *numeric_cols]
    return numeric_cols


def get_date_candidates(df: pd.DataFrame) -> list[str]:
    """回傳可能作為日期索引的欄位名稱，優先保留「日期」欄。"""
    candidates: list[str] = []
    if DEFAULT_DATE_COL in df.columns:
        candidates.append(DEFAULT_DATE_COL)
    for col in df.columns:
        col_str = str(col)
        if col_str in candidates:
            continue
        if not pd.api.types.is_numeric_dtype(df[col]):
            candidates.append(col_str)
    if not candidates:
        candidates = [str(col) for col in df.columns]
    return candidates


def get_feature_candidates(
    df: pd.DataFrame,
    target_col: str,
    date_col: str | None = None,
    fold_col: str = DEFAULT_FOLD_COL,
) -> list[str]:
    """回傳可用於模型訓練的數值型特徵欄位清單。"""
    excluded = {target_col, fold_col}
    if date_col:
        excluded.add(date_col)
    prioritized = [
        col
        for col in DEFAULT_FEATURES
        if col in df.columns and col not in excluded and pd.api.types.is_numeric_dtype(df[col])
    ]
    others = [
        str(col)
        for col in df.select_dtypes(include=[np.number]).columns
        if str(col) not in excluded and str(col) not in prioritized
    ]
    return prioritized + others


def has_valid_fold_column(
    df: pd.DataFrame,
    fold_col: str = DEFAULT_FOLD_COL,
) -> bool:
    """檢查資料集是否包含有效且至少有兩折的「驗證折」欄位。"""
    if fold_col not in df.columns:
        return False
    fold_series = pd.Series(pd.to_numeric(df[fold_col], errors="coerce"), index=df.index)
    fold_vals = fold_series.dropna().unique()
    return len(fold_vals) >= 2


def build_cv_splits(
    train_df: pd.DataFrame,
    fold_col: str = DEFAULT_FOLD_COL,
    n_splits: int = 5,
) -> tuple[list[tuple[str, np.ndarray, np.ndarray]], str]:
    """建立時序交叉驗證切分索引。

    若存在有效的「驗證折」欄位，依擴展窗口（Expanding Window）規則切分：
    第 k 折訓練集為「驗證折為空值或小於 k」的資料，驗證集為「驗證折 == k」。
    若無該欄位則退回 sklearn TimeSeriesSplit。
    """
    if has_valid_fold_column(train_df, fold_col=fold_col):
        fold_series = pd.Series(
            pd.to_numeric(train_df[fold_col], errors="coerce"),
            index=train_df.index,
        )
        fold_ids = sorted(
            int(v) if float(v).is_integer() else float(v)
            for v in fold_series.dropna().unique()
        )
        splits: list[tuple[str, np.ndarray, np.ndarray]] = []
        for fid in fold_ids:
            train_mask = (fold_series.isna() | (fold_series < fid)).to_numpy(dtype=bool)
            val_mask = (fold_series == fid).to_numpy(dtype=bool)
            train_idx = np.flatnonzero(train_mask)
            val_idx = np.flatnonzero(val_mask)
            if len(train_idx) > 0 and len(val_idx) > 0:
                splits.append((f"折 {fid}", train_idx, val_idx))
        if len(splits) >= 2:
            return splits, f"依「{fold_col}」欄位進行擴展窗口時序交叉驗證（{len(splits)} 折）"

    effective_splits = min(n_splits, max(2, len(train_df) - 1))
    tscv = TimeSeriesSplit(n_splits=effective_splits)
    fallback_splits = [
        (f"折 {idx}", train_idx, val_idx)
        for idx, (train_idx, val_idx) in enumerate(tscv.split(train_df), start=1)
    ]
    return fallback_splits, f"依時間順序進行 TimeSeriesSplit 交叉驗證（{effective_splits} 折）"


def compute_data_overview(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    feature_cols: list[str],
    target_col: str,
    date_col: str = DEFAULT_DATE_COL,
    fold_col: str = DEFAULT_FOLD_COL,
) -> DataOverview:
    """計算第 1 頁「資料概覽」所需的 KPI 與驗證折摘要表格。"""
    train_check_cols = [c for c in [*feature_cols, target_col, date_col] if c in train_df.columns]
    test_check_cols = [c for c in [*feature_cols, target_col, date_col] if c in test_df.columns]

    missing_train_model = int(train_df[train_check_cols].isna().sum().sum()) if train_check_cols else 0
    missing_test_model = int(test_df[test_check_cols].isna().sum().sum()) if test_check_cols else 0
    missing_model_cells = missing_train_model + missing_test_model
    missing_fold_cells = (
        int(np.sum(train_df[fold_col].isna().to_numpy(dtype=bool)))
        if fold_col in train_df.columns
        else 0
    )
    total_missing_cells = int(train_df.isna().sum().sum() + test_df.isna().sum().sum())

    splits, cv_description = build_cv_splits(train_df, fold_col=fold_col)
    has_fold = has_valid_fold_column(train_df, fold_col=fold_col)

    fold_rows: list[dict[str, Any]] = []
    for label, tr_idx, va_idx in splits:
        tr_sub = train_df.iloc[tr_idx]
        va_sub = train_df.iloc[va_idx]
        tr_period = (
            f"{tr_sub[date_col].iloc[0]} ~ {tr_sub[date_col].iloc[-1]}"
            if date_col in train_df.columns and not tr_sub.empty
            else "—"
        )
        va_period = (
            f"{va_sub[date_col].iloc[0]} ~ {va_sub[date_col].iloc[-1]}"
            if date_col in train_df.columns and not va_sub.empty
            else "—"
        )
        fold_rows.append(
            {
                "驗證折": label,
                "訓練筆數": int(len(tr_idx)),
                "訓練期間": tr_period,
                "驗證筆數": int(len(va_idx)),
                "驗證期間": va_period,
            }
        )

    return DataOverview(
        train_count=int(len(train_df)),
        test_count=int(len(test_df)),
        feature_count=len(feature_cols),
        missing_model_cells=missing_model_cells,
        missing_fold_cells=missing_fold_cells,
        total_missing_cells=total_missing_cells,
        has_fold_cv=has_fold,
        cv_description=cv_description,
        fold_summary=pd.DataFrame(fold_rows),
    )


def build_model_pipeline(config: ModelConfig) -> Pipeline:
    """依模型名稱與超參數建構 Scikit-Learn Pipeline。"""
    steps: list[tuple[str, Any]] = [("imputer", SimpleImputer(strategy="median"))]
    name = config.model_name

    if name == "Random Forest":
        estimator: Any = RandomForestRegressor(
            n_estimators=config.n_estimators,
            max_depth=config.max_depth,
            min_samples_leaf=config.min_samples_leaf,
            random_state=config.random_state,
            n_jobs=-1,
        )
    elif name == "Gradient Boosting":
        estimator = GradientBoostingRegressor(
            n_estimators=config.n_estimators,
            learning_rate=config.learning_rate,
            max_depth=config.max_depth if config.max_depth is not None else 4,
            min_samples_leaf=config.min_samples_leaf,
            random_state=config.random_state,
        )
    elif name == "HistGradientBoosting":
        estimator = HistGradientBoostingRegressor(
            max_iter=config.n_estimators,
            learning_rate=config.learning_rate,
            max_depth=config.max_depth,
            min_samples_leaf=config.min_samples_leaf,
            random_state=config.random_state,
        )
    elif name == "Ridge":
        steps.append(("scaler", StandardScaler()))
        estimator = Ridge(alpha=config.alpha)
    elif name == "Linear Regression":
        steps.append(("scaler", StandardScaler()))
        estimator = LinearRegression()
    else:
        raise ValueError(f"不支援的模型名稱：{name}")

    steps.append(("model", estimator))
    return Pipeline(steps)


def extract_feature_importance(
    pipeline: Pipeline,
    X_eval: pd.DataFrame,
    y_eval: np.ndarray,
    feature_cols: list[str],
    random_state: int = 42,
) -> tuple[pd.DataFrame, str]:
    """萃取並正規化特徵重要度。"""
    estimator = pipeline.named_steps["model"]
    method = "模型內建重要度 (Gini / Split Gain)"

    if hasattr(estimator, "feature_importances_"):
        raw_scores = np.asarray(estimator.feature_importances_, dtype=float)
    elif hasattr(estimator, "coef_"):
        raw_scores = np.abs(np.asarray(estimator.coef_, dtype=float).ravel())
        method = "標準化迴歸係數絕對值 (|Coef|)"
    else:
        perm: Any = permutation_importance(
            pipeline,
            X_eval,
            y_eval,
            n_repeats=10,
            random_state=random_state,
            scoring="neg_root_mean_squared_error",
        )
        raw_scores = np.maximum(np.asarray(perm.importances_mean, dtype=np.float64), 0.0)
        method = "排列重要度 (Permutation Importance)"

    total = float(raw_scores.sum())
    normalized = raw_scores / total if total > 0 else np.zeros_like(raw_scores)

    df_imp = pd.DataFrame(
        {
            "特徵": feature_cols,
            "重要性": np.round(normalized, 6),
            "占比 (%)": np.round(normalized * 100.0, 2),
        }
    )
    df_imp = df_imp.sort_values("重要性", ascending=False).reset_index(drop=True)
    return df_imp, method


def train_and_evaluate(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    config: ModelConfig,
    run_id: int = 1,
    date_col: str = DEFAULT_DATE_COL,
    fold_col: str = DEFAULT_FOLD_COL,
) -> TrainingResult:
    """執行時序交叉驗證與測試集評估，回傳完整訓練結果。"""
    feature_cols = list(config.feature_cols)
    if not feature_cols:
        raise ValueError("請至少選擇一個特徵欄位。")
    if config.target_col not in train_df.columns or config.target_col not in test_df.columns:
        raise ValueError(f"訓練集與測試集皆需包含目標欄位「{config.target_col}」。")
    missing_train_feats = [c for c in feature_cols if c not in train_df.columns]
    missing_test_feats = [c for c in feature_cols if c not in test_df.columns]
    if missing_train_feats or missing_test_feats:
        raise ValueError("訓練集或測試集缺少部分選取的特徵欄位，請重新確認設定。")

    t_start = perf_counter()

    clean_train = train_df.dropna(subset=[config.target_col]).reset_index(drop=True)
    clean_test = test_df.dropna(subset=[config.target_col]).reset_index(drop=True)
    if clean_train.empty or clean_test.empty:
        raise ValueError("移除目標欄空值後，訓練集或測試集筆數為 0，無法訓練。")

    splits, cv_mode_label = build_cv_splits(clean_train, fold_col=fold_col)
    fold_metrics_rows: list[dict[str, Any]] = []
    X_train_all = pd.DataFrame(clean_train[feature_cols])
    y_train_all = np.asarray(
        pd.to_numeric(clean_train[config.target_col], errors="raise"),
        dtype=np.float64,
    )

    for fold_label, tr_idx, va_idx in splits:
        fold_pipe = build_model_pipeline(config)
        X_tr, y_tr = X_train_all.iloc[tr_idx], y_train_all[tr_idx]
        X_va, y_va = X_train_all.iloc[va_idx], y_train_all[va_idx]
        fold_pipe.fit(X_tr, y_tr)
        va_pred = np.asarray(fold_pipe.predict(X_va), dtype=np.float64)
        fold_metrics_rows.append(
            {
                "驗證折": fold_label,
                "訓練筆數": int(len(tr_idx)),
                "驗證筆數": int(len(va_idx)),
                "RMSE": float(root_mean_squared_error(y_va, va_pred)),
                "MAE": float(mean_absolute_error(y_va, va_pred)),
                "R²": float(r2_score(y_va, va_pred)),
            }
        )

    cv_fold_metrics = pd.DataFrame(fold_metrics_rows)
    cv_rmse_mean = float(np.mean(cv_fold_metrics["RMSE"].to_numpy(dtype=np.float64)))
    cv_mae_mean = float(np.mean(cv_fold_metrics["MAE"].to_numpy(dtype=np.float64)))
    cv_r2_mean = float(np.mean(cv_fold_metrics["R²"].to_numpy(dtype=np.float64)))

    final_pipeline = build_model_pipeline(config)
    final_pipeline.fit(X_train_all, y_train_all)

    X_test = pd.DataFrame(clean_test[feature_cols])
    y_test = np.asarray(
        pd.to_numeric(clean_test[config.target_col], errors="raise"),
        dtype=np.float64,
    )
    y_pred = np.asarray(final_pipeline.predict(X_test), dtype=np.float64)

    test_rmse = float(root_mean_squared_error(y_test, y_pred))
    test_mae = float(mean_absolute_error(y_test, y_pred))
    test_r2 = float(r2_score(y_test, y_pred))

    eval_df = pd.DataFrame(
        {
            "序號": np.arange(1, len(clean_test) + 1),
            "日期": clean_test[date_col].astype(str)
            if date_col in clean_test.columns
            else np.arange(1, len(clean_test) + 1).astype(str),
            "實際值": y_test,
            "預測值": np.round(y_pred, 4),
            "誤差 (實際-預測)": np.round(y_test - y_pred, 4),
        }
    )
    for col in feature_cols:
        eval_df[col] = clean_test[col].to_numpy()

    importance_df, importance_method = extract_feature_importance(
        final_pipeline,
        X_test,
        y_test,
        feature_cols,
        random_state=config.random_state,
    )

    duration_sec = round(perf_counter() - t_start, 3)

    return TrainingResult(
        run_id=run_id,
        timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        model_name=config.model_name,
        target_col=config.target_col,
        date_col=date_col,
        feature_cols=feature_cols,
        train_count=int(len(clean_train)),
        test_count=int(len(clean_test)),
        cv_mode_label=cv_mode_label,
        cv_folds=int(len(cv_fold_metrics)),
        cv_rmse_mean=cv_rmse_mean,
        cv_mae_mean=cv_mae_mean,
        cv_r2_mean=cv_r2_mean,
        cv_fold_metrics=cv_fold_metrics,
        test_rmse=test_rmse,
        test_mae=test_mae,
        test_r2=test_r2,
        eval_df=eval_df,
        importance_df=importance_df,
        importance_method=importance_method,
        duration_sec=duration_sec,
        pipeline=final_pipeline,
    )


def predict_batch(
    pipeline: Pipeline,
    df: pd.DataFrame,
    feature_cols: list[str],
    pred_col_name: str = "預測值",
) -> pd.DataFrame:
    """使用已訓練 Pipeline 對新資料批次進行推論。"""
    missing = [c for c in feature_cols if c not in df.columns]
    if missing:
        raise ValueError(f"上傳資料缺少訓練所需特徵欄位：{', '.join(missing)}")
    preds = np.asarray(pipeline.predict(df[feature_cols]), dtype=float)
    out = df.copy()
    out[pred_col_name] = np.round(preds, 4)
    return out


def serialize_model_bundle(result: TrainingResult) -> bytes:
    """將訓練完成之 Pipeline 與中繼資訊序列化為 .pkl bytes。"""
    bundle = {
        "model_name": result.model_name,
        "target_col": result.target_col,
        "date_col": result.date_col,
        "feature_cols": result.feature_cols,
        "trained_at": result.timestamp,
        "cv_folds": result.cv_folds,
        "cv_rmse_mean": result.cv_rmse_mean,
        "test_rmse": result.test_rmse,
        "test_mae": result.test_mae,
        "test_r2": result.test_r2,
        "pipeline": result.pipeline,
    }
    return pickle.dumps(bundle)
