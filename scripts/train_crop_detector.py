import csv
import json
import random
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from PIL import Image
from torch.utils.data import DataLoader, Dataset, TensorDataset
from torchvision import models, transforms

random.seed(42)
torch.manual_seed(42)

CROPS = [
    (0, "sugarcane"),
    (1, "tomato"),
    (2, "onion"),
    (3, "soybean"),
]


def load_manifest_paths(crop_name: str, split: str, limit: int) -> list[str]:
    manifest = Path("datasets") / "processed" / crop_name / f"{split}_manifest.csv"
    paths: list[str] = []
    if manifest.exists():
        with open(manifest, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                p = Path(row["image_path"])
                if not p.is_absolute():
                    p = Path.cwd() / p
                if p.exists():
                    paths.append(str(p))
    if crop_name == "onion":
        onion_dir = Path("onion_dataset") / "processed" / split
        if onion_dir.exists():
            extra = [str(p) for p in onion_dir.rglob("*.jpg")] + [str(p) for p in onion_dir.rglob("*.jpeg")]
            random.shuffle(extra)
            if paths:
                half = limit // 2
                random.shuffle(paths)
                paths = paths[:half] + extra[: limit - half]
            else:
                paths = extra
    random.shuffle(paths)
    return paths[:limit]


train_items: list[tuple[str, int]] = []
test_items: list[tuple[str, int]] = []
for idx, crop_name in CROPS:
    tr = load_manifest_paths(crop_name, "train", 300)
    te = load_manifest_paths(crop_name, "test", 150)
    train_items.extend((p, idx) for p in tr)
    test_items.extend((p, idx) for p in te)
    print(f"Loaded {crop_name}: train={len(tr)}, test={len(te)}", flush=True)

print(f"Total train: {len(train_items)}, Total test: {len(test_items)}", flush=True)

transform = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
])


class LeafListDataset(Dataset):
    def __init__(self, items, transform):
        self.items = items
        self.transform = transform

    def __len__(self):
        return len(self.items)

    def __getitem__(self, idx):
        path, label = self.items[idx]
        try:
            img = Image.open(path).convert("RGB")
            return self.transform(img), label
        except Exception:
            return torch.zeros(3, 224, 224), label


train_loader = DataLoader(LeafListDataset(train_items, transform), batch_size=32, shuffle=False, num_workers=0)
test_loader = DataLoader(LeafListDataset(test_items, transform), batch_size=32, shuffle=False, num_workers=0)

mobilenet = models.mobilenet_v3_small(weights=models.MobileNet_V3_Small_Weights.DEFAULT)
mobilenet.eval()
feature_extractor = mobilenet.features
pool = nn.AdaptiveAvgPool2d(1)


def extract_all(loader, desc=""):
    print(f"Extracting {desc} features...", flush=True)
    feats, labels = [], []
    with torch.no_grad():
        for batch_x, batch_y in loader:
            f = pool(feature_extractor(batch_x)).squeeze(-1).squeeze(-1)
            feats.append(f)
            labels.append(batch_y)
    return torch.cat(feats, dim=0), torch.cat(labels, dim=0)


X_train, y_train = extract_all(train_loader, "train")
X_test, y_test = extract_all(test_loader, "test")

print("Training 4-class linear head in PyTorch...", flush=True)
linear = nn.Linear(576, len(CROPS))
opt = torch.optim.AdamW(linear.parameters(), lr=1e-2, weight_decay=1e-3)
loss_fn = nn.CrossEntropyLoss()
feat_loader = DataLoader(TensorDataset(X_train, y_train), batch_size=64, shuffle=True)

linear.train()
for epoch in range(60):
    for bx, by in feat_loader:
        opt.zero_grad()
        loss = loss_fn(linear(bx), by)
        loss.backward()
        opt.step()

linear.eval()
with torch.no_grad():
    test_logits = linear(X_test)
    test_preds = torch.argmax(test_logits, dim=1)

acc = float((test_preds == y_test).float().mean().item())
report = {}
for idx, crop_name in CROPS:
    mask = y_test == idx
    tp = int(((test_preds == idx) & mask).sum().item())
    fp = int(((test_preds == idx) & (~mask)).sum().item())
    fn = int(((test_preds != idx) & mask).sum().item())
    prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
    report[crop_name] = {"precision": round(prec, 4), "recall": round(rec, 4), "f1": round(f1, 4), "support": int(mask.sum().item())}

print(f"4-Crop Classifier Held-Out Test Accuracy: {acc*100:.2f}%", flush=True)
print(json.dumps(report, indent=2), flush=True)

out_dir = Path("models/crop_detector")
out_dir.mkdir(parents=True, exist_ok=True)

crop_model = nn.Sequential(
    feature_extractor,
    pool,
    nn.Flatten(),
    linear,
)
crop_model.eval()

class_mapping = {str(idx): crop_name for idx, crop_name in CROPS}
torch.save({
    "state_dict": crop_model.state_dict(),
    "class_mapping": class_mapping,
    "accuracy": acc,
    "report": report,
}, out_dir / "crop_detector.pth")

with open(out_dir / "detector_metrics.json", "w", encoding="utf-8") as f:
    json.dump({"test_accuracy": acc, "class_mapping": class_mapping, "classification_report": report}, f, indent=2)

print("Saved 4-crop PyTorch crop detector to models/crop_detector/crop_detector.pth", flush=True)
