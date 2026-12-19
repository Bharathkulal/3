"""
app/services/admin_settings_service.py
--------------------------------------
Centralized Settings & Configuration service for Stage 4 (`/admin/settings`).

Persists real configuration to `db.admin_settings`, keeps immutable change history
in `db.admin_settings_history`, updates live `ai_gateway` settings, and provides
lightweight helpers consumed directly by `auth.py` and other platform endpoints.
"""
from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.config import settings as app_settings
from app.schemas.admin_system import (
    AdminSettingsResponse,
    AdminSettingsUpdatePayload,
    AIConfigSection,
    GeneralConfigSection,
    NotificationConfigSection,
    SecurityPolicySection,
    SettingsHistoryItem,
    SettingsHistoryResponse,
    StorageInfoSection,
    PlatformConfigSection,
)
from app.services.activity_logger import log_activity
from app.services.admin_ai_service import load_ai_gateway_config, update_ai_gateway_config
from app.services.admin_dashboard_service import _count_docs, _find_all, _iso_str, _utc_now
from app.services.ai_service import ai_gateway
from app.services.storage_service import is_cloudinary_configured

logger = logging.getLogger(__name__)

_SETTINGS_KEY = "global_platform_settings"


def _default_settings_dict() -> Dict[str, Any]:
    return {
        "general": GeneralConfigSection().model_dump(),
        "platform": PlatformConfigSection().model_dump(),
        "notifications": NotificationConfigSection().model_dump(),
        "security": SecurityPolicySection(
            min_password_length=8,
            token_expire_minutes=int(getattr(app_settings, "ACCESS_TOKEN_EXPIRE_MINUTES", 1440) or 1440),
        ).model_dump(),
        "ai_flags": {
            "ai_features_enabled": True,
            "resume_parsing_enabled": True,
        },
    }


async def load_effective_settings_dict(db: Optional[AsyncIOMotorDatabase]) -> Dict[str, Any]:
    """Return merged defaults + persisted MongoDB settings (fast, safe fallback)."""
    defaults = _default_settings_dict()
    if db is None:
        return defaults
    col = getattr(db, "admin_settings", None)
    if col is None:
        return defaults
    try:
        doc = await col.find_one({"key": _SETTINGS_KEY})
    except Exception:
        return defaults
    if not doc:
        return defaults
    for sec in ("general", "platform", "notifications", "security", "ai_flags"):
        if isinstance(doc.get(sec), dict):
            defaults[sec] = {**defaults[sec], **doc[sec]}
    defaults["_meta"] = {
        "updated_at": _iso_str(doc.get("updated_at")) or None,
        "updated_by": str(doc.get("updated_by") or "") or None,
    }
    return defaults


def validate_password_against_policy(password: str, security_cfg: Dict[str, Any]) -> Optional[str]:
    """Return error message if password violates active security policy, else None."""
    min_len = int(security_cfg.get("min_password_length") or 8)
    if len(password or "") < min_len:
        return f"Password must be at least {min_len} characters long."
    if security_cfg.get("require_uppercase") and not re.search(r"[A-Z]", password or ""):
        return "Password must include at least one uppercase letter."
    if security_cfg.get("require_number") and not re.search(r"\d", password or ""):
        return "Password must include at least one number."
    return None


async def get_admin_settings_view(db: AsyncIOMotorDatabase) -> AdminSettingsResponse:
    raw = await load_effective_settings_dict(db)
    ai_cfg = await load_ai_gateway_config(db)
    configured_provs = ai_gateway.get_configured_providers()
    prov_avail = {p["id"]: bool(p["configured"]) for p in configured_provs}
    rt_stats = ai_gateway.get_runtime_stats()

    any_configured = any(prov_avail.values())
    if not any_configured:
        gw_status = "unavailable"
    elif rt_stats.get("total_requests", 0) == 0:
        gw_status = "unknown"
    elif rt_stats.get("successful_requests", 0) == 0 and rt_stats.get("failed_requests", 0) > 0:
        gw_status = "unavailable"
    elif rt_stats.get("failed_requests", 0) > 0:
        gw_status = "degraded"
    else:
        gw_status = "operational"

    res_count = await _count_docs(getattr(db, "resumes", None))
    gen_count = await _count_docs(getattr(db, "generated_documents", None))
    cloud_ok = is_cloudinary_configured()

    platform_sec = PlatformConfigSection(**raw["platform"])
    meta = raw.get("_meta") or {}

    return AdminSettingsResponse(
        general=GeneralConfigSection(**raw["general"]),
        platform=platform_sec,
        ai=AIConfigSection(
            ai_features_enabled=bool(raw["ai_flags"].get("ai_features_enabled", True)),
            resume_parsing_enabled=bool(raw["ai_flags"].get("resume_parsing_enabled", True)),
            provider_order=ai_cfg.provider_order,
            enabled_providers=ai_cfg.enabled_providers,
            timeout_seconds=ai_cfg.timeout_seconds,
            rate_limit_per_min=ai_cfg.rate_limit_per_min,
            current_provider=rt_stats.get("last_provider"),
            gateway_status=gw_status,
            provider_availability=prov_avail,
        ),
        notifications=NotificationConfigSection(**raw["notifications"]),
        storage=StorageInfoSection(
            cloudinary_status="configured" if cloud_ok else "unavailable",
            cloudinary_configured=cloud_ok,
            resume_records_count=res_count,
            generated_documents_count=gen_count,
            max_upload_mb=platform_sec.max_resume_upload_mb,
            allowed_formats=platform_sec.allowed_resume_formats,
        ),
        security=SecurityPolicySection(**raw["security"]),
        updated_at=meta.get("updated_at"),
        updated_by=meta.get("updated_by"),
    )


