"""
app/services/admin_dashboard_service.py
---------------------------------------
Real MongoDB aggregation & live health verification service for the
Stage 1 Admin Foundation & Dashboard (`/api/admin/dashboard/*`).

Design rules:
  - Zero mock data or invented metrics.
  - Growth percentages return `None` when the previous period has 0 records.
  - Native MongoDB aggregation pipelines run on Motor collections, with clean
    in-memory compatibility for pytest InMemoryCollection doubles.
  - Never expose API keys, secrets, or sensitive credentials.
"""
from __future__ import annotations

import asyncio
import logging
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.config import settings
from app.db import mongodb as mongodb_module
from app.schemas.admin import (
    AdminAIStatsResponse,
    AdminActivityItem,
    AdminApplicationStatsResponse,
    AdminOverviewResponse,
    AdminPlatformActivityResponse,
    AdminRecentActivitiesResponse,
    AdminRecentUserItem,
    AdminRecentUsersResponse,
    AdminResumeStatsResponse,
    AdminSystemHealthResponse,
    AdminUserStatsResponse,
    AIProviderStatItem,
    ApplicationStatusItem,
    ApplicationTrendPoint,
    KPICardMetric,
    PlatformActivityPoint,
    ResumeTrendPoint,
    RoleBreakdownItem,
    ServiceHealthItem,
    ServiceHealthStatus,
    UserGrowthPoint,
)
from app.services.ai_service import ai_gateway
from app.services.storage_service import configure_cloudinary, is_cloudinary_configured

logger = logging.getLogger(__name__)

_PROCESS_START_MONOTONIC = time.monotonic()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _to_utc_dt(value: Any) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)
    text = str(value).strip()
    if not text:
        return None
    try:
        normalized = text.replace("Z", "+00:00")
        parsed = datetime.fromisoformat(normalized)
        return parsed.astimezone(timezone.utc) if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        if len(text) >= 10:
            try:
                parsed = datetime.fromisoformat(text[:10])
                return parsed.replace(tzinfo=timezone.utc)
            except ValueError:
                return None
    return None


def _iso_str(value: Any) -> str:
    dt = _to_utc_dt(value)
    return dt.isoformat() if dt else ""


def _compute_growth_pct(current: int, previous: int) -> Optional[float]:
    """Return honest percentage change, or None when no prior baseline exists."""
    if previous <= 0:
        return None
    return round(((current - previous) / previous) * 100.0, 1)


async def _find_all(col: Any, query: Optional[Dict[str, Any]] = None, projection: Optional[Dict[str, int]] = None) -> List[dict]:
    if col is None:
        return []
    q = query or {}
    try:
        if projection is not None:
            cursor = col.find(q, projection)
        else:
            cursor = col.find(q)
    except TypeError:
        cursor = col.find(q)

    docs: List[dict] = []
    async for doc in cursor:
        docs.append(doc)
    return docs


async def _count_docs(col: Any, query: Optional[Dict[str, Any]] = None) -> int:
    if col is None:
        return 0
    return int(await col.count_documents(query or {}))


async def _aggregate_or_none(col: Any, pipeline: List[Dict[str, Any]]) -> Optional[List[dict]]:
    if col is None or not hasattr(col, "aggregate"):
        return None
    try:
        cursor = col.aggregate(pipeline)
        rows: List[dict] = []
        async for row in cursor:
            rows.append(row)
        return rows
    except Exception as exc:
        logger.debug("Mongo aggregation fallback triggered on %s: %s", getattr(col, "name", col), exc)
        return None


def _month_buckets(months: int) -> List[Tuple[str, str]]:
    now = _utc_now()
    buckets: List[Tuple[str, str]] = []
    for offset in range(months - 1, -1, -1):
        year = now.year
        month = now.month - offset
        while month <= 0:
            month += 12
            year -= 1
        key = f"{year:04d}-{month:02d}"
        label = datetime(year, month, 1, tzinfo=timezone.utc).strftime("%b %Y")
        buckets.append((key, label))
    return buckets


def _day_buckets(days: int) -> List[Tuple[str, str]]:
    today = _utc_now().date()
    buckets: List[Tuple[str, str]] = []
    for offset in range(days - 1, -1, -1):
        d = today - timedelta(days=offset)
        buckets.append((d.isoformat(), d.strftime("%b %d")))
    return buckets


def _range_to_months_or_days(range_str: str) -> Tuple[str, int, bool]:
    r = (range_str or "6m").strip().lower()
    if r == "30d":
        return "30d", 30, True
    if r == "90d":
        return "90d", 90, True
    if r == "12m":
        return "12m", 12, False
    return "6m", 6, False


def _period_key(dt: datetime, is_daily: bool) -> str:
    return dt.strftime("%Y-%m-%d") if is_daily else dt.strftime("%Y-%m")


