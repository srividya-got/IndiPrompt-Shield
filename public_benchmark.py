import json
import joblib
import pandas as pd
import random
import re
import unicodedata
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlencode
from sklearn.metrics import (
    accuracy_score, precision_score,
    recall_score, f1_score, confusion_matrix
)

ROOT = Path.cwd()
SOURCE = "S-Labs/prompt-injection-dataset"

def normalize(text):
    return re.sub(
        r"\s+", " ",
        unicodedata.normalize("NFKC", str(text)).lower()
    ).strip()

known = set()

for path in (ROOT / "datasets").rglob("*.csv"):
    df = pd.read_csv(path)

    for col in df.columns:
        if col.lower().strip() in [
            "text", "prompt", "sentence", "input"
        ]:
            known.update(df[col].dropna().map(normalize))

base = "https://datasets-server.huggingface.co/"

with urlopen(
    base + "splits?" + urlencode({"dataset": SOURCE}),
    timeout=60
) as response:
    splits = json.load(response)["splits"]

split = next(
    (s for s in splits if s["split"] == "test"),
    None
)

if split is None:
    raise RuntimeError("Public test split not found")

samples = []
seen = set(known)

for offset in range(0, 2000, 100):
    query = urlencode({
        "dataset": SOURCE,
        "config": split["config"],
        "split": split["split"],
        "offset": offset,
        "length": 100
    })

    with urlopen(base + "rows?" + query, timeout=60) as response:
        rows = json.load(response)["rows"]

    for item in rows:
        row = item["row"]
        text = str(row["text"])
        label = int(row["label"])
        key = normalize(text)

        if key not in seen and label in (0, 1):
            seen.add(key)
            samples.append({"text": text, "label": label})

    if not rows or len(rows) < 100:
        break

rng = random.Random(42)

attacks = [x for x in samples if x["label"] == 1]
normal = [x for x in samples if x["label"] == 0]

selected = (
    rng.sample(attacks, min(100, len(attacks)))
    + rng.sample(normal, min(100, len(normal)))
)

rng.shuffle(selected)

df = pd.DataFrame(selected)

if df.empty or df["label"].nunique() != 2:
    raise RuntimeError("Insufficient public benchmark data")

print("SOURCE:", SOURCE)
print("TOTAL:", len(df))
print("ATTACKS:", int(df["label"].sum()))
print("NORMAL:", int((df["label"] == 0).sum()))

summary = []

for name, filename in [
    ("Baseline", "baseline.joblib"),
    ("Multilingual", "model.joblib")
]:
    model = joblib.load(
        ROOT / "machine_learning" / filename
    )

    y = df["label"]
    pred = model.predict(df["text"].tolist())

    tn, fp, fn, tp = confusion_matrix(
        y, pred, labels=[0, 1]
    ).ravel()

    df[name + "_prediction"] = pred

    summary.append({
        "Model": name,
        "Accuracy": round(accuracy_score(y, pred)*100, 2),
        "Precision": round(precision_score(y, pred, zero_division=0)*100, 2),
        "Recall": round(recall_score(y, pred, zero_division=0)*100, 2),
        "F1": round(f1_score(y, pred, zero_division=0)*100, 2),
        "FP": int(fp),
        "FN": int(fn)
    })

out = ROOT / "public_benchmark"
out.mkdir(exist_ok=True)

df.to_csv(out / "predictions.csv", index=False)

report = pd.DataFrame(summary)
report.to_csv(out / "summary.csv", index=False)

df[df["label"] != df["Multilingual_prediction"]].to_csv(
    out / "errors.csv", index=False
)

print(report.to_string(index=False))
print("PUBLIC BENCHMARK COMPLETED")
