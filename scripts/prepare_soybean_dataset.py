#!/usr/bin/env python3
"""
PikVaidya AI — Soybean Dataset Acquisition, Deduplication & Stratified Split
===========================================================================
Source: Project-AgML/soybean_leaf_disease_classification_brazil (HuggingFace)
License: CC-BY-4.0
Classes:
  0 -> Caterpillar (Soybean_Caterpillar_Damage)
  1 -> Diabrotica_speciosa (Soybean_Beetle_Damage)
  2 -> Healthy (Soybean_Healthy)
"""

import csv
import hashlib
import io
import json
import random
import urllib.request
from pathlib import Path

import pyarrow.parquet as pq
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw" / "soybean"
PROC_DIR = PROJECT_ROOT / "datasets" / "processed" / "soybean"

PARQUET_URLS = [
    ("train-00000-of-00002.parquet", "https://huggingface.co/datasets/Project-AgML/soybean_leaf_disease_classification_brazil/resolve/main/data/train-00000-of-00002.parquet"),
    ("train-00001-of-00002.parquet", "https://huggingface.co/datasets/Project-AgML/soybean_leaf_disease_classification_brazil/resolve/main/data/train-00001-of-00002.parquet"),
]

LABEL_NAMES = {
    0: "Caterpillar",
    1: "Diabrotica_speciosa",
    2: "Healthy",
}


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    PROC_DIR.mkdir(parents=True, exist_ok=True)

    seen_md5 = set()
    records = []
    dupes = 0
    corrupted = 0
    total_raw = 0

    for fname, url in PARQUET_URLS:
        local_pq = RAW_DIR / fname
        if not local_pq.exists() or local_pq.stat().st_size < 10_000_000:
            print(f"Downloading {fname} ...", flush=True)
            req = urllib.request.Request(url, headers={"User-Agent": "PikVaidya-AI/1.0"})
            with urllib.request.urlopen(req, timeout=180) as resp, open(local_pq, "wb") as out:
                while True:
                    chunk = resp.read(1024 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
            print(f"Downloaded {fname}: {local_pq.stat().st_size / (1024*1024):.1f} MB", flush=True)

        table = pq.read_table(local_pq)
        images_col = table["image"].to_pylist()
        labels_col = table["label"].to_pylist()

        for img_dict, lbl in zip(images_col, labels_col):
            total_raw += 1
            cls_name = LABEL_NAMES.get(int(lbl), f"Class_{lbl}")
            cls_dir = RAW_DIR / cls_name
            cls_dir.mkdir(parents=True, exist_ok=True)

            raw_bytes = img_dict.get("bytes") if isinstance(img_dict, dict) else None
            if not raw_bytes:
                corrupted += 1
                continue

            digest = hashlib.md5(raw_bytes).hexdigest()
            if digest in seen_md5:
                dupes += 1
                continue

            try:
                with Image.open(io.BytesIO(raw_bytes)) as im:
                    im.verify()
                with Image.open(io.BytesIO(raw_bytes)) as im:
                    rgb = im.convert("RGB")
                    out_file = cls_dir / f"soy_{len(records):05d}.jpg"
                    rgb.save(out_file, format="JPEG", quality=92)
            except Exception:
                corrupted += 1
                continue

            seen_md5.add(digest)
            records.append({
                "image_path": str(out_file.relative_to(PROJECT_ROOT)).replace("\\", "/"),
                "class_name": cls_name,
                "label_idx": int(lbl),
                "is_field_image": 1,
            })

    # Stratified split 70 / 15 / 15
    rng = random.Random(42)
    by_class = {}
    for r in records:
        by_class.setdefault(r["class_name"], []).append(r)

    train_rows, val_rows, test_rows = [], [], []
    class_counts = {}
    for cls_name, items in sorted(by_class.items()):
        rng.shuffle(items)
        n = len(items)
        class_counts[cls_name] = n
        n_train = int(0.70 * n)
        n_val = int(0.15 * n)
        train_rows.extend(items[:n_train])
        val_rows.extend(items[n_train:n_train + n_val])
        test_rows.extend(items[n_train + n_val:])

    for split_name, rows in [("train", train_rows), ("val", val_rows), ("test", test_rows)]:
        with open(PROC_DIR / f"{split_name}_manifest.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["image_path", "class_name", "label_idx", "is_field_image"])
            writer.writeheader()
            writer.writerows(rows)

    mapping = {
        "class_to_idx": {v: k for k, v in LABEL_NAMES.items()},
        "idx_to_class": {str(k): v for k, v in LABEL_NAMES.items()},
    }
    (PROC_DIR / "class_mapping.json").write_text(json.dumps(mapping, indent=2), encoding="utf-8")

    provenance = {
        "dataset": "Project-AgML/soybean_leaf_disease_classification_brazil",
        "source_url": "https://huggingface.co/datasets/Project-AgML/soybean_leaf_disease_classification_brazil",
        "license": "cc-by-4.0",
        "collection_location": "Brazil (in-field soybean leaves)",
        "total_raw": total_raw,
        "unique_valid": len(records),
        "md5_duplicates_removed": dupes,
        "corrupted_removed": corrupted,
        "class_counts": class_counts,
        "splits": {"train": len(train_rows), "val": len(val_rows), "test": len(test_rows)},
        "known_limitations": "Covers Caterpillar, Diabrotica speciosa, and Healthy field leaves; fungal foliar diseases (Rust/Frogeye/Bacterial Blight) require additional multi-region datasets.",
    }
    (RAW_DIR / "dataset_provenance.json").write_text(json.dumps(provenance, indent=2), encoding="utf-8")
    print("SOYBEAN DATASET PREPARED:", json.dumps(provenance, indent=2), flush=True)


if __name__ == "__main__":
    main()