async def update_admin_settings(
    db: AsyncIOMotorDatabase,
    payload: AdminSettingsUpdatePayload,
    actor: dict,
) -> AdminSettingsResponse:
    raw = await load_effective_settings_dict(db)
    sections_changed: List[str] = []
    now = _utc_now()
    actor_name = str(actor.get("full_name") or actor.get("email") or "Admin")
    actor_email = str(actor.get("email") or "")

    doc_to_save: Dict[str, Any] = {
        "key": _SETTINGS_KEY,
        "general": dict(raw["general"]),
        "platform": dict(raw["platform"]),
        "notifications": dict(raw["notifications"]),
        "security": dict(raw["security"]),
        "ai_flags": dict(raw["ai_flags"]),
        "updated_at": now,
        "updated_by": actor_name,
    }

    if payload.general is not None:
        doc_to_save["general"] = payload.general.model_dump()
        sections_changed.append("general")

    if payload.platform is not None:
        cleaned_fmts = [f.strip().lower() for f in payload.platform.allowed_resume_formats if f.strip().lower() in ("pdf", "docx", "doc")]
        pdata = payload.platform.model_dump()
        pdata["allowed_resume_formats"] = cleaned_fmts or ["pdf", "docx"]
        doc_to_save["platform"] = pdata
        sections_changed.append("platform")

    if payload.notifications is not None:
        doc_to_save["notifications"] = payload.notifications.model_dump()
        sections_changed.append("notifications")

    if payload.security is not None:
        doc_to_save["security"] = payload.security.model_dump()
        sections_changed.append("security")

    if payload.ai is not None:
        ai_in = payload.ai
        if "ai_features_enabled" in ai_in:
            doc_to_save["ai_flags"]["ai_features_enabled"] = bool(ai_in["ai_features_enabled"])
        if "resume_parsing_enabled" in ai_in:
            doc_to_save["ai_flags"]["resume_parsing_enabled"] = bool(ai_in["resume_parsing_enabled"])
        from app.schemas.admin_intelligence import AIGatewayConfigPayload

        gw_payload = AIGatewayConfigPayload(
            provider_order=ai_in.get("provider_order"),
            enabled_providers=ai_in.get("enabled_providers"),
            timeout_seconds=ai_in.get("timeout_seconds"),
            rate_limit_per_min=ai_in.get("rate_limit_per_min"),
        )
        await update_ai_gateway_config(db, gw_payload, actor)
        sections_changed.append("ai")

    col = getattr(db, "admin_settings", None)
    if col is not None and sections_changed:
        existing = await col.find_one({"key": _SETTINGS_KEY})
        if existing:
            await col.update_one({"key": _SETTINGS_KEY}, {"$set": doc_to_save})
        else:
            doc_to_save["created_at"] = now
            await col.insert_one(doc_to_save)

    if sections_changed:
        hist_col = getattr(db, "admin_settings_history", None)
        if hist_col is not None:
            await hist_col.insert_one({
                "updated_by": actor_name,
                "updated_by_email": actor_email,
                "sections_changed": sections_changed,
                "change_note": payload.change_note.strip(),
                "created_at": now,
            })

        await log_activity(
            db,
            action="settings_updated",
            module="settings",
            description=f"Updated platform settings: {', '.join(sections_changed)}." + (f" ({payload.change_note.strip()})" if payload.change_note.strip() else ""),
            status="success",
            user=actor,
            target_type="settings",
            target_id=_SETTINGS_KEY,
            metadata={"sections": sections_changed},
        )

    return await get_admin_settings_view(db)


async def get_admin_settings_history(db: AsyncIOMotorDatabase, limit: int = 30) -> SettingsHistoryResponse:
    rows = await _find_all(getattr(db, "admin_settings_history", None))
    parsed: List[Tuple[str, SettingsHistoryItem]] = []
    for r in rows:
        ts = _iso_str(r.get("created_at"))
        parsed.append((
            ts,
            SettingsHistoryItem(
                id=str(r.get("_id") or f"hist-{ts}"),
                updated_by=str(r.get("updated_by") or "Admin"),
                updated_by_email=str(r.get("updated_by_email") or ""),
                sections_changed=[str(s) for s in (r.get("sections_changed") or [])],
                change_note=str(r.get("change_note") or ""),
                timestamp=ts,
            ),
        ))
    parsed.sort(key=lambda x: x[0], reverse=True)
    items = [item for _, item in parsed[: max(1, min(limit, 100))]]
    return SettingsHistoryResponse(items=items, total=len(parsed))
