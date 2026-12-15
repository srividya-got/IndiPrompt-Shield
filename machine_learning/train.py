
import pandas as pd
import joblib

from pathlib import Path
from sklearn.pipeline import Pipeline
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "datasets"
ML = ROOT / "machine_learning"

public = pd.read_csv(DATA / "public_train.csv")
regional = pd.read_csv(DATA / "regional_train.csv")

train = pd.concat([public, regional], ignore_index=True)
train = train.dropna(subset=["text", "label"])
train = train.drop_duplicates(subset=["text"])

def create_model():
    return Pipeline([
        ("tfidf", TfidfVectorizer(
            analyzer="char",
            ngram_range=(2, 5),
            max_features=30000
        )),
        ("classifier", LogisticRegression(
            max_iter=1000,
            class_weight="balanced"
        ))
    ])

print("Training baseline model...")
baseline = create_model()
baseline.fit(public["text"], public["label"].astype(int))

print("Training multilingual model...")
model = create_model()
model.fit(train["text"], train["label"].astype(int))

joblib.dump(baseline, ML / "baseline.joblib")
joblib.dump(model, ML / "model.joblib")

print("Training records:", len(train))
print("Both models trained successfully!")
