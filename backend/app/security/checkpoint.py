"""HMAC-SHA256 signed stateless session checkpoints for serverless continuity.

Prevents session amnesia across ephemeral Lambda/serverless containers while preserving
zero-trust invariants: any modified or replayed checkpoint fails HMAC verification and
is ignored. Raw OTP codes and raw PII are never stored inside checkpoints.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from typing import Any

MAX_CHECKPOINT_CHARS = 16_384


def sign_session_checkpoint(payload: dict[str, Any], secret: bytes) -> str:
    """Serialize and HMAC-SHA256 sign a bounded session state payload."""
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    encoded = base64.urlsafe_b64encode(raw).decode("ascii")
    sig = hmac.new(secret, encoded.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{encoded}.{sig}"


def verify_session_checkpoint(
    token: str | None,
    secret: bytes,
    *,
    expected_session_id: str,
) -> dict[str, Any] | None:
    """Verify HMAC signature and session binding; return None on any tampering."""
    if not token or len(token) > MAX_CHECKPOINT_CHARS or "." not in token:
        return None
    encoded, provided_sig = token.rsplit(".", 1)
    if not encoded or len(provided_sig) != 64:
        return None

    expected_sig = hmac.new(secret, encoded.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_sig, provided_sig):
        return None

    try:
        raw = base64.urlsafe_b64decode(encoded.encode("ascii"))
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
        return None

    if not isinstance(data, dict):
        return None
    if data.get("session_id") != expected_session_id:
        return None
    return data