async def _count_ai_conversation_assistant_messages(db: AsyncIOMotorDatabase, since: Optional[datetime] = None, until: Optional[datetime] = None) -> Tuple[int, Dict[str, int]]:
    convs = await _find_all(getattr(db, "ai_conversations", None), {}, {"messages": 1, "updated_at": 1})
    total = 0
    by_provider: Dict[str, int] = defaultdict(int)
    for conv in convs:
        for msg in conv.get("messages") or []:
            if str(msg.get("role") or "") != "assistant":
                continue
            dt = _to_utc_dt(msg.get("created_at") or conv.get("updated_at"))
            if since and (dt is None or dt < since):
                continue
            if until and (dt is None or dt >= until):
                continue
            total += 1
            prov = str(msg.get("provider") or "").strip().lower()
            if prov:
                by_provider[prov] += 1
    return total, dict(by_provider)


async def _window_counts(
    col: Any,
    date_field: str,
    base_query: Dict[str, Any],
    since: datetime,
    prev_since: datetime,
) -> Tuple[int, int, int]:
    """Return (total, current_30d, previous_30d) using native aggregation when supported."""
    if col is None:
        return 0, 0, 0

    pipeline = [
        {"$match": base_query},
        {
            "$facet": {
                "total": [{"$count": "n"}],
                "current": [
                    {"$match": {date_field: {"$gte": since}}},
                    {"$count": "n"},
                ],
                "previous": [
                    {"$match": {date_field: {"$gte": prev_since, "$lt": since}}},
                    {"$count": "n"},
                ],
            }
        },
    ]
    agg = await _aggregate_or_none(col, pipeline)
    if agg and isinstance(agg[0], dict):
        row = agg[0]
        total = int((row.get("total") or [{}])[0].get("n", 0) or 0)
        cur = int((row.get("current") or [{}])[0].get("n", 0) or 0)
        prev = int((row.get("previous") or [{}])[0].get("n", 0) or 0)
        return total, cur, prev

    docs = await _find_all(col, base_query, {date_field: 1})
    total = len(docs)
    cur = 0
    prev = 0
    for d in docs:
        dt = _to_utc_dt(d.get(date_field))
        if not dt:
            continue
        if dt >= since:
            cur += 1
        elif dt >= prev_since:
            prev += 1
    return total, cur, prev


def _build_kpi(key: str, label: str, total: int, cur_period: int, prev_period: int, data_source: str) -> KPICardMetric:
    return KPICardMetric(
        key=key,
        label=label,
        value=total,
        previous_value=prev_period,
        growth_pct=_compute_growth_pct(cur_period, prev_period),
        comparison_label=f"{cur_period} new in last 30d vs {prev_period} prior",
        data_source=data_source,
    )


async def get_admin_overview(db: AsyncIOMotorDatabase) -> AdminOverviewResponse:
    now = _utc_now()
    since = now - timedelta(days=30)
    prev_since = now - timedelta(days=60)

    students_res, users_res, resumes_res, apps_res, drives_res, ai_logs_total = await asyncio.gather(
        _window_counts(getattr(db, "users", None), "created_at", {"role": "student"}, since, prev_since),
        _window_counts(getattr(db, "users", None), "created_at", {}, since, prev_since),
        _window_counts(getattr(db, "resumes", None), "created_at", {}, since, prev_since),
        _window_counts(getattr(db, "applications", None), "applied_at", {}, since, prev_since),
        _window_counts(getattr(db, "placement_drives", None), "created_at", {}, since, prev_since),
        _count_docs(getattr(db, "ai_request_logs", None)),
    )

    if ai_logs_total > 0:
        ai_total, ai_cur, ai_prev = await _window_counts(
            getattr(db, "ai_request_logs", None), "created_at", {}, since, prev_since
        )
        ai_source = "ai_request_logs"
    else:
        ai_total, _ = await _count_ai_conversation_assistant_messages(db)
        ai_cur, _ = await _count_ai_conversation_assistant_messages(db, since=since)
        ai_prev, _ = await _count_ai_conversation_assistant_messages(db, since=prev_since, until=since)
        ai_source = "ai_conversations"

    return AdminOverviewResponse(
        total_students=_build_kpi("total_students", "Total Students", *students_res, "users"),
        total_users=_build_kpi("total_users", "Total Registered Users", *users_res, "users"),
        total_resumes=_build_kpi("total_resumes", "Total Resumes", *resumes_res, "resumes"),
        total_applications=_build_kpi("total_applications", "Total Applications", *apps_res, "applications"),
        total_placement_drives=_build_kpi("total_placement_drives", "Total Placement Drives", *drives_res, "placement_drives"),
        total_ai_requests=_build_kpi("total_ai_requests", "Total AI Requests", ai_total, ai_cur, ai_prev, ai_source),
        generated_at=now.isoformat(),
    )


