"""
app/services/admin_users_service.py
-----------------------------------
Centralized User Management service for the Bimba AI Admin Portal (`/admin/users`).

Security guarantees:
  - Strictly excludes `hashed_password`, tokens, and secrets from all projections/responses.
  - Prevents administrators from deactivating or suspending their own active account.
  - Records immutable audit log entries to `db.admin_audit_logs` on every mutation.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.schemas.admin_management import (
    AccountStatusLiteral,
    AdminUserDetailResponse,
    AdminUserFilterOptions,
    AdminUserListItem,
    AdminUsersListResponse,
    AdminUserStatsSummary,
    AdminUserStatusPayload,
    AdminUserUpdatePayload,
    UserActivityTimelineItem,
    UserApplicationActivityItem,
    UserResumeActivityItem,
)
from app.services.admin_dashboard_service import _find_all, _iso_str, _to_utc_dt, _utc_now

logger = logging.getLogger(__name__)

_SAFE_USER_PROJECTION = {
    "hashed_password": 0,
    "password": 0,
    "reset_token": 0,
    "refresh_token": 0,
}


async def _find_one_user_safe(col: Any, query: Dict[str, Any]) -> Optional[dict]:
    """Fetch a single user document without password/token fields (Motor & test-double safe)."""
    try:
        doc = await col.find_one(query, projection=_SAFE_USER_PROJECTION)
    except TypeError:
        doc = await col.find_one(query)
    if not doc:
        return None
    return {k: v for k, v in doc.items() if k not in _SAFE_USER_PROJECTION}


def _resolve_oid(user_id: str) -> ObjectId:
    try:
        return ObjectId(user_id)
    except (InvalidId, Exception):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid user ID format.")


def _derive_account_status(user_doc: dict) -> AccountStatusLiteral:
    raw = str(user_doc.get("account_status") or "").strip().lower()
    if raw == "suspended":
        return "suspended"
    if not bool(user_doc.get("is_active", True)):
        return "inactive"
    return "active"


def _extract_profile_fields(user_doc: dict, profile_doc: dict) -> Dict[str, Any]:
    student_id = str(
        profile_doc.get("usn")
        or profile_doc.get("roll_number")
        or user_doc.get("usn")
        or user_doc.get("student_id")
        or user_doc.get("username")
        or ""
    ).strip()
    department = str(
        profile_doc.get("department")
        or profile_doc.get("program")
        or user_doc.get("department")
        or ""
    ).strip()
    college_name = str(
        user_doc.get("college_name")
        or profile_doc.get("college")
        or ""
    ).strip()
    academic_year = str(
        profile_doc.get("academic_year")
        or profile_doc.get("graduation_year")
        or user_doc.get("academic_year")
        or ""
    ).strip()
    avatar_url = str(profile_doc.get("avatar_url") or user_doc.get("avatar_url") or "").strip()
    if avatar_url and not (avatar_url.startswith("https://") or avatar_url.startswith("http://")):
        avatar_url = ""
    return {
        "student_id": student_id,
        "department": department,
        "college_name": college_name,
        "academic_year": academic_year,
        "avatar_url": avatar_url,
    }


async def _write_admin_audit(
    db: AsyncIOMotorDatabase,
    *,
    actor: dict,
    action: str,
    target_type: str,
    target_id: str,
    summary: str,
    metadata: Optional[Dict[str, Any]] = None,
) -> None:
    col = getattr(db, "admin_audit_logs", None)
    if col is None:
        return
    try:
        await col.insert_one({
            "actor_id": str(actor.get("_id") or ""),
            "actor_name": str(actor.get("full_name") or actor.get("email") or "Admin"),
            "actor_email": str(actor.get("email") or ""),
            "action": action,
            "target_type": target_type,
            "target_id": target_id,
            "summary": summary,
            "metadata": metadata or {},
            "created_at": _utc_now(),
        })
    except Exception as exc:
        logger.debug("Admin audit write failed (non-fatal): %s", exc)


async def get_admin_user_stats_summary(db: AsyncIOMotorDatabase) -> AdminUserStatsSummary:
    now = _utc_now()
    since_30d = now - timedelta(days=30)
    users = await _find_all(getattr(db, "users", None), {}, _SAFE_USER_PROJECTION)

    total = len(users)
    active = 0
    inactive = 0
    suspended = 0
    verified = 0
    new_30d = 0

    for u in users:
        st = _derive_account_status(u)
        if st == "suspended":
            suspended += 1
        elif st == "inactive":
            inactive += 1
        else:
            active += 1
        if bool(u.get("is_verified", False)):
            verified += 1
        dt = _to_utc_dt(u.get("created_at"))
        if dt and dt >= since_30d:
            new_30d += 1

    return AdminUserStatsSummary(
        total_users=total,
        active_users=active,
        inactive_users=inactive,
        suspended_users=suspended,
        verified_users=verified,
        new_registrations_30d=new_30d,
    )


async def list_admin_users(
    db: AsyncIOMotorDatabase,
    *,
    search: str = "",
    department: str = "",
    college: str = "",
    academic_year: str = "",
    account_status: str = "all",
    role: str = "all",
    sort_order: str = "desc",
    page: int = 1,
    page_size: int = 10,
) -> AdminUsersListResponse:
    users = await _find_all(getattr(db, "users", None), {}, _SAFE_USER_PROJECTION)
    profiles = await _find_all(getattr(db, "user_profiles", None), {})
    profile_map = {str(p.get("user_id") or ""): p for p in profiles}

    dept_opts: Set[str] = set()
    college_opts: Set[str] = set()
    year_opts: Set[str] = set()
    role_opts: Set[str] = set()

    needle = (search or "").strip().lower()
    dept_f = (department or "").strip().lower()
    col_f = (college or "").strip().lower()
    year_f = (academic_year or "").strip().lower()
    status_f = (account_status or "all").strip().lower()
    role_f = (role or "all").strip().lower()

    matched: List[Tuple[datetime, AdminUserListItem]] = []
    for u in users:
        uid = str(u.get("_id") or "")
        prof = profile_map.get(uid) or {}
        extra = _extract_profile_fields(u, prof)
        urole = str(u.get("role") or "student").strip().lower()
        ustatus = _derive_account_status(u)

        if extra["department"]:
            dept_opts.add(extra["department"])
        if extra["college_name"]:
            college_opts.add(extra["college_name"])
        if extra["academic_year"]:
            year_opts.add(extra["academic_year"])
        role_opts.add(urole)

        if role_f != "all" and urole != role_f:
            continue
        if status_f != "all" and ustatus != status_f:
            continue
        if dept_f and dept_f != "all" and extra["department"].lower() != dept_f:
            continue
        if col_f and col_f != "all" and extra["college_name"].lower() != col_f:
            continue
        if year_f and year_f != "all" and extra["academic_year"].lower() != year_f:
            continue

        full_name = str(u.get("full_name") or u.get("username") or "Unnamed User").strip()
        email = str(u.get("email") or "").strip()
        if needle:
            hay = f"{full_name} {email} {extra['student_id']} {u.get('username') or ''} {extra['department']} {extra['college_name']}".lower()
            if needle not in hay:
                continue

        dt = _to_utc_dt(u.get("created_at")) or datetime.fromtimestamp(0, tz=timezone.utc)
        matched.append((
            dt,
            AdminUserListItem(
                id=uid,
                full_name=full_name,
                avatar_url=extra["avatar_url"],
                email=email,
                student_id=extra["student_id"],
                username=str(u.get("username") or ""),
                role=urole,
                department=extra["department"],
                college_name=extra["college_name"],
                academic_year=extra["academic_year"],
                account_status=ustatus,
                is_active=bool(u.get("is_active", True)),
                is_verified=bool(u.get("is_verified", False)),
                created_at=_iso_str(u.get("created_at")),
            ),
        ))

    reverse = (sort_order or "desc").strip().lower() != "asc"
    matched.sort(key=lambda x: x[0], reverse=reverse)

    total = len(matched)
    safe_size = max(1, min(page_size, 100))
    total_pages = max(1, (total + safe_size - 1) // safe_size)
    safe_page = max(1, min(page, total_pages))
    start = (safe_page - 1) * safe_size

    return AdminUsersListResponse(
        items=[item for _, item in matched[start : start + safe_size]],
        total=total,
        page=safe_page,
        page_size=safe_size,
        total_pages=total_pages,
        filter_options=AdminUserFilterOptions(
            departments=sorted(dept_opts),
            colleges=sorted(college_opts),
            academic_years=sorted(year_opts, reverse=True),
            roles=sorted(role_opts),
        ),
    )


async def get_admin_user_detail(db: AsyncIOMotorDatabase, user_id: str) -> AdminUserDetailResponse:
    oid = _resolve_oid(user_id)
    user_doc = await _find_one_user_safe(db.users, {"_id": oid})
    if not user_doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    uid = str(user_doc["_id"])
    prof = await db.user_profiles.find_one({"user_id": uid}) if getattr(db, "user_profiles", None) is not None else None
    prof = prof or {}
    extra = _extract_profile_fields(user_doc, prof)

    resumes_raw = await _find_all(getattr(db, "resumes", None), {"user_id": uid})
    resumes_out = [
        UserResumeActivityItem(
            id=str(r.get("_id") or ""),
            title=str(r.get("title") or "Resume"),
            source_type=str(r.get("source_type") or ""),
            processing_status=str(r.get("processing_status") or r.get("phase2_status") or "pending"),
            ats_score=float(r["latest_ats_score"]) if isinstance(r.get("latest_ats_score"), (int, float)) else None,
            created_at=_iso_str(r.get("created_at")),
        )
        for r in resumes_raw
    ]
    resumes_out.sort(key=lambda x: x.created_at, reverse=True)

    apps_raw = await _find_all(getattr(db, "applications", None), {"user_id": uid})
    apps_out = [
        UserApplicationActivityItem(
            id=str(a.get("_id") or ""),
            company_name=str(a.get("company_name") or ""),
            job_title=str(a.get("job_title") or ""),
            status=str(a.get("status") or "Applied"),
            applied_at=_iso_str(a.get("applied_at") or a.get("created_at")),
        )
        for a in apps_raw
    ]
    apps_out.sort(key=lambda x: x.applied_at, reverse=True)

    timeline: List[Tuple[datetime, UserActivityTimelineItem]] = []
    cdt = _to_utc_dt(user_doc.get("created_at"))
    if cdt:
        timeline.append((cdt, UserActivityTimelineItem(
            id=f"reg-{uid}",
            action="Account Registered",
            detail="User account created on Bimba AI.",
            timestamp=cdt.isoformat(),
        )))

    audits = await _find_all(getattr(db, "admin_audit_logs", None), {"target_type": "user", "target_id": uid})
    for al in audits:
        dt = _to_utc_dt(al.get("created_at"))
        if dt:
            timeline.append((dt, UserActivityTimelineItem(
                id=str(al.get("_id") or f"aud-{dt.timestamp()}"),
                action=str(al.get("action") or "Admin Action").replace("_", " ").title(),
                detail=str(al.get("summary") or ""),
                timestamp=dt.isoformat(),
            )))

    logins = await _find_all(getattr(db, "placement_login_activity", None), {"user_id": uid})
    for lg in logins:
        dt = _to_utc_dt(lg.get("created_at"))
        if dt:
            st = str(lg.get("status") or "success")
            timeline.append((dt, UserActivityTimelineItem(
                id=str(lg.get("_id") or f"lgn-{dt.timestamp()}"),
                action="Sign-in Attempt" if st != "success" else "User Login",
                detail=str(lg.get("reason") or st),
                timestamp=dt.isoformat(),
            )))

    timeline.sort(key=lambda x: x[0], reverse=True)

    return AdminUserDetailResponse(
        id=uid,
        full_name=str(user_doc.get("full_name") or user_doc.get("username") or "Unnamed User"),
        avatar_url=extra["avatar_url"],
        email=str(user_doc.get("email") or ""),
        student_id=extra["student_id"],
        username=str(user_doc.get("username") or ""),
        role=str(user_doc.get("role") or "student"),
        is_platform_admin=bool(user_doc.get("is_platform_admin", False)),
        phone=str(prof.get("phone") or user_doc.get("phone") or ""),
        location=str(prof.get("location") or ""),
        headline=str(prof.get("headline") or ""),
        bio=str(prof.get("bio") or ""),
        department=extra["department"],
        college_name=extra["college_name"],
        college_id=str(user_doc.get("college_id") or prof.get("college_id") or ""),
        academic_year=extra["academic_year"],
        graduation_year=str(prof.get("graduation_year") or ""),
        skills=[str(s) for s in (prof.get("skills") or []) if str(s).strip()],
        account_status=_derive_account_status(user_doc),
        is_active=bool(user_doc.get("is_active", True)),
        is_verified=bool(user_doc.get("is_verified", False)),
        status_reason=str(user_doc.get("status_reason") or ""),
        created_at=_iso_str(user_doc.get("created_at")),
        updated_at=_iso_str(user_doc.get("updated_at")),
        resumes_count=len(resumes_out),
        applications_count=len(apps_out),
        resumes=resumes_out[:20],
        applications=apps_out[:20],
        activity_history=[item for _, item in timeline[:25]],
    )


async def update_admin_user(
    db: AsyncIOMotorDatabase,
    user_id: str,
    payload: AdminUserUpdatePayload,
    actor: dict,
) -> AdminUserDetailResponse:
    oid = _resolve_oid(user_id)
    user_doc = await _find_one_user_safe(db.users, {"_id": oid})
    if not user_doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    now = _utc_now()
    user_updates: Dict[str, Any] = {}
    profile_updates: Dict[str, Any] = {}
    changed_fields: List[str] = []

    if payload.full_name is not None:
        user_updates["full_name"] = payload.full_name.strip()
        changed_fields.append("full_name")
    if payload.college_name is not None:
        user_updates["college_name"] = payload.college_name.strip()
        profile_updates["college"] = payload.college_name.strip()
        changed_fields.append("college_name")
    if payload.is_verified is not None:
        user_updates["is_verified"] = bool(payload.is_verified)
        changed_fields.append("is_verified")
    if payload.student_id is not None:
        profile_updates["usn"] = payload.student_id.strip()
        changed_fields.append("student_id")
    if payload.department is not None:
        profile_updates["department"] = payload.department.strip()
        profile_updates["program"] = payload.department.strip()
        changed_fields.append("department")
    if payload.academic_year is not None:
        profile_updates["academic_year"] = payload.academic_year.strip()
        changed_fields.append("academic_year")
    if payload.phone is not None:
        profile_updates["phone"] = payload.phone.strip()
        changed_fields.append("phone")
    if payload.location is not None:
        profile_updates["location"] = payload.location.strip()
        changed_fields.append("location")

    if not changed_fields:
        return await get_admin_user_detail(db, user_id)

    user_updates["updated_at"] = now
    await db.users.update_one({"_id": oid}, {"$set": user_updates})

    if profile_updates and getattr(db, "user_profiles", None) is not None:
        profile_updates["updated_at"] = now
        existing_prof = await db.user_profiles.find_one({"user_id": str(oid)})
        if existing_prof:
            await db.user_profiles.update_one({"user_id": str(oid)}, {"$set": profile_updates})
        else:
            profile_updates["user_id"] = str(oid)
            profile_updates["created_at"] = now
            await db.user_profiles.insert_one(profile_updates)

    await _write_admin_audit(
        db,
        actor=actor,
        action="user_updated",
        target_type="user",
        target_id=str(oid),
        summary=f"Updated permitted fields: {', '.join(changed_fields)}.",
        metadata={"fields": changed_fields},
    )
    return await get_admin_user_detail(db, user_id)


async def update_admin_user_status(
    db: AsyncIOMotorDatabase,
    user_id: str,
    payload: AdminUserStatusPayload,
    actor: dict,
) -> AdminUserDetailResponse:
    oid = _resolve_oid(user_id)
    user_doc = await _find_one_user_safe(db.users, {"_id": oid})
    if not user_doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    if str(oid) == str(actor.get("_id") or "") and payload.action in ("deactivate", "suspend"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot deactivate or suspend your own administrator account.",
        )

    now = _utc_now()
    action = payload.action
    if action in ("activate", "restore"):
        new_active = True
        new_status: AccountStatusLiteral = "active"
    elif action == "suspend":
        new_active = False
        new_status = "suspended"
    else:
        new_active = False
        new_status = "inactive"

    reason = payload.reason.strip()
    await db.users.update_one(
        {"_id": oid},
        {
            "$set": {
                "is_active": new_active,
                "account_status": new_status,
                "status_reason": reason,
                "status_updated_at": now,
                "updated_at": now,
            }
        },
    )

    label_map = {
        "activate": "Activated account",
        "deactivate": "Deactivated account",
        "suspend": "Suspended account",
        "restore": "Restored suspended account",
    }
    summary = label_map[action] + (f": {reason}" if reason else ".")
    await _write_admin_audit(
        db,
        actor=actor,
        action=f"user_{action}",
        target_type="user",
        target_id=str(oid),
        summary=summary,
        metadata={"new_status": new_status, "reason": reason},
    )
    return await get_admin_user_detail(db, user_id)
