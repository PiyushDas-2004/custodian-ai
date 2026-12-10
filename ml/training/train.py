"""Compare fraud models on vendor-disjoint synthetic cohorts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from backend.app.fraud import FEATURE_NAMES, FEATURE_VERSION, feature_row
from datasets.generators.generate import generate


def metrics(y: np.ndarray, score: np.ndarray, cutoff: float) -> dict[str, Any]:
    prediction = score >= cutoff
    tn, fp, fn, tp = confusion_matrix(y, prediction, labels=[0, 1]).ravel().tolist()
    return {
        "cutoff": float(cutoff), "precision": float(precision_score(y, prediction, zero_division=0)),
        "recall": float(recall_score(y, prediction, zero_division=0)),
        "f1": float(f1_score(y, prediction, zero_division=0)),
        "roc_auc": float(roc_auc_score(y, score)), "average_precision": float(average_precision_score(y, score)),
        "false_positive_rate": fp / max(tn + fp, 1), "confusion_matrix": [[tn, fp], [fn, tp]],
    }


def train(size: int, seed: int, explain: bool = False) -> tuple[dict[str, Any], dict[str, Any]]:
    if size < 500:
        raise ValueError("Training requires at least 500 synthetic records.")
    invoices = generate(size, seed)["invoices"]
    x = np.asarray([
        feature_row(
            item["amount_cents"] / 100, item["typical_amount"], item["recent_count"],
            item["vendor_age_days"], item["payment_changed"], item["reference_similarity"],
            item["po_variance"], 425_000 <= item["amount_cents"] < 500_000,
        )
        for item in invoices
    ])
    y = np.asarray([item["fraud"] for item in invoices])
    groups = np.asarray([item["vendor_id"] for item in invoices])
    train_index, candidates = next(GroupShuffleSplit(
        n_splits=1, train_size=0.65, random_state=seed,
    ).split(x, y, groups))
    inner_val, inner_test = next(GroupShuffleSplit(
        n_splits=1, train_size=0.5, random_state=seed + 1,
    ).split(x[candidates], y[candidates], groups[candidates]))
    valid_index, test_index = candidates[inner_val], candidates[inner_test]
    model = make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", random_state=seed))
    model.fit(x[train_index], y[train_index])
    forest = IsolationForest(n_estimators=128, contamination=0.1, random_state=seed, n_jobs=1)
    forest.fit(x[train_index][y[train_index] == 0])
    # Tunable operating point comes from validation vendors. Keep held-out vendors untouched.
    val_score = model.decision_function(x[valid_index])
    cutoffs = np.quantile(val_score, np.linspace(0.05, 0.95, 37))
    cutoff = float(max(cutoffs, key=lambda value: f1_score(y[valid_index], val_score >= value)))
    x_test = x[test_index]
    y_test = y[test_index]
    rule_score = 2 * x_test[:, 4] + 2 * (x_test[:, 6] > 0.15) + (x_test[:, 5] > 0.75)
    classifier = model.named_steps["logisticregression"]
    weights = {name: float(value) for name, value in zip(FEATURE_NAMES, classifier.coef_[0])}
    evaluations = {
        "rules_baseline": metrics(y_test, rule_score, 2.0),
        "isolation_forest": metrics(y_test, -forest.decision_function(x_test), 0.0),
        "logistic_regression": metrics(y_test, model.decision_function(x_test), cutoff),
    }
    report = {
        "dataset": "fixed-seed synthetic invoices", "seed": seed, "feature_version": FEATURE_VERSION,
        "train_rows": len(train_index), "validation_rows": len(valid_index), "test_rows": len(test_index),
        "train_vendors": len(set(groups[train_index])), "validation_vendors": len(set(groups[valid_index])),
        "test_vendors": len(set(groups[test_index])), "test_labeled_fraud": int(y_test.sum()),
        "metrics": evaluations, "standardized_logistic_coefficients": weights,
        "limits": "Results measure generator patterns and do not estimate real fraud performance.",
    }
    if explain:
        import shap

        scaler = model.named_steps["standardscaler"]
        background = scaler.transform(x[train_index][:200])
        shap_rows = shap.LinearExplainer(classifier, background)(scaler.transform(x_test))
        report["mean_absolute_shap"] = {
            name: float(value) for name, value in zip(FEATURE_NAMES, np.abs(shap_rows.values).mean(axis=0))
        }
    artifact = {
        "feature_version": FEATURE_VERSION, "isolation_forest": forest,
        "classifier": model, "classifier_cutoff": cutoff, "seed": seed,
    }
    return artifact, report


def _track(
    report: dict[str, Any], artifact_path: Path, report_path: Path, uri: str,
    classifier: Any, register_as: str | None,
) -> None:
    import mlflow

    mlflow.set_tracking_uri(uri)
    mlflow.set_experiment("custodian-synthetic-fraud")
    with mlflow.start_run() as run:
        mlflow.log_params({key: report[key] for key in ("seed", "feature_version", "train_rows", "test_rows")})
        for model, metrics_report in report["metrics"].items():
            mlflow.log_metrics({
                f"{model}_{metric}": value for metric, value in metrics_report.items()
                if isinstance(value, (float, int))
            })
        mlflow.log_artifact(str(artifact_path), artifact_path="models")
        mlflow.log_artifact(str(report_path), artifact_path="evaluation")
        if register_as:
            import mlflow.sklearn

            info = mlflow.sklearn.log_model(
                classifier,
                name="synthetic-fraud-logistic",
                registered_model_name=register_as,
                input_example=np.zeros((1, len(FEATURE_NAMES))),
            )
            print(f"Registered synthetic classifier {register_as} as {info.model_uri}.")
        print(f"Tracked experiment run {run.info.run_id}.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", type=Path, default=Path("data/fraud-model.joblib"))
    parser.add_argument("--tracking-uri", help="Optional MLflow tracking URI.")
    parser.add_argument("--register-as", help="Register the classifier under this MLflow model name.")
    parser.add_argument("--shap", action="store_true", help="Measure SHAP feature effects.")
    args = parser.parse_args()
    if args.register_as and not args.tracking_uri:
        parser.error("--register-as requires an MLflow tracking URI with registry support.")
    model, report = train(args.size, args.seed, args.shap)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, args.output)
    report_path = args.output.with_suffix(".json")
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if args.tracking_uri:
        _track(report, args.output, report_path, args.tracking_uri, model["classifier"], args.register_as)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
