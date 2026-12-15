from datasets import load_dataset
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "datasets"

DATA_DIR.mkdir(exist_ok=True)

dataset = load_dataset("deepset/prompt-injections")

train = dataset["train"].to_pandas()
test = dataset["test"].to_pandas()

train.to_csv(DATA_DIR / "public_train.csv", index=False)
test.to_csv(DATA_DIR / "public_test.csv", index=False)

print("Dataset downloaded successfully!")
print("Training records:", len(train))
print("Testing records:", len(test))