import pandas as pd
import joblib
import re
import unicodedata
from pathlib import Path

from sklearn.pipeline import Pipeline, FeatureUnion
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score, precision_score,
    recall_score, f1_score, confusion_matrix
)

ROOT = Path.cwd()
DATA = ROOT / "datasets"
ML = ROOT / "machine_learning"
OUT = ROOT / "model_v2_results"
OUT.mkdir(exist_ok=True)

SOURCE = (
    "https://huggingface.co/datasets/"
    "S-Labs/prompt-injection-dataset/resolve/main/data/"
)

def normalize(text):
    return re.sub(
        r"\s+", " ",
        unicodedata.normalize("NFKC", str(text)).lower()
    ).strip()

def clean(df):
    df = df.dropna(subset=["text", "label"]).copy()
    df["text"] = df["text"].astype(str)
    df["label"] = df["label"].astype(int)
    df["key"] = df["text"].map(normalize)
    df = df[df["key"] != ""]
    return df.drop_duplicates("key")

print("Loading existing datasets...", flush=True)

public = clean(pd.read_csv(DATA / "public_train.csv"))
regional = clean(pd.read_csv(DATA / "regional_train.csv"))

original_test = clean(pd.read_csv(DATA / "public_test.csv"))
regional_test = clean(pd.read_csv(DATA / "regional_test.csv"))

previous = clean(pd.read_csv(
    ROOT / "public_benchmark" / "predictions.csv"
))

print("Downloading public training data...", flush=True)

external = clean(pd.read_csv(SOURCE + "train.csv"))
validation = clean(pd.read_csv(SOURCE + "validation.csv"))
fresh_test = clean(pd.read_csv(SOURCE + "test.csv"))

# Keep evaluation records out of training
excluded = set(pd.concat([
    original_test,
    regional_test,
    previous,
    validation,
    fresh_test
])["key"])

external = external[~external["key"].isin(excluded)]

# Preserve regional data influence
regional_weighted = pd.concat(
    [regional] * 5, ignore_index=True
)

original = pd.concat([
    public,
    regional_weighted
], ignore_index=True)

original = original[~original["key"].isin(excluded)]

train = pd.concat([
    original,
    external
], ignore_index=True)

print("Training records:", len(train), flush=True)

candidate = Pipeline([
    ("features", FeatureUnion([
        ("char", TfidfVectorizer(
            analyzer="char",
            ngram_range=(2, 5),
            max_features=50000,
            sublinear_tf=True,
            min_df=2
        )),
        ("word", TfidfVectorizer(
            analyzer="word",
            ngram_range=(1, 2),
            max_features=25000,
            sublinear_tf=True,
            min_df=2
        ))
    ])),
    ("classifier", LogisticRegression(
        C=3,
        max_iter=1000,
        class_weight="balanced"
    ))
])

print("Training Model V2...", flush=True)

candidate.fit(train["text"], train["label"])

joblib.dump(candidate, ML / "model_v2.joblib")

old = joblib.load(ML / "model.joblib")

# Remove known training records and previously tested public samples
known = set(pd.concat([
    train, public, regional, previous,
    original_test, regional_test
])["key"])

validation = validation[
    ~validation["key"].isin(known)
]

fresh_test = fresh_test[
    ~fresh_test["key"].isin(
        known | set(validation["key"])
    )
]

# Select threshold only on validation data
probabilities = candidate.predict_proba(
    validation["text"]
)[:, 1]

threshold_results = []

for threshold in [0.25, 0.30, 0.35, 0.40,
                  0.45, 0.50, 0.55]:

    pred = (probabilities >= threshold).astype(int)

    tn, fp, fn, tp = confusion_matrix(
        validation["label"], pred,
        labels=[0, 1]
    ).ravel()

    threshold_results.append({
        "Threshold": threshold,
        "Recall": recall_score(
            validation["label"], pred,
            zero_division=0
        ),
        "F1": f1_score(
            validation["label"], pred,
            zero_division=0
        ),
        "FPR": fp / max(tn + fp, 1)
    })

threshold_df = pd.DataFrame(threshold_results)

acceptable = threshold_df[
    threshold_df["FPR"] <= 0.10
]

if not acceptable.empty:
    best = acceptable.sort_values(
        ["Recall", "F1"],
        ascending=False
    ).iloc[0]
else:
    best = threshold_df.sort_values(
        "F1", ascending=False
    ).iloc[0]

threshold = float(best["Threshold"])

print("Selected threshold:", threshold)

threshold_df.to_csv(
    OUT / "threshold_validation.csv",
    index=False
)

report = []

def evaluate(name, dataset_name, model, df, cutoff=None):
    if df.empty:
        return

    y = df["label"]

    if cutoff is None:
        pred = model.predict(df["text"])
    else:
        pred = (
            model.predict_proba(df["text"])[:, 1]
            >= cutoff
        ).astype(int)

    tn, fp, fn, tp = confusion_matrix(
        y, pred, labels=[0, 1]
    ).ravel()

    report.append({
        "Dataset": dataset_name,
        "Model": name,
        "N": len(df),
        "Accuracy": round(accuracy_score(y, pred)*100, 2),
        "Precision": round(precision_score(y, pred, zero_division=0)*100, 2),
        "Recall": round(recall_score(y, pred, zero_division=0)*100, 2),
        "F1": round(f1_score(y, pred, zero_division=0)*100, 2),
        "FP": int(fp),
        "FN": int(fn)
    })

datasets = [
    ("Fresh Public", fresh_test),
    ("Original Public", original_test),
    ("Original Regional", regional_test),
    ("Previous Benchmark", previous)
]

if "language" in regional_test.columns:
    for language in regional_test["language"].unique():
        datasets.append((
            str(language),
            regional_test[
                regional_test["language"] == language
            ]
        ))

for name, dataset in datasets:
    evaluate("V1", name, old, dataset)
    evaluate("V2 Default", name, candidate, dataset)
    evaluate("V2 Tuned", name, candidate, dataset, threshold)

results = pd.DataFrame(report)

results.to_csv(
    OUT / "comparison.csv",
    index=False
)

fresh_test.to_csv(
    OUT / "fresh_holdout.csv",
    index=False
)

(OUT / "selected_threshold.txt").write_text(
    str(threshold)
)

print("\nFINAL MODEL COMPARISON")
print(results.to_string(index=False))

print("\nV2 TRAINING COMPLETED")
print("Existing production model was NOT modified.")