async def get_admin_user_statistics(db: AsyncIOMotorDatabase, range_str: str = "6m") -> AdminUserStatsResponse:
    norm_range, count, is_daily = _range_to_months_or_days(range_str)
    buckets = _day_buckets(count) if is_daily else _month_buckets(count)
    bucket_keys = [k for k, _ in buckets]
    window_start_key = bucket_keys[0]

    users = await _find_all(getattr(db, "users", None), {}, {"role": 1, "is_active": 1, "created_at": 1})

    role_counts: Dict[str, int] = defaultdict(int)
    active_users = 0
    inactive_users = 0
    reg_by_bucket: Dict[str, int] = defaultdict(int)
    stu_by_bucket: Dict[str, int] = defaultdict(int)
    baseline_users = 0
    baseline_students = 0

    for u in users:
        role = str(u.get("role") or "student").strip().lower()
        role_counts[role] += 1
        if u.get("is_active", True):
            active_users += 1
        else:
            inactive_users += 1

        dt = _to_utc_dt(u.get("created_at"))
        if not dt:
            baseline_users += 1
            if role == "student":
                baseline_students += 1
            continue
        pk = _period_key(dt, is_daily)
        if pk < window_start_key:
            baseline_users += 1
            if role == "student":
                baseline_students += 1
        elif pk in bucket_keys:
            reg_by_bucket[pk] += 1
            if role == "student":
                stu_by_bucket[pk] += 1

    cum_users = baseline_users
    cum_students = baseline_students
    series: List[UserGrowthPoint] = []
    for key, label in buckets:
        tr = reg_by_bucket.get(key, 0)
        sr = stu_by_bucket.get(key, 0)
        cum_users += tr
        cum_students += sr
        series.append(
            UserGrowthPoint(
                period=key,
                label=label,
                total_registrations=tr,
                student_registrations=sr,
                cumulative_users=cum_users,
                cumulative_students=cum_students,
            )
        )

    role_labels = {
        "student": "Students",
        "placement_officer": "Placement Officers",
        "admin": "Admins",
        "recruiter": "Recruiters",
    }
    by_role = [
        RoleBreakdownItem(role=role_labels.get(k, k.replace("_", " ").title()), count=v)
        for k, v in sorted(role_counts.items(), key=lambda x: -x[1])
    ]

    return AdminUserStatsResponse(
        range=norm_range,
        total_users=len(users),
        total_students=role_counts.get("student", 0),
        total_placement_officers=role_counts.get("placement_officer", 0),
        total_admins=role_counts.get("admin", 0) + role_counts.get("super_admin", 0),
        active_users=active_users,
        inactive_users=inactive_users,
        series=series,
        by_role=by_role,
    )


async def get_admin_resume_statistics(db: AsyncIOMotorDatabase, range_str: str = "6m") -> AdminResumeStatsResponse:
    norm_range, count, is_daily = _range_to_months_or_days(range_str)
    buckets = _day_buckets(count) if is_daily else _month_buckets(count)
    bucket_set = {k for k, _ in buckets}

    resumes = await _find_all(
        getattr(db, "resumes", None),
        {},
        {"source_type": 1, "original_resume": 1, "processing_status": 1, "phase2_status": 1, "phase2_error": 1, "created_at": 1},
    )
    gen_docs = await _find_all(getattr(db, "generated_documents", None), {}, {"created_at": 1})

    uploaded_total = 0
    processed_total = 0
    created_total = 0
    failed_total = 0
    pending_total = 0

    by_bucket: Dict[str, Dict[str, int]] = defaultdict(lambda: {"uploaded": 0, "processed": 0, "generated": 0, "failed": 0})

    for r in resumes:
        src = str(r.get("source_type") or (r.get("original_resume") or {}).get("source_type") or "").strip().lower()
        pstat = str(r.get("processing_status") or "").strip().lower()
        p2stat = str(r.get("phase2_status") or "").strip().lower()
        has_err = bool(str(r.get("phase2_error") or "").strip())

        is_uploaded = src == "uploaded"
        is_created = src in ("created", "generated", "builder")
        is_failed = pstat == "failed" or p2stat == "failed" or has_err
        is_processed = (not is_failed) and (pstat in ("completed", "reviewed") or p2stat == "completed")

        if is_uploaded:
            uploaded_total += 1
        if is_created:
            created_total += 1
        if is_failed:
            failed_total += 1
        elif is_processed:
            processed_total += 1
        else:
            pending_total += 1

        dt = _to_utc_dt(r.get("created_at"))
        if dt:
            pk = _period_key(dt, is_daily)
            if pk in bucket_set:
                if is_uploaded:
                    by_bucket[pk]["uploaded"] += 1
                if is_created:
                    by_bucket[pk]["generated"] += 1
                if is_failed:
                    by_bucket[pk]["failed"] += 1
                elif is_processed:
                    by_bucket[pk]["processed"] += 1

    for gd in gen_docs:
        dt = _to_utc_dt(gd.get("created_at"))
        if dt:
            pk = _period_key(dt, is_daily)
            if pk in bucket_set:
                by_bucket[pk]["generated"] += 1

    series = [
        ResumeTrendPoint(
            period=k,
            label=lbl,
            uploaded=by_bucket[k]["uploaded"],
            processed=by_bucket[k]["processed"],
            generated=by_bucket[k]["generated"],
            failed=by_bucket[k]["failed"],
        )
        for k, lbl in buckets
    ]

    gen_docs_count = len(gen_docs)
    return AdminResumeStatsResponse(
        range=norm_range,
        total_resumes=len(resumes),
        uploaded_resumes=uploaded_total,
        processed_resumes=processed_total,
        generated_resumes=gen_docs_count + created_total,
        generated_documents_count=gen_docs_count,
        created_resumes_count=created_total,
        failed_resumes=failed_total,
        pending_resumes=pending_total,
        series=series,
    )


