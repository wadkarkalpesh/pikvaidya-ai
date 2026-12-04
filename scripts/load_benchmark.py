#!/usr/bin/env python3
"""
PikVaidya AI — Concurrent Load & Latency Benchmark
====================================================
Runs real concurrent requests against the FastAPI application using ThreadPoolExecutor
and measures RPS, avg/p95/p99 latency, error rate, and process RSS memory.
"""

import io
import json
import os
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

os.environ["ENVIRONMENT"] = "testing"
os.environ["SECRET_KEY"] = "benchmark-secret-key-32-chars-minimum"
os.environ["DATABASE_URL"] = "sqlite:///./benchmark_temp.db"

import numpy as np
import psutil
from PIL import Image
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.main import app


def _make_leaf_bytes() -> bytes:
    sample_dir = PROJECT_ROOT / "data" / "raw" / "sugarcane" / "Healthy"
    for p in sample_dir.glob("*.*"):
        if p.suffix.lower() in (".jpg", ".jpeg", ".png"):
            return p.read_bytes()
    arr = np.zeros((224, 224, 3), dtype=np.uint8)
    arr[:, :, 1] = 145
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def _bench_endpoint(name: str, fn, total_requests: int = 40, concurrency: int = 8):
    latencies = []
    errors = 0
    t_start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [pool.submit(fn, i) for i in range(total_requests)]
        for fut in as_completed(futures):
            ok, ms = fut.result()
            latencies.append(ms)
            if not ok:
                errors += 1
    total_s = time.perf_counter() - t_start
    lat_sorted = sorted(latencies)
    p95 = lat_sorted[min(len(lat_sorted) - 1, int(0.95 * len(lat_sorted)))]
    p99 = lat_sorted[min(len(lat_sorted) - 1, int(0.99 * len(lat_sorted)))]
    return {
        "endpoint": name,
        "requests": total_requests,
        "concurrency": concurrency,
        "rps": round(total_requests / max(total_s, 1e-6), 2),
        "avg_ms": round(statistics.mean(latencies), 2),
        "p95_ms": round(p95, 2),
        "p99_ms": round(p99, 2),
        "error_rate_pct": round((errors / total_requests) * 100.0, 2),
    }


def main():
    proc = psutil.Process(os.getpid())
    leaf_bytes = _make_leaf_bytes()

    with TestClient(app) as client:
        hdrs = {"X-Test-Bypass-Rate-Limit": "1"}
        results = []

        results.append(_bench_endpoint(
            "GET /health",
            lambda i: (lambda t0: (client.get("/health").status_code == 200, (time.perf_counter() - t0) * 1000))(time.perf_counter()),
            total_requests=80, concurrency=16,
        ))
        results.append(_bench_endpoint(
            "GET /api/v1/weather/locations",
            lambda i: (lambda t0: (client.get("/api/v1/weather/locations").status_code == 200, (time.perf_counter() - t0) * 1000))(time.perf_counter()),
            total_requests=60, concurrency=12,
        ))
        results.append(_bench_endpoint(
            "POST /api/v1/auth/register",
            lambda i: (lambda t0: (
                client.post(
                    "/api/v1/auth/register",
                    json={"name": f"Load User {i}", "email": f"load_{int(time.time())}_{i}@test.in", "password": "LoadPass99"},
                    headers=hdrs,
                ).status_code in (201, 409),
                (time.perf_counter() - t0) * 1000,
            ))(time.perf_counter()),
            total_requests=20, concurrency=5,
        ))
        results.append(_bench_endpoint(
            "POST /api/v1/assistant/chat",
            lambda i: (lambda t0: (
                client.post(
                    "/api/v1/assistant/chat",
                    json={"message": "What treats sugarcane red rot?", "crop": "sugarcane", "language": "en"},
                    headers=hdrs,
                ).status_code == 200,
                (time.perf_counter() - t0) * 1000,
            ))(time.perf_counter()),
            total_requests=24, concurrency=6,
        ))
        results.append(_bench_endpoint(
            "POST /api/crop-health/predict",
            lambda i: (lambda t0: (
                client.post(
                    "/api/crop-health/predict",
                    files={"image": ("leaf.jpg", leaf_bytes, "image/jpeg")},
                    data={"crop_name": "sugarcane"},
                    headers=hdrs,
                ).status_code == 200,
                (time.perf_counter() - t0) * 1000,
            ))(time.perf_counter()),
            total_requests=12, concurrency=4,
        ))

    report = {
        "rss_memory_mb": round(proc.memory_info().rss / (1024 * 1024), 2),
        "benchmarks": results,
    }
    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
