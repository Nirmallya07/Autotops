"""Baseline training scaffold for AutoTops failure classification.

Requires a real, labelled metrics dataset at ml/data/metrics.csv.
This script intentionally does not generate synthetic training data.
"""
from pathlib import Path
import pandas as pd
import joblib
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "metrics.csv"
MODEL_DIR = ROOT / "model"
FEATURES = [
    "cpu_percent", "memory_percent", "error_rate",
    "latency_ms", "restart_count", "request_rate"
]
TARGET = "failure"

def main():
    if not DATA.exists():
        raise SystemExit(
            f"Dataset not found: {DATA}\n"
            "Collect and label real monitoring windows before training."
        )

    df = pd.read_csv(DATA)
    required = FEATURES + [TARGET]
    missing = [column for column in required if column not in df.columns]
    if missing:
        raise SystemExit(f"Missing required columns: {missing}")

    df = df[required].dropna()
    if len(df) < 20:
        raise SystemExit("At least 20 labelled rows are required for this baseline.")
    if df[TARGET].nunique() < 2:
        raise SystemExit("Dataset must contain both failure=0 and failure=1.")

    X = df[FEATURES]
    y = df[TARGET].astype(int)

    # Shuffle is disabled to reduce temporal leakage in ordered monitoring data.
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, shuffle=False
    )

    model = RandomForestClassifier(
        n_estimators=100, random_state=42, class_weight="balanced"
    )
    model.fit(X_train, y_train)

    predictions = model.predict(X_test)
    print("Confusion matrix:")
    print(confusion_matrix(y_test, predictions))
    print("Classification report:")
    print(classification_report(y_test, predictions, zero_division=0))

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    output = MODEL_DIR / "failure_model.joblib"
    joblib.dump({"model": model, "features": FEATURES}, output)
    print(f"Saved model to {output}")

if __name__ == "__main__":
    main()