def _norm_app_status(raw: Any) -> str:
    s = str(raw or "").strip().lower()
    mapping = {
        "interested": "Interested",
        "applied": "Applied",
        "under review": "Under Review",
        "under_review": "Under Review",
        "in review": "Under Review",
        "shortlisted": "Shortlisted",
        "assessment": "Assessment",
        "interview": "Interview Scheduled",
        "interview scheduled": "Interview Scheduled",
        "interview_scheduled": "Interview Scheduled",
        "selected": "Selected",
        "offer": "Selected",
        "hired": "Selected",
        "rejected": "Rejected",
        "withdrawn": "Withdrawn",
    }
    return mapping.get(s, str(raw or "Applied").strip().title() or "Applied")


async def get_admin_application_statistics(db: AsyncIOMotorDatabase, range_str: str = "6m") -> AdminApplicationStatsResponse:
    norm_range, count, is_daily = _range_to_months_or_days(range_str)
    buckets = _day_buckets(count) if is_daily else _month_buckets(count)
    bucket_set = {k for k, _ in buckets}

    apps = await _find_all(getattr(db, "applications", None), {}, {"status": 1, "applied_at": 1, "created_at": 1})

    status_counts: Dict[str, int] = defaultdict(int)
    by_bucket: Dict[str, Dict[str, int]] = defaultdict(lambda: {"total": 0, "shortlisted": 0, "selected": 0, "rejected": 0})

    for a in apps:
        st = _norm_app_status(a.get("status"))
        status_counts[st] += 1
        dt = _to_utc_dt(a.get("applied_at") or a.get("created_at"))
        if dt:
            pk = _period_key(dt, is_daily)
            if pk in bucket_set:
                by_bucket[pk]["total"] += 1
                if st == "Shortlisted":
                    by_bucket[pk]["shortlisted"] += 1
                elif st == "Selected":
                    by_bucket[pk]["selected"] += 1
                elif st == "Rejected":
                    by_bucket[pk]["rejected"] += 1

    applied = status_counts.get("Applied", 0)
    shortlisted = status_counts.get("Shortlisted", 0)
    interview_scheduled = status_counts.get("Interview Scheduled", 0)
    selected = status_counts.get("Selected", 0)
    rejected = status_counts.get("Rejected", 0)
    core_sum = applied + shortlisted + interview_scheduled + selected + rejected
    other = max(0, len(apps) - core_sum)

    ordered_stages = [
        "Applied",
        "Shortlisted",
        "Interview Scheduled",
        "Selected",
        "Rejected",
        "Interested",
        "Under Review",
        "Assessment",
        "Withdrawn",
    ]
    by_status: List[ApplicationStatusItem] = []
    seen: Set[str] = set()
    for st in ordered_stages:
        if status_counts.get(st, 0) > 0 or st in ("Applied", "Shortlisted", "Interview Scheduled", "Selected", "Rejected"):
            by_status.append(ApplicationStatusItem(status=st, count=status_counts.get(st, 0)))
            seen.add(st)
    for st, cnt in status_counts.items():
        if st not in seen:
            by_status.append(ApplicationStatusItem(status=st, count=cnt))

    series = [
        ApplicationTrendPoint(
            period=k,
            label=lbl,
            total=by_bucket[k]["total"],
            shortlisted=by_bucket[k]["shortlisted"],
            selected=by_bucket[k]["selected"],
            rejected=by_bucket[k]["rejected"],
        )
        for k, lbl in buckets
    ]

    return AdminApplicationStatsResponse(
        range=norm_range,
        total_applications=len(apps),
        applied=applied,
        shortlisted=shortlisted,
        interview_scheduled=interview_scheduled,
        selected=selected,
        rejected=rejected,
        other=other,
        by_status=by_status,
        series=series,
    )


