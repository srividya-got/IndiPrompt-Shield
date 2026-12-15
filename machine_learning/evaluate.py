

import pandas as pd
import joblib
import json
from pathlib import Path
from sklearn.metrics import accuracy_score

ROOT = Path(__file__).resolve().parent.parent
ML = ROOT / "machine_learning"
DATA = ROOT / "datasets"

# Load trained models
baseline = joblib.load(ML / "baseline.joblib")
model = joblib.load(ML / "model.joblib")

# Load test datasets
public_path = DATA / "public_test.csv"

if not public_path.exists():
    public_path = DATA / "test.csv"

public = pd.read_csv(public_path)
regional = pd.read_csv(DATA / "regional_test.csv")

regional.columns = regional.columns.str.strip().str.lower()
regional["language"] = (
    regional["language"].astype(str).str.strip().str.lower()
)

telugu = regional[regional["language"] == "telugu"]
tenglish = regional[regional["language"] == "tenglish"]

metrics = {}

def evaluate(name, trained_model, dataset):
    if dataset.empty:
        raise ValueError(f"No test records found for {name}")

    predictions = trained_model.predict(
        dataset["text"].astype(str)
    )

    accuracy = round(
        accuracy_score(
            dataset["label"].astype(int),
            predictions
        ) * 100, 2
    )

    print(name)
    print("Accuracy:", accuracy, "%")

    metrics[name] = accuracy

evaluate("Public Test baseline", baseline, public)
evaluate("Public Test multilingual", model, public)

evaluate("Telugu baseline", baseline, telugu)
evaluate("Telugu multilingual", model, telugu)

evaluate("Tenglish baseline", baseline, tenglish)
evaluate("Tenglish multilingual", model, tenglish)

# Save evaluation results
with open(ML / "metrics.json", "w") as f:
    json.dump(metrics, f, indent=4)

print("Evaluation completed successfully!")
