# PikVaidya AI — Security Test Report

**Date:** 2026-12-30

## Security Checks Executed

| Check | Endpoint / Component | Observed Result | Status |
|---|---|---|---|
| Unauthenticated Thread Access | `GET /api/v1/assistant/threads` (no token) | HTTP `401` | PASS |
| Cross-User Data Isolation | `GET /api/v1/assistant/threads/{sid}` (other user token) | HTTP `403` | PASS |
| SQL Injection on Login | `POST /api/v1/auth/login` (`' OR 1=1 --`) | HTTP `401` | PASS |
| Outbound Search PII Redaction | `LiveAgriculturalWebResearcher.sanitize_outbound_query` | Strips email, phone, token/password patterns | PASS |
| Web Snippet Prompt-Injection Filter | `LiveAgriculturalWebResearcher.sanitize_web_text` | Strips `<script>` & injection directives | PASS |
| Untrusted Source Blocking | `AgriculturalFactChecker` & `LiveAgriculturalWebResearcher` | Blocks `blogspot`, `wordpress`, `whatsapp`, social domains | PASS |
| Secret Hygiene | `.env`, `document_register.json` | Excluded from Git staging and commits | PASS |
| Backend RBAC & File Upload Validation | `backend/tests/` (`test_security*.py`, `test_ai_trust_and_monitoring.py`) | Passed in full 500-test pytest run | PASS |