async def get_admin_platform_activity(db: AsyncIOMotorDatabase, range_str: str = "30d") -> AdminPlatformActivityResponse:
    r = (range_str or "30d").strip().lower()
    if r == "12m":
        norm_range, day_count, month_count = "12m", 30, 12
    elif r == "90d":
        norm_range, day_count, month_count = "90d", 30, 6
    else:
        norm_range, day_count, month_count = "30d", 14, 6

    now = _utc_now()
    day_buckets = _day_buckets(day_count)
    month_buckets = _month_buckets(month_count)
    day_set = {k for k, _ in day_buckets}
    month_set = {k for k, _ in month_buckets}

    daily_users: Dict[str, Set[str]] = defaultdict(set)
    daily_events: Dict[str, int] = defaultdict(int)
    monthly_users: Dict[str, Set[str]] = defaultdict(set)
    monthly_events: Dict[str, int] = defaultdict(int)
    last_24h_users: Set[str] = set()
    last_30d_users: Set[str] = set()
    total_events = 0
    active_sources: List[str] = []

    def _record(uid: str, dt: Optional[datetime]) -> None:
        nonlocal total_events
        if not dt:
            return
        total_events += 1
        uid_key = uid or f"anon:{total_events}"
        if uid:
            if dt >= now - timedelta(hours=24):
                last_24h_users.add(uid)
            if dt >= now - timedelta(days=30):
                last_30d_users.add(uid)
        dk = dt.strftime("%Y-%m-%d")
        mk = dt.strftime("%Y-%m")
        if dk in day_set:
            daily_events[dk] += 1
            if uid:
                daily_users[dk].add(uid_key)
        if mk in month_set:
            monthly_events[mk] += 1
            if uid:
                monthly_users[mk].add(uid_key)

    logins = await _find_all(getattr(db, "placement_login_activity", None), {"status": "success"}, {"user_id": 1, "identifier": 1, "created_at": 1})
    if logins:
        active_sources.append("placement_login_activity")
        for doc in logins:
            uid = str(doc.get("user_id") or doc.get("identifier") or "")
            _record(uid, _to_utc_dt(doc.get("created_at")))

    users = await _find_all(getattr(db, "users", None), {}, {"_id": 1, "created_at": 1})
    if users:
        active_sources.append("users")
        for doc in users:
            _record(str(doc.get("_id") or ""), _to_utc_dt(doc.get("created_at")))

    resumes = await _find_all(getattr(db, "resumes", None), {}, {"user_id": 1, "updated_at": 1, "created_at": 1})
    if resumes:
        active_sources.append("resumes")
        for doc in resumes:
            _record(str(doc.get("user_id") or ""), _to_utc_dt(doc.get("updated_at") or doc.get("created_at")))

    apps = await _find_all(getattr(db, "applications", None), {}, {"user_id": 1, "applied_at": 1, "updated_at": 1})
    if apps:
        active_sources.append("applications")
        for doc in apps:
            _record(str(doc.get("user_id") or ""), _to_utc_dt(doc.get("updated_at") or doc.get("applied_at")))

    convs = await _find_all(getattr(db, "ai_conversations", None), {}, {"user_id": 1, "updated_at": 1})
    if convs:
        active_sources.append("ai_conversations")
        for doc in convs:
            _record(str(doc.get("user_id") or ""), _to_utc_dt(doc.get("updated_at")))

    return AdminPlatformActivityResponse(
        range=norm_range,
        daily_active_users=len(last_24h_users),
        monthly_active_users=len(last_30d_users),
        total_activity_events=total_events,
        sources=active_sources,
        daily_series=[
            PlatformActivityPoint(
                period=k,
                label=lbl,
                active_users=len(daily_users.get(k, set())),
                events_count=daily_events.get(k, 0),
            )
            for k, lbl in day_buckets
        ],
        monthly_series=[
            PlatformActivityPoint(
                period=k,
                label=lbl,
                active_users=len(monthly_users.get(k, set())),
                events_count=monthly_events.get(k, 0),
            )
            for k, lbl in month_buckets
        ],
    )


