"""
app/services/activity_logger.py
-------------------------------
Reusable, sanitized platform activity logging service writing real events
to `db.admin_activity_logs`.

Security guarantees:
  - Strips sensitive keys (`password`, `hashed_password`, `token`, `secret`, `api_key`, `authorization`).
  - Never raises to callers — logging failures are non-fatal.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from motor.motor_asyncio import AsyncIOMotorDatabase

logger = logging.getLogger(__name__)

_REDACTED_KEYS = {
    "password",
    "hashed_password",
    "plain_password",
    "token",
    "access_token",
    "refresh_token",
    "jwt",
    "secret",
    "api_key",
    "authorization",
    "cookie",
}


def sanitize_metadata(meta: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not isinstance(meta, dict):
        return {}
    clean: Dict[str, Any] = {}
    for k, v in meta.items():
        lk = str(k or "").lower()
        if any(bad in lk for bad in _REDACTED_KEYS):
            continue
        if isinstance(v, dict):
            clean[k] = sanitize_metadata(v)
        elif isinstance(v, (str, int, float, bool)) or v is None:
            clean[k] = v[:240] if isinstance(v, str) else v
        elif isinstance(v, list):
            clean[k] = [str(x)[:100] for x in v[:20]]
        else:
            clean[k] = str(v)[:160]
    return clean


async def log_activity(
    db: Optional[AsyncIOMotorDatabase],
    *,
    action: str,
    module: str,
    description: str,
    status: str = "success",
    user: Optional[dict] = None,
    user_id: str = "",
    user_name: str = "",
    user_email: str = "",
    user_role: str = "",
    target_type: str = "",
    target_id: str = "",
    ip_address: str = "",
    metadata: Optional[Dict[str, Any]] = None,
) -> None:
    """Persist a single sanitized activity record to MongoDB `db.admin_activity_logs`."""
    if db is None:
        return
    col = getattr(db, "admin_activity_logs", None)
    if col is None:
        return

    if user:
        user_id = user_id or str(user.get("_id") or "")
        user_name = user_name or str(user.get("full_name") or user.get("username") or user.get("email") or "User")
        user_email = user_email or str(user.get("email") or "")
        user_role = user_role or str(user.get("role") or "student")

    doc = {
        "action": str(action or "event").strip(),
        "module": str(module or "system").strip().lower(),
        "description": str(description or "").strip()[:400],
        "status": "failed" if str(status or "").lower() in ("failed", "error", "denied") else "success",
        "user_id": str(user_id or ""),
        "user_name": str(user_name or "System"),
        "user_email": str(user_email or ""),
        "user_role": str(user_role or "system").lower(),
        "target_type": str(target_type or ""),
        "target_id": str(target_id or ""),
        "ip_address": str(ip_address or ""),
        "metadata": sanitize_metadata(metadata),
        "created_at": datetime.now(timezone.utc),
    }

    try:
        await col.insert_one(doc)
    except Exception as exc:
        logger.debug("Activity log insert skipped (non-fatal): %s", exc)
