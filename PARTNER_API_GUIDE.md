# PikVaidya AI — Partner API & Webhook Guide

## Resilient Partner Gateway (`backend/app/services/partner_gateway.py`)
- **Integration Status:** `GET /api/v1/ecosystem/partners/status` reports live vs. fallback state for Open-Meteo (`connected: True`), IMD (`live_api` if `IMD_API_KEY` set else `local_threshold_fallback`), Agmarknet/e-NAM (`static_reference_pending_api_key`), and external labs (`manual_document_upload_workflow`).
- **HMAC-SHA256 Webhooks:** `POST /api/v1/ecosystem/partners/webhook` verifies `X-PikVaidya-Signature` using constant-time `hmac.compare_digest` (`401` on mismatch).
- **Outage Isolation:** `PartnerGatewayClient.safe_post_json()` wraps outbound calls with timeouts and retries, returning `{"ok": False, "fallback_applied": True}` on failure so unavailable external providers never break farmer workflows.