async def get_admin_recent_users(
    db: AsyncIOMotorDatabase,
    search: str = "",
    role: str = "student",
    page: int = 1,
    page_size: int = 5,
) -> AdminRecentUsersResponse:
    role_filter = (role or "student").strip().lower()
    query: Dict[str, Any] = {} if role_filter == "all" else {"role": role_filter}

    users = await _find_all(
        getattr(db, "users", None),
        query,
        {"full_name": 1, "email": 1, "username": 1, "role": 1, "college_name": 1, "is_active": 1, "created_at": 1},
    )
    profiles = await _find_all(
        getattr(db, "user_profiles", None),
        {},
        {"user_id": 1, "department": 1, "program": 1, "college": 1},
    )
    profile_map = {str(p.get("user_id") or ""): p for p in profiles}

    needle = (search or "").strip().lower()
    rows: List[Tuple[datetime, AdminRecentUserItem]] = []
    for u in users:
        uid = str(u.get("_id") or "")
        prof = profile_map.get(uid) or {}
        dept = str(prof.get("department") or prof.get("program") or u.get("department") or "").strip()
        college = str(u.get("college_name") or prof.get("college") or "").strip()
        full_name = str(u.get("full_name") or u.get("username") or "Unnamed User").strip()
        email = str(u.get("email") or "").strip()
        username = u.get("username")

        if needle:
            hay = f"{full_name} {email} {username or ''} {dept} {college}".lower()
            if needle not in hay:
                continue

        dt = _to_utc_dt(u.get("created_at")) or datetime.fromtimestamp(0, tz=timezone.utc)
        rows.append(
            (
                dt,
                AdminRecentUserItem(
                    id=uid,
                    full_name=full_name,
                    email=email,
                    username=str(username) if username else None,
                    role=str(u.get("role") or "student"),
                    department=dept,
                    college_name=college,
                    is_active=bool(u.get("is_active", True)),
                    created_at=_iso_str(u.get("created_at")),
                ),
            )
        )

    rows.sort(key=lambda x: x[0], reverse=True)
    total = len(rows)
    safe_size = max(1, min(page_size, 50))
    total_pages = max(1, (total + safe_size - 1) // safe_size)
    safe_page = max(1, min(page, total_pages))
    start = (safe_page - 1) * safe_size
    page_items = [item for _, item in rows[start : start + safe_size]]

    return AdminRecentUsersResponse(
        items=page_items,
        total=total,
        page=safe_page,
        page_size=safe_size,
        total_pages=total_pages,
    )


async def get_admin_recent_activities(db: AsyncIOMotorDatabase, limit: int = 12) -> AdminRecentActivitiesResponse:
    safe_limit = max(1, min(limit, 50))

    users = await _find_all(getattr(db, "users", None), {}, {"_id": 1, "full_name": 1, "email": 1, "role": 1, "created_at": 1})
    user_map: Dict[str, str] = {}
    events: List[Tuple[datetime, AdminActivityItem]] = []

    for u in users:
        uid = str(u.get("_id") or "")
        name = str(u.get("full_name") or u.get("email") or "User").strip()
        user_map[uid] = name
        dt = _to_utc_dt(u.get("created_at"))
        if dt:
            role_label = str(u.get("role") or "student").replace("_", " ").title()
            events.append((
                dt,
                AdminActivityItem(
                    id=f"user-{uid}",
                    type="student_registered" if u.get("role", "student") == "student" else "user_registered",
                    title=f"New {role_label} Registered",
                    description=f"{name} joined the Bimba AI platform.",
                    user=name,
                    timestamp=dt.isoformat(),
                ),
            ))

    resumes = await _find_all(
        getattr(db, "resumes", None),
        {},
        {"_id": 1, "user_id": 1, "title": 1, "source_type": 1, "created_at": 1},
    )
    for r in resumes:
        dt = _to_utc_dt(r.get("created_at"))
        if not dt:
            continue
        rid = str(r.get("_id") or "")
        uname = user_map.get(str(r.get("user_id") or ""), "Student")
        src = str(r.get("source_type") or "").lower()
        is_upload = src == "uploaded"
        rtitle = str(r.get("title") or "Resume").strip()
        events.append((
            dt,
            AdminActivityItem(
                id=f"resume-{rid}",
                type="resume_uploaded" if is_upload else "resume_created",
                title="Resume Uploaded" if is_upload else "Resume Created",
                description=f'"{rtitle}" was {"uploaded" if is_upload else "created"}.',
                user=uname,
                timestamp=dt.isoformat(),
            ),
        ))

    gen_docs = await _find_all(
        getattr(db, "generated_documents", None),
        {},
        {"_id": 1, "user_id": 1, "template_name": 1, "file_format": 1, "created_at": 1},
    )
    for gd in gen_docs:
        dt = _to_utc_dt(gd.get("created_at"))
        if not dt:
            continue
        uname = user_map.get(str(gd.get("user_id") or ""), "Student")
        fmt = str(gd.get("file_format") or "PDF").upper()
        tpl = str(gd.get("template_name") or "Resume").strip()
        events.append((
            dt,
            AdminActivityItem(
                id=f"gendoc-{gd.get('_id')}",
                type="resume_generated",
                title="Resume Generated",
                description=f"Generated {fmt} document using {tpl} template.",
                user=uname,
                timestamp=dt.isoformat(),
            ),
        ))

    apps = await _find_all(
        getattr(db, "applications", None),
        {},
        {"_id": 1, "user_id": 1, "company_name": 1, "job_title": 1, "applied_at": 1, "created_at": 1},
    )
    for a in apps:
        dt = _to_utc_dt(a.get("applied_at") or a.get("created_at"))
        if not dt:
            continue
        uname = user_map.get(str(a.get("user_id") or ""), "Student")
        comp = str(a.get("company_name") or "Company").strip()
        role_title = str(a.get("job_title") or "Role").strip()
        events.append((
            dt,
            AdminActivityItem(
                id=f"app-{a.get('_id')}",
                type="application_created",
                title="Application Created",
                description=f"Applied for {role_title} at {comp}.",
                user=uname,
                timestamp=dt.isoformat(),
            ),
        ))

    drives = await _find_all(
        getattr(db, "placement_drives", None),
        {},
        {"_id": 1, "title": 1, "company_name": 1, "created_by_name": 1, "created_at": 1},
    )
    for d in drives:
        dt = _to_utc_dt(d.get("created_at"))
        if not dt:
            continue
        dtitle = str(d.get("title") or d.get("company_name") or "Placement Drive").strip()
        actor = str(d.get("created_by_name") or "Placement Officer").strip()
        events.append((
            dt,
            AdminActivityItem(
                id=f"drive-{d.get('_id')}",
                type="drive_created",
                title="Placement Drive Created",
                description=f'Drive "{dtitle}" was added.',
                user=actor,
                timestamp=dt.isoformat(),
            ),
        ))

    anns = await _find_all(
        getattr(db, "placement_announcements", None),
        {},
        {"_id": 1, "title": 1, "status": 1, "author_name": 1, "published_at": 1, "created_at": 1},
    )
    for an in anns:
        st = str(an.get("status") or "").lower()
        if st not in ("published", "active", ""):
            continue
        dt = _to_utc_dt(an.get("published_at") or an.get("created_at"))
        if not dt:
            continue
        atitle = str(an.get("title") or "Announcement").strip()
        actor = str(an.get("author_name") or "Placement Cell").strip()
        events.append((
            dt,
            AdminActivityItem(
                id=f"ann-{an.get('_id')}",
                type="announcement_published",
                title="Announcement Published",
                description=f'Published "{atitle}".',
                user=actor,
                timestamp=dt.isoformat(),
            ),
        ))

    events.sort(key=lambda x: x[0], reverse=True)
    selected = [item for _, item in events[:safe_limit]]
    return AdminRecentActivitiesResponse(items=selected, total=len(events))


async def _check_cloudinary_health(now_iso: str) -> ServiceHealthItem:
    if not is_cloudinary_configured():
        return ServiceHealthItem(
            key="cloudinary",
            name="Cloudinary Storage",
            status="unavailable",
            message="Cloudinary credentials are not configured.",
            latency_ms=None,
            checked_at=now_iso,
        )

    import httpx

    cloud = (settings.CLOUDINARY_CLOUD_NAME or "").strip()
    api_key = (settings.CLOUDINARY_API_KEY or "").strip()
    api_secret = (settings.CLOUDINARY_API_SECRET or "").strip()
    ping_url = f"https://api.cloudinary.com/v1_1/{cloud}/ping"

    try:
        t0 = time.perf_counter()
        async with httpx.AsyncClient(timeout=2.5) as client:
            resp = await client.get(ping_url, auth=(api_key, api_secret))
        elapsed = round((time.perf_counter() - t0) * 1000.0, 1)
        if resp.status_code == 200 and str((resp.json() or {}).get("status") or "").lower() == "ok":
            return ServiceHealthItem(
                key="cloudinary",
                name="Cloudinary Storage",
                status="operational",
                message="Ping succeeded.",
                latency_ms=elapsed,
                checked_at=now_iso,
            )
        return ServiceHealthItem(
            key="cloudinary",
            name="Cloudinary Storage",
            status="degraded",
            message=f"Configured, ping returned HTTP {resp.status_code}.",
            latency_ms=elapsed,
            checked_at=now_iso,
        )
    except httpx.TimeoutException:
        return ServiceHealthItem(
            key="cloudinary",
            name="Cloudinary Storage",
            status="unknown",
            message="Configured; live ping timed out after 2.5s.",
            latency_ms=None,
            checked_at=now_iso,
        )
    except Exception as exc:
        return ServiceHealthItem(
            key="cloudinary",
            name="Cloudinary Storage",
            status="unknown",
            message=f"Configured; verification unavailable ({type(exc).__name__}).",
            latency_ms=None,
            checked_at=now_iso,
        )


async def get_admin_system_health(db: AsyncIOMotorDatabase) -> AdminSystemHealthResponse:
    now_iso = _utc_now().isoformat()
    uptime_s = int(max(0.0, time.monotonic() - _PROCESS_START_MONOTONIC))

    fastapi_item = ServiceHealthItem(
        key="fastapi",
        name="FastAPI Backend",
        status="operational",
        message="API service responding normally.",
        latency_ms=0.1,
        meta={"version": "2.0.0", "uptime_seconds": str(uptime_s)},
        checked_at=now_iso,
    )

    # Live MongoDB ping
    mongo_status: ServiceHealthStatus = "unavailable"
    mongo_msg = "Database ping failed."
    mongo_latency: Optional[float] = None
    try:
        t0 = time.perf_counter()
        if hasattr(db, "command"):
            await db.command("ping")
            mongo_latency = round((time.perf_counter() - t0) * 1000.0, 1)
            mongo_status = "operational"
            mongo_msg = "Connected and responding to ping."
        else:
            mongo_status = "unknown"
            mongo_msg = "Using non-standard database adapter (ping unsupported)."
    except Exception as exc:
        mongo_status = "unavailable"
        mongo_msg = f"Connection unreachable: {type(exc).__name__}."

    mongo_item = ServiceHealthItem(
        key="mongodb",
        name="MongoDB Connection",
        status=mongo_status,
        message=mongo_msg,
        latency_ms=mongo_latency,
        meta={
            "database": str(getattr(settings, "DATABASE_NAME", "")),
            "source": str(getattr(mongodb_module, "_active_source", "unknown")),
        },
        checked_at=now_iso,
    )

    # Live Cloudinary verification (bounded timeout)
    cloudinary_item = await _check_cloudinary_health(now_iso)

    # Honest AI Gateway health (never mark operational without verified requests!)
    configured = ai_gateway.get_configured_providers()
    configured_names = [p["name"] for p in configured if p["configured"]]
    ai_stats = await get_admin_ai_statistics(db)
    if not configured_names:
        ai_status: ServiceHealthStatus = "unavailable"
        ai_msg = "No AI provider API keys configured."
    elif ai_stats.total_requests == 0:
        ai_status = "unknown"
        ai_msg = f"Configured ({', '.join(configured_names)}); awaiting verified live request."
    elif ai_stats.successful_requests == 0 and ai_stats.failed_requests > 0:
        ai_status = "unavailable"
        ai_msg = "Recent AI requests failed across configured providers."
    elif ai_stats.failed_requests > 0 or (not configured[0]["configured"]):
        ai_status = "degraded"
        ai_msg = f"Active via fallback chain ({', '.join(configured_names)})."
    else:
        ai_status = "operational"
        ai_msg = f"Verified active ({ai_stats.current_provider or configured_names[0]})."

    ai_item = ServiceHealthItem(
        key="ai_gateway",
        name="AI Gateway",
        status=ai_status,
        message=ai_msg,
        meta={
            "configured_providers": ", ".join(configured_names) if configured_names else "None",
            "fallback_chain": "Gemini → Groq → OpenRouter",
        },
        checked_at=now_iso,
    )

    services = [fastapi_item, mongo_item, cloudinary_item, ai_item]
    statuses = {s.status for s in services}
    if "unavailable" in statuses:
        overall: ServiceHealthStatus = "degraded" if "operational" in statuses else "unavailable"
    elif "degraded" in statuses:
        overall = "degraded"
    elif "unknown" in statuses:
        overall = "unknown" if "operational" not in statuses else "degraded"
    else:
        overall = "operational"

    return AdminSystemHealthResponse(overall_status=overall, services=services, checked_at=now_iso)


async def get_admin_ai_statistics(db: AsyncIOMotorDatabase) -> AdminAIStatsResponse:
    configured = ai_gateway.get_configured_providers()
    logs = await _find_all(
        getattr(db, "ai_request_logs", None),
        {},
        {"provider": 1, "model": 1, "status": 1, "latency_ms": 1, "fallback_used": 1, "attempts": 1, "created_at": 1},
    )

    provider_acc: Dict[str, Dict[str, Any]] = {
        p["id"]: {
            "requests": 0,
            "successes": 0,
            "failures": 0,
            "fallbacks": 0,
            "latency_sum": 0.0,
            "latency_count": 0,
        }
        for p in configured
    }

    if logs:
        total = len(logs)
        successes = 0
        failures = 0
        fallback_count = 0
        latest_dt: Optional[datetime] = None
        latest_provider: Optional[str] = None

        for log in logs:
            st = str(log.get("status") or "").lower()
            prov = str(log.get("provider") or "").lower()
            dt = _to_utc_dt(log.get("created_at"))
            if dt and (latest_dt is None or dt > latest_dt):
                latest_dt = dt
                if prov:
                    latest_provider = prov

            if st == "success":
                successes += 1
                if log.get("fallback_used"):
                    fallback_count += 1
                    if prov in provider_acc:
                        provider_acc[prov]["fallbacks"] += 1
            else:
                failures += 1

            attempts = log.get("attempts") or []
            if attempts:
                for att in attempts:
                    ap = str(att.get("provider") or "").lower()
                    if ap not in provider_acc:
                        continue
                    provider_acc[ap]["requests"] += 1
                    if str(att.get("status") or "").lower() == "success":
                        provider_acc[ap]["successes"] += 1
                        lat = log.get("latency_ms")
                        if lat is not None and float(lat) >= 0:
                            provider_acc[ap]["latency_sum"] += float(lat)
                            provider_acc[ap]["latency_count"] += 1
                    else:
                        provider_acc[ap]["failures"] += 1
            elif prov in provider_acc:
                provider_acc[prov]["requests"] += 1
                if st == "success":
                    provider_acc[prov]["successes"] += 1
                else:
                    provider_acc[prov]["failures"] += 1

        providers_out = [
            AIProviderStatItem(
                id=p["id"],
                name=p["name"],
                model=p["model"],
                priority=p["priority"],
                configured=p["configured"],
                requests=provider_acc[p["id"]]["requests"],
                successes=provider_acc[p["id"]]["successes"],
                failures=provider_acc[p["id"]]["failures"],
                fallbacks=provider_acc[p["id"]]["fallbacks"],
                avg_latency_ms=(
                    round(provider_acc[p["id"]]["latency_sum"] / provider_acc[p["id"]]["latency_count"], 1)
                    if provider_acc[p["id"]]["latency_count"] > 0
                    else None
                ),
            )
            for p in configured
        ]

        return AdminAIStatsResponse(
            total_requests=total,
            successful_requests=successes,
            failed_requests=failures,
            fallback_count=fallback_count,
            current_provider=latest_provider,
            data_source="ai_request_logs",
            last_request_at=latest_dt.isoformat() if latest_dt else None,
            providers=providers_out,
        )

    # Fallback: read historical assistant messages from ai_conversations (real persisted records)
    conv_total, conv_by_prov = await _count_ai_conversation_assistant_messages(db)
    runtime = ai_gateway.get_runtime_stats()
    providers_out = []
    top_provider: Optional[str] = runtime.get("last_provider")

    for p in configured:
        pid = p["id"]
        cnt = conv_by_prov.get(pid, 0)
        if not top_provider and cnt > 0:
            top_provider = pid
        rt = (runtime.get("providers") or {}).get(pid) or {}
        providers_out.append(
            AIProviderStatItem(
                id=pid,
                name=p["name"],
                model=p["model"],
                priority=p["priority"],
                configured=p["configured"],
                requests=max(cnt, int(rt.get("requests", 0))),
                successes=max(cnt, int(rt.get("successes", 0))),
                failures=int(rt.get("failures", 0)),
                fallbacks=0,
                avg_latency_ms=None,
            )
        )

    return AdminAIStatsResponse(
        total_requests=max(conv_total, int(runtime.get("total_requests", 0))),
        successful_requests=max(conv_total, int(runtime.get("successful_requests", 0))),
        failed_requests=int(runtime.get("failed_requests", 0)),
        fallback_count=int(runtime.get("fallback_count", 0)),
        current_provider=top_provider,
        data_source="ai_conversations" if conv_total > 0 else "ai_request_logs",
        last_request_at=_iso_str(runtime.get("last_request_at")) or None,
        providers=providers_out,
    )
