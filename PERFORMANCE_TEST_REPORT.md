# PikVaidya AI — Performance Test Report

**Date:** 2026-12-30  
**Hardware / Runtime:** Windows CPU, Python 3.13.17, Vite 6.4.5

## 1. Measured API & Workflow Latency (`http://127.0.0.1:8000`)

| Operation | Measured Latency |
|---|---:|
| `GET /health` | `80.30 ms` |
| Marathi Agronomy Chat (`POST /api/v1/assistant/multimodal-chat`) | `1492.33 ms` |
| Tomato Image Diagnosis Chat (`POST /api/v1/assistant/multimodal-chat`) | `2765.78 ms` |

## 2. Measured AI Model Sizes & CPU Inference Latency

| Model | Classes | PyTorch / ONNX Size | CPU Inference Latency |
|---|---:|---:|---:|
| `crop_detector` (`crop_detector.pth`) | 4 (`sugarcane`, `tomato`, `onion`, `soybean`) | `3.67 MB` | `158.78 ms` |
| `sugarcane` | 5 | `11.58 MB` (ONNX) | `324.33 ms` |
| `tomato` | 10 | `11.86 MB` (ONNX) | `183.08 ms` |
| `onion` | 4 | `11.86 MB` (ONNX) | `160.08 ms` |
| `soybean` | 3 | `11.58 MB` (ONNX) | `156.45 ms` |

## 3. Frontend Production Build (`npm run build`)

- Build time: `10.94 s`
- `dist/assets/index-t_NYAQX4.css`: `46.62 kB` (`8.56 kB` gzip)
- `dist/assets/index-L2DXvRNG.js`: `777.94 kB` (`219.27 kB` gzip)
- `dist/assets/ort-wasm-simd-threaded.jsep-Dt5UNR3U.wasm`: `29,520.97 kB` (`6,983.99 kB` gzip)
- PWA precache: `23 entries` (`dist/sw.js` generated)
