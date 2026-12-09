# PikVaidya AI — Market Data Integration Guide

## Reference Benchmarks vs. Live Mandi Feeds (`GET /api/v1/regions/market-prices`)
- **Current Status:** `live_mandi_api_connected: False` (`static_reference_pending_api_key`).
- Returns `data_type: "reference_estimate_not_live_mandi"` using documented MSP / APMC seasonal benchmarks for `sugarcane`, `tomato`, `onion`, and `soybean`, with an explicit disclaimer that actual daily mandi prices vary and profits are never guaranteed.
- Live Agmarknet / e-NAM API integration is pending official API credentials.
