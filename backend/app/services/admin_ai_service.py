"""
app/services/admin_ai_service.py
--------------------------------
Backend service for Stage 3 Module 6 – AI Management (`/admin/ai`).

Security rules:
  - Never expose API keys, bearer tokens, or raw prompts/responses.
  - All error strings pass through `sanitize_ai_error`.
  - Changes to gateway config persist to `db.admin_ai_config` and immediately
    update the live `ai_gateway` runtime configuration.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.schemas.admin_intelligence import (
    AIAnalyticsPoint,
    AIAnalyticsResponse,
    AIGatewayConfigPayload,
    AIGatewayConfigResponse,
    AIManagementOverviewResponse,
    AIProviderDetailItem,
    AIProviderDistributionItem,
    AIProviderProbeResponse,
    AIRequestLogItem,
    AIRequestLogsResponse,
)
from app.services.admin_dashboard_service import (
    _count_ai_conversation_assistant_messages,
    _day_buckets,
    _find_all,
    _iso_str,
    _month_buckets,
    _period_key,
    _range_to_months_or_days,
    _to_utc_dt,
    _utc_now,
)
from app.services.admin_users_service import _write_admin_audit
from app.services.ai_service import ai_gateway, sanitize_ai_error

_CONFIG_DOC_KEY = "global_ai_gateway_config"


async def load_ai_gateway_config(db: AsyncIOMotorDatabase) -> AIGatewayConfigResponse:
    col = getattr(db, "admin_ai_config", None)
    doc = await col.find_one({"key": _CONFIG_DOC_KEY}) if col is not None else None
    if doc:
        ai_gateway.set_runtime_config(doc)
        rt = ai_gateway.get_runtime_config()
        return AIGatewayConfigResponse(
            provider_order=rt["provider_order"],
            enabled_providers=rt["enabled_providers"],
            timeout_seconds=rt["timeout_seconds"],
            rate_limit_per_min=rt["rate_limit_per_min"],
            updated_at=_iso_str(doc.get("updated_at")) or None,
        )
    rt = ai_gateway.get_runtime_config()
    return AIGatewayConfigResponse(
        provider_order=rt["provider_order"],
        enabled_providers=rt["enabled_providers"],
        timeout_seconds=rt["timeout_seconds"],
        rate_limit_per_min=rt["rate_limit_per_min"],
        updated_at=None,
    )


async def update_ai_gateway_config(
    db: AsyncIOMotorDatabase,
    payload: AIGatewayConfigPayload,
    actor: dict,
) -> AIGatewayConfigResponse:
    current = ai_gateway.get_runtime_config()
    updates: Dict[str, Any] = {
        "provider_order": payload.provider_order or current["provider_order"],
        "enabled_providers": (
            {**current["enabled_providers"], **payload.enabled_providers}
            if payload.enabled_providers is not None
            else current["enabled_providers"]
        ),
        "timeout_seconds": (
            float(payload.timeout_seconds)
            if payload.timeout_seconds is not None
            else current["timeout_seconds"]
        ),
        "rate_limit_per_min": (
            int(payload.rate_limit_per_min)
            if payload.rate_limit_per_min is not None
            else current["rate_limit_per_min"]
        ),
    }
    ai_gateway.set_runtime_config(updates)
    applied = ai_gateway.get_runtime_config()

    now = _utc_now()
    col = getattr(db, "admin_ai_config", None)
    if col is not None:
        existing = await col.find_one({"key": _CONFIG_DOC_KEY})
        doc_data = {"key": _CONFIG_DOC_KEY, **applied, "updated_at": now}
        if existing:
            await col.update_one({"key": _CONFIG_DOC_KEY}, {"$set": doc_data})
        else:
            doc_data["created_at"] = now
            await col.insert_one(doc_data)

    await _write_admin_audit(
        db,
        actor=actor,
        action="ai_config_updated",
        target_type="ai_gateway",
        target_id=_CONFIG_DOC_KEY,
        summary=f"Updated AI gateway chain ({' → '.join(applied['provider_order'])}), timeout={applied['timeout_seconds']}s.",
        metadata=applied,
    )
    return AIGatewayConfigResponse(**applied, updated_at=now.isoformat())


async def get_ai_management_overview(db: AsyncIOMotorDatabase) -> AIManagementOverviewResponse:
    cfg = await load_ai_gateway_config(db)
    configured = ai_gateway.get_configured_providers()
    configured_count = sum(1 for p in configured if p["configured"])
    enabled_count = sum(1 for p in configured if cfg.enabled_providers.get(p["id"], True))

    logs = await _find_all(getattr(db, "ai_request_logs", None))
    if logs:
        total = len(logs)
        successes = 0
        failures = 0
        fallbacks = 0
        lat_sum = 0.0
        lat_cnt = 0
        latest_dt: Optional[datetime] = None
        last_prov: Optional[str] = None

        for lg in logs:
            st = str(lg.get("status") or "").lower()
            dt = _to_utc_dt(lg.get("created_at"))
            if dt and (latest_dt is None or dt > latest_dt):
                latest_dt = dt
                if lg.get("provider"):
                    last_prov = str(lg.get("provider")).lower()
            if st == "success":
                successes += 1
                if lg.get("fallback_used"):
                    fallbacks += 1
                lat = lg.get("latency_ms")
                if isinstance(lat, (int, float)) and lat > 0:
                    lat_sum += float(lat)
                    lat_cnt += 1
            else:
                failures += 1

        return AIManagementOverviewResponse(
            total_requests=total,
            successful_requests=successes,
            failed_requests=failures,
            success_rate_pct=round((successes / total) * 100.0, 1) if total > 0 else None,
            fallback_count=fallbacks,
            avg_latency_ms=round(lat_sum / lat_cnt, 1) if lat_cnt > 0 else None,
            current_provider=last_prov,
            configured_providers_count=configured_count,
            enabled_providers_count=enabled_count,
            data_source="ai_request_logs",
            last_request_at=latest_dt.isoformat() if latest_dt else None,
        )

    conv_total, conv_by_prov = await _count_ai_conversation_assistant_messages(db)
    top_prov = max(conv_by_prov.items(), key=lambda x: x[1])[0] if conv_by_prov else None
    return AIManagementOverviewResponse(
        total_requests=conv_total,
        successful_requests=conv_total,
        failed_requests=0,
        success_rate_pct=100.0 if conv_total > 0 else None,
        fallback_count=0,
        avg_latency_ms=None,
        current_provider=top_prov,
        configured_providers_count=configured_count,
        enabled_providers_count=enabled_count,
        data_source="ai_conversations" if conv_total > 0 else "ai_request_logs",
        last_request_at=None,
    )


async def get_ai_providers_detail(db: AsyncIOMotorDatabase) -> List[AIProviderDetailItem]:
    cfg = await load_ai_gateway_config(db)
    configured = {p["id"]: p for p in ai_gateway.get_configured_providers()}
    logs = await _find_all(getattr(db, "ai_request_logs", None))

    acc: Dict[str, Dict[str, Any]] = {
        pid: {"requests": 0, "successes": 0, "failures": 0, "fallbacks": 0, "lat_sum": 0.0, "lat_cnt": 0}
        for pid in ("gemini", "groq", "openrouter")
    }

    if logs:
        for lg in logs:
            prov = str(lg.get("provider") or "").lower()
            if lg.get("status") == "success" and lg.get("fallback_used") and prov in acc:
                acc[prov]["fallbacks"] += 1
            attempts = lg.get("attempts") or []
            if attempts:
                for att in attempts:
                    ap = str(att.get("provider") or "").lower()
                    if ap not in acc:
                        continue
                    acc[ap]["requests"] += 1
                    if att.get("status") == "success":
                        acc[ap]["successes"] += 1
                        lat = lg.get("latency_ms")
                        if isinstance(lat, (int, float)) and lat > 0:
                            acc[ap]["lat_sum"] += float(lat)
                            acc[ap]["lat_cnt"] += 1
                    else:
                        acc[ap]["failures"] += 1
            elif prov in acc:
                acc[prov]["requests"] += 1
                if lg.get("status") == "success":
                    acc[prov]["successes"] += 1
                else:
                    acc[prov]["failures"] += 1
    else:
        _, conv_by_prov = await _count_ai_conversation_assistant_messages(db)
        for pid, cnt in conv_by_prov.items():
            if pid in acc:
                acc[pid]["requests"] = cnt
                acc[pid]["successes"] = cnt

    out: List[AIProviderDetailItem] = []
    for idx, pid in enumerate(cfg.provider_order, start=1):
        meta = configured.get(pid)
        if not meta:
            continue
        p = acc[pid]
        is_conf = bool(meta["configured"])
        is_en = bool(cfg.enabled_providers.get(pid, True))
        if not is_conf:
            hstat = "unavailable"
        elif not is_en:
            hstat = "degraded"
        elif p["requests"] == 0:
            hstat = "unknown"
        elif p["successes"] == 0 and p["failures"] > 0:
            hstat = "unavailable"
        elif p["failures"] > 0:
            hstat = "degraded"
        else:
            hstat = "operational"

        out.append(AIProviderDetailItem(
            id=pid,  # type: ignore[arg-type]
            name=meta["name"],
            model=meta["model"],
            priority=idx,
            configured=is_conf,
            enabled=is_en,
            requests=p["requests"],
            successes=p["successes"],
            failures=p["failures"],
            fallbacks=p["fallbacks"],
            avg_latency_ms=round(p["lat_sum"] / p["lat_cnt"], 1) if p["lat_cnt"] > 0 else None,
            health_status=hstat,  # type: ignore[arg-type]
        ))
    return out


async def probe_ai_provider_endpoint(db: AsyncIOMotorDatabase, provider_id: str, actor: dict) -> AIProviderProbeResponse:
    res = await ai_gateway.probe_provider(provider_id)
    await _write_admin_audit(
        db,
        actor=actor,
        action="ai_provider_probed",
        target_type="ai_provider",
        target_id=provider_id,
        summary=f"Connectivity test for {provider_id}: {'OK' if res['ok'] else 'FAILED'}.",
        metadata={"ok": res["ok"], "latency_ms": res["latency_ms"]},
    )
    return AIProviderProbeResponse(**res)


async def list_ai_request_logs(
    db: AsyncIOMotorDatabase,
    *,
    provider: str = "all",
    status_filter: str = "all",
    fallback_only: bool = False,
    page: int = 1,
    page_size: int = 15,
) -> AIRequestLogsResponse:
    logs = await _find_all(getattr(db, "ai_request_logs", None))
    pf = (provider or "all").strip().lower()
    sf = (status_filter or "all").strip().lower()

    rows: List[Tuple[datetime, AIRequestLogItem]] = []
    for lg in logs:
        prov = str(lg.get("provider") or "").lower()
        st = str(lg.get("status") or "unknown").lower()
        fb = bool(lg.get("fallback_used", False))
        if pf != "all" and prov != pf:
            continue
        if sf != "all" and st != sf:
            continue
        if fallback_only and not fb:
            continue
        dt = _to_utc_dt(lg.get("created_at")) or datetime.fromtimestamp(0, tz=timezone.utc)
        attempts = lg.get("attempts") or []
        chain = [f"{a.get('provider')}:{a.get('status')}" for a in attempts if isinstance(a, dict)]
        lat = lg.get("latency_ms")
        rows.append((
            dt,
            AIRequestLogItem(
                id=str(lg.get("_id") or f"log-{dt.timestamp()}"),
                provider=prov or None,
                model=str(lg.get("model") or "") or None,
                status=st,
                latency_ms=int(lat) if isinstance(lat, (int, float)) and lat > 0 else None,
                fallback_used=fb,
                attempt_count=int(lg.get("attempt_count") or len(chain) or 1),
                attempts_chain=chain,
                error_reason=sanitize_ai_error(lg.get("error_reason")) if lg.get("error_reason") else None,
                is_health_probe=bool(lg.get("is_health_probe", False)),
                created_at=dt.isoformat(),
            ),
        ))

    rows.sort(key=lambda x: x[0], reverse=True)
    total = len(rows)
    safe_size = max(1, min(page_size, 100))
    total_pages = max(1, (total + safe_size - 1) // safe_size)
    safe_page = max(1, min(page, total_pages))
    start = (safe_page - 1) * safe_size

    return AIRequestLogsResponse(
        items=[i for _, i in rows[start : start + safe_size]],
        total=total,
        page=safe_page,
        page_size=safe_size,
        total_pages=total_pages,
    )


async def get_ai_analytics(db: AsyncIOMotorDatabase, range_str: str = "6m") -> AIAnalyticsResponse:
    norm_range, count, is_daily = _range_to_months_or_days(range_str)
    buckets = _day_buckets(count) if is_daily else _month_buckets(count)
    bset = {k for k, _ in buckets}

    logs = await _find_all(getattr(db, "ai_request_logs", None))
    tmap: Dict[str, Dict[str, int]] = defaultdict(lambda: {"total": 0, "succeeded": 0, "failed": 0, "fallbacks": 0})
    pdist: Dict[str, Dict[str, Any]] = {
        pid: {"requests": 0, "successes": 0, "failures": 0, "lat_sum": 0.0, "lat_cnt": 0}
        for pid in ("gemini", "groq", "openrouter")
    }

    if logs:
        for lg in logs:
            dt = _to_utc_dt(lg.get("created_at"))
            st = str(lg.get("status") or "").lower()
            if dt:
                pk = _period_key(dt, is_daily)
                if pk in bset:
                    tmap[pk]["total"] += 1
                    if st == "success":
                        tmap[pk]["succeeded"] += 1
                        if lg.get("fallback_used"):
                            tmap[pk]["fallbacks"] += 1
                    else:
                        tmap[pk]["failed"] += 1

            prov = str(lg.get("provider") or "").lower()
            if prov in pdist:
                pdist[prov]["requests"] += 1
                if st == "success":
                    pdist[prov]["successes"] += 1
                    lat = lg.get("latency_ms")
                    if isinstance(lat, (int, float)) and lat > 0:
                        pdist[prov]["lat_sum"] += float(lat)
                        pdist[prov]["lat_cnt"] += 1
                else:
                    pdist[prov]["failures"] += 1
    else:
        convs = await _find_all(getattr(db, "ai_conversations", None), {}, {"messages": 1, "updated_at": 1})
        for c in convs:
            for m in c.get("messages") or []:
                if m.get("role") != "assistant":
                    continue
                dt = _to_utc_dt(m.get("created_at") or c.get("updated_at"))
                if dt:
                    pk = _period_key(dt, is_daily)
                    if pk in bset:
                        tmap[pk]["total"] += 1
                        tmap[pk]["succeeded"] += 1
                prov = str(m.get("provider") or "").lower()
                if prov in pdist:
                    pdist[prov]["requests"] += 1
                    pdist[prov]["successes"] += 1

    labels = {"gemini": "Gemini", "groq": "Groq", "openrouter": "OpenRouter"}
    return AIAnalyticsResponse(
        range=norm_range,
        series=[
            AIAnalyticsPoint(
                label=lbl,
                total=tmap[k]["total"],
                succeeded=tmap[k]["succeeded"],
                failed=tmap[k]["failed"],
                fallbacks=tmap[k]["fallbacks"],
            )
            for k, lbl in buckets
        ],
        by_provider=[
            AIProviderDistributionItem(
                name=labels[pid],
                requests=pdist[pid]["requests"],
                successes=pdist[pid]["successes"],
                failures=pdist[pid]["failures"],
                avg_latency_ms=round(pdist[pid]["lat_sum"] / pdist[pid]["lat_cnt"], 1) if pdist[pid]["lat_cnt"] > 0 else None,
            )
            for pid in ("gemini", "groq", "openrouter")
        ],
    )
