"""
PikVaidya AI — Centralized Logging & PII/Secret Redaction Filter
=================================================================
Ensures JWT bearer tokens, passwords, secret keys, API keys, and Indian
mobile numbers/emails are redacted from application and technical logs.
"""

import logging
import re
from typing import Pattern, Tuple

_REDACTION_PATTERNS: Tuple[Tuple[Pattern[str], str], ...] = (
    (re.compile(r"(Bearer\s+)[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+", re.IGNORECASE), r"\1[REDACTED_JWT]"),
    (re.compile(r"([\"']?(?:password|secret|secret_key|client_secret|mfa_secret|totp_code|mfa_challenge_token|token|refresh_token|id_token|access_token|code_verifier|api_key|x_lorawan_secret)[\"']?\s*[:=]\s*[\"']?)([^\"'\s,}]+)", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"([?&](?:code|id_token|access_token|refresh_token|state)=)([^&\s]+)", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"\b(?:\+91[\-\s]?)?[6-9]\d{9}\b"), "[REDACTED_MOBILE]"),
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
)


def redact_sensitive_text(text: str) -> str:
    """Applies regex redaction to a log string."""
    if not text:
        return text
    result = text
    for pattern, repl in _REDACTION_PATTERNS:
        result = pattern.sub(repl, result)
    return result


class PIIRedactionFilter(logging.Filter):
    """Logging filter that scrubs PII and credentials from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_sensitive_text(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    redact_sensitive_text(a) if isinstance(a, str) else a
                    for a in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: redact_sensitive_text(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


def configure_secure_logging(level: int = logging.INFO) -> None:
    """Attaches PIIRedactionFilter to the root logger handlers."""
    root_logger = logging.getLogger()
    if not root_logger.handlers:
        logging.basicConfig(
            level=level,
            format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        )
    redactor = PIIRedactionFilter()
    for handler in root_logger.handlers:
        if not any(isinstance(f, PIIRedactionFilter) for f in handler.filters):
            handler.addFilter(redactor)
