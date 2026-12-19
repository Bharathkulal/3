"""
app/services/admin_system_service.py
------------------------------------
Backend services for Stage 4 Modules:
  1. Activity Logs (`/admin/activity-logs`)
  3. Authentication & Security (`/admin/security`)

Strictly uses real MongoDB records — zero fabricated historical events or fake sessions.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.schemas.admin_system import (
    ActivityLogItem,
    ActivityLogsListResponse,
    ActivityLogStatsResponse,
    LoginActivityListResponse,
    LoginActivityRecord,
    SecurityAccountItem,
    SecurityAccountsListResponse,
    SecurityOverviewResponse,
    UserSessionItem,
    UserSessionsListResponse,
)
from app.services.activity_logger import log_activity, sanitize_metadata
from app.services.admin_dashboard_service import _find_all, _iso_str, _to_utc_dt, _utc_now

_SECURITY_MODULES = {"auth", "security", "sessions"}
_SECURITY_ACTIONS = {
    "login_success",
    "login_failed",
    "logout",
    "session_revoked",
    "sessions_revoked_all",
    "user_suspend",
    "user_deactivate",
    "user_restore",
    "user_activate",
    "account_locked",
    "officer_deactivated",
}


async def _collect_real_activity_records(db: AsyncIOMotorDatabase) -> List[Tuple[datetime, ActivityLogItem]]:
    """Aggregate real activity events from `admin_activity_logs`, `admin_audit_logs`, and `placement_login_activity`."""
    entries: List[Tuple[datetime, ActivityLogItem]] = []
    seen_keys: Set[str] = set()

    # 1. Primary unified platform activity logs
    for doc in await _find_all(getattr(db, "admin_activity_logs", None)):
        dt = _to_utc_dt(doc.get("created_at"))
        if not dt:
            continue
        eid = str(doc.get("_id") or f"act-{dt.timestamp()}")
        seen_keys.add(eid)
        entries.append((
            dt,
            ActivityLogItem(
                id=eid,
                user_id=str(doc.get("user_id") or ""),
                user_name=str(doc.get("user_name") or "System"),
                user_email=str(doc.get("user_email") or ""),
                user_role=str(doc.get("user_role") or "system").lower(),
                action=str(doc.get("action") or "event"),
                module=str(doc.get("module") or "system").lower(),
                description=str(doc.get("description") or ""),
                target_type=str(doc.get("target_type") or ""),
                target_id=str(doc.get("target_id") or ""),
                ip_address=str(doc.get("ip_address") or ""),
                status="failed" if str(doc.get("status") or "").lower() == "failed" else "success",
                source="admin_activity_logs",
                metadata=sanitize_metadata(doc.get("metadata")),
                timestamp=dt.isoformat(),
            ),
        ))

    # 2. Existing admin audit logs (Stage 2/3 actions)
    for doc in await _find_all(getattr(db, "admin_audit_logs", None)):
        dt = _to_utc_dt(doc.get("created_at"))
        if not dt:
            continue
        eid = f"aud-{doc.get('_id')}"
        if eid in seen_keys:
            continue
        entries.append((
            dt,
            ActivityLogItem(
                id=eid,
                user_id=str(doc.get("actor_id") or ""),
                user_name=str(doc.get("actor_name") or "Admin"),
                user_email=str(doc.get("actor_email") or ""),
                user_role="admin",
                action=str(doc.get("action") or "admin_action"),
                module=str(doc.get("target_type") or "admin").lower(),
                description=str(doc.get("summary") or ""),
                target_type=str(doc.get("target_type") or ""),
                target_id=str(doc.get("target_id") or ""),
                ip_address="",
                status="success",
                source="admin_audit_logs",
                metadata=sanitize_metadata(doc.get("metadata")),
                timestamp=dt.isoformat(),
            ),
        ))

    # 3. Historical login events from placement_login_activity (real logins prior to Stage 4)
    for doc in await _find_all(getattr(db, "placement_login_activity", None)):
        dt = _to_utc_dt(doc.get("created_at"))
        if not dt:
            continue
        st = str(doc.get("status") or "success").lower()
        entries.append((
            dt,
            ActivityLogItem(
                id=f"lgn-{doc.get('_id')}",
                user_id=str(doc.get("user_id") or ""),
                user_name=str(doc.get("user_name") or doc.get("identifier") or "Unknown"),
                user_email=str(doc.get("identifier") or ""),
                user_role=str(doc.get("role") or "unknown").lower(),
                action="login_success" if st == "success" else "login_failed",
                module="auth",
                description=str(doc.get("reason") or ("User signed in." if st == "success" else "Failed login attempt.")),
                target_type="auth",
                target_id=str(doc.get("user_id") or ""),
                ip_address=str(doc.get("ip_address") or ""),
                status="success" if st == "success" else "failed",
                source="placement_login_activity",
                metadata={},
                timestamp=dt.isoformat(),
            ),
        ))

    entries.sort(key=lambda x: x[0], reverse=True)
    return entries


async def get_activity_log_statistics(db: AsyncIOMotorDatabase) -> ActivityLogStatsResponse:
    entries = await _collect_real_activity_records(db)
    now = _utc_now()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    todays = 0
    user_acts = 0
    admin_acts = 0
    sec_events = 0

    for dt, item in entries:
        if dt >= today_start:
            todays += 1
        if item.user_role in ("admin", "super_admin"):
            admin_acts += 1
        elif item.user_role in ("student", "placement_officer"):
            user_acts += 1
        if item.module in _SECURITY_MODULES or item.action in _SECURITY_ACTIONS or item.status == "failed":
            sec_events += 1

    return ActivityLogStatsResponse(
        total_activities=len(entries),
        todays_activities=todays,
        user_activities=user_acts,
        admin_activities=admin_acts,
        security_events=sec_events,
    )


async def list_activity_logs(
    db: AsyncIOMotorDatabase,
    *,
    search: str = "",
    role: str = "all",
    module: str = "all",
    action: str = "all",
    status_filter: str = "all",
    date_from: str = "",
    date_to: str = "",
    page: int = 1,
    page_size: int = 15,
) -> ActivityLogsListResponse:
    entries = await _collect_real_activity_records(db)
    modules_set: Set[str] = set()
    actions_set: Set[str] = set()

    needle = (search or "").strip().lower()
    rf = (role or "all").strip().lower()
    mf = (module or "all").strip().lower()
    af = (action or "all").strip().lower()
    sf = (status_filter or "all").strip().lower()
    d_from = _to_utc_dt(date_from) if date_from else None
    d_to = _to_utc_dt(date_to) if date_to else None

    filtered: List[ActivityLogItem] = []
    for dt, item in entries:
        modules_set.add(item.module)
        actions_set.add(item.action)
        if rf != "all" and item.user_role != rf:
            continue
        if mf != "all" and item.module != mf:
            continue
        if af != "all" and item.action.lower() != af:
            continue
        if sf != "all" and item.status != sf:
            continue
        if d_from and dt < d_from:
            continue
        if d_to and dt > d_to.replace(hour=23, minute=59, second=59):
            continue
        if needle:
            hay = f"{item.user_name} {item.user_email} {item.action} {item.description} {item.module}".lower()
            if needle not in hay:
                continue
        filtered.append(item)

    total = len(filtered)
    safe_size = max(1, min(page_size, 100))
    total_pages = max(1, (total + safe_size - 1) // safe_size)
    safe_page = max(1, min(page, total_pages))
    start = (safe_page - 1) * safe_size

    return ActivityLogsListResponse(
        items=filtered[start : start + safe_size],
        total=total,
        page=safe_page,
        page_size=safe_size,
        total_pages=total_pages,
        modules=sorted(modules_set),
        actions=sorted(actions_set),
    )


async def get_activity_log_detail(db: AsyncIOMotorDatabase, activity_id: str) -> ActivityLogItem:
    entries = await _collect_real_activity_records(db)
    for _, item in entries:
        if item.id == activity_id:
            return item
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Activity log entry not found.")


# ── AUTHENTICATION & SECURITY ────────────────────────────────────────────────

async def get_security_overview(db: AsyncIOMotorDatabase) -> SecurityOverviewResponse:
    now = _utc_now()
    since_24h = now - timedelta(hours=24)

    users = await _find_all(getattr(db, "users", None), {}, {"is_active": 1, "account_status": 1})
    active = 0
    inactive = 0
    suspended = 0
    for u in users:
        raw_st = str(u.get("account_status") or "").lower()
        if raw_st == "suspended":
            suspended += 1
        elif not bool(u.get("is_active", True)):
            inactive += 1
        else:
            active += 1

    logins = await _find_all(getattr(db, "placement_login_activity", None), {}, {"status": 1, "created_at": 1})
    fail_24h = sum(
        1 for lg in logins
        if str(lg.get("status") or "").lower() == "failed"
        and (_to_utc_dt(lg.get("created_at")) or datetime.fromtimestamp(0, tz=timezone.utc)) >= since_24h
    )

    sessions = await _find_all(getattr(db, "user_sessions", None), {}, {"revoked": 1, "expires_at": 1})
    active_sessions = sum(
        1 for s in sessions
        if not s.get("revoked", False)
        and (_to_utc_dt(s.get("expires_at")) or now + timedelta(seconds=1)) > now
    )

    act_stats = await get_activity_log_statistics(db)
    return SecurityOverviewResponse(
        total_accounts=len(users),
        active_accounts=active,
        inactive_accounts=inactive,
        suspended_accounts=suspended,
        recent_login_failures_24h=fail_24h,
        active_sessions=active_sessions,
        session_tracking_enabled=True,
        security_events_count=act_stats.security_events,
    )


async def list_login_activity(
    db: AsyncIOMotorDatabase,
    *,
    search: str = "",
    status_filter: str = "all",
    page: int = 1,
    page_size: int = 15,
) -> LoginActivityListResponse:
    now = _utc_now()
    since_24h = now - timedelta(hours=24)
    logins = await _find_all(getattr(db, "placement_login_activity", None))
    needle = (search or "").strip().lower()
    sf = (status_filter or "all").strip().lower()

    fail_counts_24h: Dict[str, int] = defaultdict(int)
    rows: List[Tuple[datetime, LoginActivityRecord]] = []
    for lg in logins:
        st = str(lg.get("status") or "success").lower()
        ident = str(lg.get("identifier") or "").strip().lower()
        dt = _to_utc_dt(lg.get("created_at")) or datetime.fromtimestamp(0, tz=timezone.utc)
        if st == "failed" and ident and dt >= since_24h:
            fail_counts_24h[ident] += 1

        if sf != "all" and st != sf:
            continue
        uname = str(lg.get("user_name") or "")
        if needle and needle not in f"{ident} {uname} {lg.get('ip_address') or ''}".lower():
            continue

        rows.append((
            dt,
            LoginActivityRecord(
                id=str(lg.get("_id") or f"lgn-{dt.timestamp()}"),
                user_id=str(lg.get("user_id") or ""),
                identifier=ident,
                user_name=uname,
                user_role=str(lg.get("role") or ""),
                status=st,
                reason=str(lg.get("reason") or ""),
                ip_address=str(lg.get("ip_address") or ""),
                timestamp=dt.isoformat(),
            ),
        ))

    rows.sort(key=lambda x: x[0], reverse=True)
    repeated = [
        {"identifier": ident, "failures_24h": cnt}
        for ident, cnt in sorted(fail_counts_24h.items(), key=lambda x: -x[1])
        if cnt >= 3
    ]

    total = len(rows)
    safe_size = max(1, min(page_size, 100))
    total_pages = max(1, (total + safe_size - 1) // safe_size)
    safe_page = max(1, min(page, total_pages))
    start = (safe_page - 1) * safe_size

    return LoginActivityListResponse(
        items=[i for _, i in rows[start : start + safe_size]],
        total=total,
        page=safe_page,
        page_size=safe_size,
        total_pages=total_pages,
        repeated_failure_accounts=repeated,
    )


async def list_security_events(db: AsyncIOMotorDatabase, limit: int = 40) -> ActivityLogsListResponse:
    entries = await _collect_real_activity_records(db)
    sec_items = [
        item for _, item in entries
        if item.module in _SECURITY_MODULES or item.action in _SECURITY_ACTIONS or item.status == "failed"
    ]
    safe_lim = max(1, min(limit, 100))
    return ActivityLogsListResponse(
        items=sec_items[:safe_lim],
        total=len(sec_items),
        page=1,
        page_size=safe_lim,
        total_pages=1,
    )


async def list_security_accounts(
    db: AsyncIOMotorDatabase,
    *,
    search: str = "",
    status_filter: str = "all",
    page: int = 1,
    page_size: int = 15,
) -> SecurityAccountsListResponse:
    now = _utc_now()
    since_24h = now - timedelta(hours=24)

    users = await _find_all(getattr(db, "users", None), {}, {"hashed_password": 0})
    logins = await _find_all(getattr(db, "placement_login_activity", None))

    last_login: Dict[str, datetime] = {}
    fails_24h: Dict[str, int] = defaultdict(int)
    for lg in logins:
        uid = str(lg.get("user_id") or "")
        ident = str(lg.get("identifier") or "").strip().lower()
        dt = _to_utc_dt(lg.get("created_at"))
        if not dt:
            continue
        if lg.get("status") == "success" and uid:
            if uid not in last_login or dt > last_login[uid]:
                last_login[uid] = dt
        elif lg.get("status") == "failed" and dt >= since_24h:
            if uid:
                fails_24h[uid] += 1
            elif ident:
                fails_24h[ident] += 1

    needle = (search or "").strip().lower()
    sf = (status_filter or "all").strip().lower()
    items: List[SecurityAccountItem] = []

    for u in users:
        uid = str(u.get("_id") or "")
        email = str(u.get("email") or "").lower()
        raw_st = str(u.get("account_status") or "").lower()
        is_act = bool(u.get("is_active", True))
        acct_st = "suspended" if raw_st == "suspended" else ("active" if is_act else "inactive")
        if sf != "all" and acct_st != sf:
            continue
        fname = str(u.get("full_name") or u.get("username") or "User")
        if needle and needle not in f"{fname} {email}".lower():
            continue

        items.append(SecurityAccountItem(
            id=uid,
            full_name=fname,
            email=email,
            role=str(u.get("role") or "student"),
            account_status=acct_st,
            is_active=is_act,
            is_verified=bool(u.get("is_verified", False)),
            failed_attempts_24h=fails_24h.get(uid, 0) + fails_24h.get(email, 0),
            last_login=_iso_str(last_login.get(uid)),
            created_at=_iso_str(u.get("created_at")),
        ))

    items.sort(key=lambda x: (-x.failed_attempts_24h, x.full_name.lower()))
    total = len(items)
    safe_size = max(1, min(page_size, 100))
    total_pages = max(1, (total + safe_size - 1) // safe_size)
    safe_page = max(1, min(page, total_pages))
    start = (safe_page - 1) * safe_size

    return SecurityAccountsListResponse(
        items=items[start : start + safe_size],
        total=total,
        page=safe_page,
        page_size=safe_size,
        total_pages=total_pages,
    )


async def list_active_sessions(db: AsyncIOMotorDatabase) -> UserSessionsListResponse:
    now = _utc_now()
    sessions = await _find_all(getattr(db, "user_sessions", None))
    rows: List[Tuple[datetime, UserSessionItem]] = []
    for s in sessions:
        if s.get("revoked", False):
            continue
        exp = _to_utc_dt(s.get("expires_at"))
        if exp and exp <= now:
            continue
        cdt = _to_utc_dt(s.get("created_at")) or datetime.fromtimestamp(0, tz=timezone.utc)
        rows.append((
            cdt,
            UserSessionItem(
                id=str(s.get("jti") or s.get("_id") or ""),
                user_id=str(s.get("user_id") or ""),
                user_name=str(s.get("user_name") or ""),
                user_email=str(s.get("user_email") or ""),
                user_role=str(s.get("user_role") or ""),
                ip_address=str(s.get("ip_address") or ""),
                user_agent=str(s.get("user_agent") or "")[:140],
                created_at=cdt.isoformat(),
                expires_at=exp.isoformat() if exp else "",
                revoked=False,
            ),
        ))
    rows.sort(key=lambda x: x[0], reverse=True)
    return UserSessionsListResponse(
        items=[i for _, i in rows],
        total=len(rows),
        session_tracking_enabled=True,
    )


async def revoke_session_by_id(db: AsyncIOMotorDatabase, session_id: str, actor: dict) -> dict:
    col = getattr(db, "user_sessions", None)
    if col is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session tracking unavailable.")
    doc = await col.find_one({"jti": session_id})
    if not doc:
        try:
            doc = await col.find_one({"_id": ObjectId(session_id)})
        except (InvalidId, Exception):
            doc = None
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found.")

    await col.update_one(
        {"_id": doc["_id"]},
        {"$set": {"revoked": True, "revoked_at": _utc_now(), "revoked_by": str(actor.get("_id") or "")}},
    )
    await log_activity(
        db,
        action="session_revoked",
        module="security",
        description=f"Revoked active session for {doc.get('user_email') or doc.get('user_id')}.",
        status="success",
        user=actor,
        target_type="session",
        target_id=str(doc.get("jti") or doc["_id"]),
    )
    return {"revoked": True, "session_id": session_id}


async def revoke_all_user_sessions(db: AsyncIOMotorDatabase, user_id: str, actor: dict) -> dict:
    col = getattr(db, "user_sessions", None)
    if col is None:
        return {"revoked_count": 0}
    res = await col.update_many(
        {"user_id": user_id, "revoked": False},
        {"$set": {"revoked": True, "revoked_at": _utc_now(), "revoked_by": str(actor.get("_id") or "")}},
    )
    count = int(getattr(res, "modified_count", 0))
    await log_activity(
        db,
        action="sessions_revoked_all",
        module="security",
        description=f"Revoked {count} active session(s) for user ID {user_id}.",
        status="success",
        user=actor,
        target_type="user",
        target_id=user_id,
        metadata={"revoked_count": count},
    )
    return {"revoked_count": count, "user_id": user_id}
