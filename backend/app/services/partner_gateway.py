"""
PikVaidya AI — Modular Partner API & Webhook Gateway
===================================================
Provides HMAC-SHA256 webhook signature verification, resilient timeout/retry
wrapping, and partner connector status reporting so unavailable external
providers never break core farmer workflows.
"""

import hashlib
import hmac
import logging
from typing import Any, Dict
import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


class PartnerGatewayClient:
    """Resilient external partner connector with circuit-safe fallback."""

    def get_integration_status(self) -> Dict[str, Any]:
        return {
            "api_version": "v1",
            "providers": {
                "open_meteo_weather": {"connected": True, "mode": "live_public_api"},
                "imd_warnings": {
                    "connected": bool(getattr(settings, "IMD_API_KEY", None)),
                    "mode": "live_api" if getattr(settings, "IMD_API_KEY", None) else "local_threshold_fallback",
                },
                "agmarknet_enam_mandi": {"connected": False, "mode": "static_reference_pending_api_key"},
                "external_soil_pathology_labs": {"connected": False, "mode": "manual_document_upload_workflow"},
            },
        }

    def verify_webhook_signature(self, payload_bytes: bytes, signature_header: str, secret: str) -> bool:
        if not signature_header or not secret:
            return False
        expected = hmac.new(secret.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()
        provided = signature_header.replace("sha256=", "").strip()
        return hmac.compare_digest(expected, provided)

    async def safe_post_json(
        self,
        url: str,
        payload: Dict[str, Any],
        *,
        timeout_seconds: float = 4.0,
        retries: int = 1,
    ) -> Dict[str, Any]:
        last_err = None
        for _ in range(retries + 1):
            try:
                async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                    resp = await client.post(url, json=payload)
                    resp.raise_for_status()
                    return {"ok": True, "status_code": resp.status_code, "data": resp.json()}
            except Exception as err:
                last_err = str(err)
        logger.warning(f"Partner API request failed gracefully ({url}): {last_err}")
        return {"ok": False, "error": last_err, "fallback_applied": True}


partner_gateway = PartnerGatewayClient()
