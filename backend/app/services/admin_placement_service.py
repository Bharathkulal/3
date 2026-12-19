"""
app/services/admin_placement_service.py
---------------------------------------
Centralized Placement Monitoring service for the Bimba AI Admin Portal (`/admin/placement`).

Monitors existing Placement Officer Portal collections without duplicating workflows
or overwriting officer RBAC permissions or student placement records.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.schemas.admin_management import (
    AdminCollegeItem,
    AdminCollegesListResponse,
    AdminCollegeStatusPayload,
    AdminDriveMonitorItem,
    AdminDrivesListResponse,
    AdminOfficerItem,
    AdminOfficersListResponse,
    AdminOfficerStatusPayload,
    AdminPlacementActivitiesResponse,
    AdminPlacementActivityRecord,
    AdminPlacementOverviewResponse,
    AdminPlacementStatisticsResponse,
    NamedCountPoint,
)
from app.services.admin_dashboard_service import _count_docs, _find_all, _iso_str, _to_utc_dt, _utc_now
from app.services.admin_users_service import _find_one_user_safe, _write_admin_audit
from app.services.placement_students_service import normalize_college_slug


def _safe_logo(url: Any) -> str:
    s = str(url or "").strip()
    if s.startswith("https://") or s.startswith("http://") or s.startswith("data:image/"):
        return s
    return ""


async def _build_colleges_map(db: AsyncIOMotorDatabase) -> Dict[str, Dict[str, Any]]:
    colleges: Dict[str, Dict[str, Any]] = {}

    def _ensure(cid: str, cname: str) -> Dict[str, Any]:
        key = (cid or normalize_college_slug(cname)).strip().lower()
        if not key:
            return {}
        if key not in colleges:
            colleges[key] = {
                "college_id": cid or key,
                "college_name": cname or key.replace("-", " ").title(),
                "college_logo": "",
                "location": "",
                "registered_students": 0,
                "placement_officers": 0,
                "total_drives": 0,
                "total_offers": 0,
                "registration_date": None,
                "verification_status": "pending",
                "is_active": True,
                "contact_email": "",
                "website": "",
            }
        elif cname and (not colleges[key]["college_name"] or colleges[key]["college_name"] == key):
            colleges[key]["college_name"] = cname
        return colleges[key]

    settings_docs = await _find_all(getattr(db, "placement_settings", None))
    for st in settings_docs:
        cid = str(st.get("college_id") or "").strip()
        cname = str(st.get("college_name") or "").strip()
        if not cid and not cname:
            continue
        entry = _ensure(cid, cname)
        if not entry:
            continue
        entry["college_logo"] = _safe_logo(st.get("college_logo") or entry["college_logo"])
        entry["location"] = str(st.get("college_address") or st.get("location") or entry["location"]).strip()
        entry["contact_email"] = str(st.get("contact_email") or entry["contact_email"]).strip()
        entry["website"] = str(st.get("institution_website") or entry["website"]).strip()
        dt = _to_utc_dt(st.get("created_at"))
        if dt and (entry["registration_date"] is None or dt < entry["registration_date"]):
            entry["registration_date"] = dt

    users = await _find_all(getattr(db, "users", None), {}, {"hashed_password": 0})
    profiles = await _find_all(getattr(db, "user_profiles", None), {}, {"user_id": 1, "college": 1, "college_id": 1})
    prof_map = {str(p.get("user_id") or ""): p for p in profiles}

    for u in users:
        prof = prof_map.get(str(u.get("_id") or "")) or {}
        cid = str(u.get("college_id") or prof.get("college_id") or "").strip()
        cname = str(u.get("college_name") or prof.get("college") or "").strip()
        if not cid and not cname:
            continue
        entry = _ensure(cid, cname)
        if not entry:
            continue
        role = str(u.get("role") or "student").lower()
        if role == "placement_officer":
            entry["placement_officers"] += 1
        elif role == "student":
            entry["registered_students"] += 1
        dt = _to_utc_dt(u.get("created_at"))
        if dt and (entry["registration_date"] is None or dt < entry["registration_date"]):
            entry["registration_date"] = dt

    drives = await _find_all(getattr(db, "placement_drives", None))
    for d in drives:
        cid = str(d.get("college_id") or "").strip()
        cname = str(d.get("college_name") or "").strip()
        if not cid and not cname:
            continue
        entry = _ensure(cid, cname)
        if entry:
            entry["total_drives"] += 1

    offers = await _find_all(getattr(db, "placement_offers", None))
    for o in offers:
        cid = str(o.get("college_id") or "").strip()
        cname = str(o.get("college_name") or "").strip()
        if not cid and not cname:
            continue
        entry = _ensure(cid, cname)
        if entry:
            entry["total_offers"] += 1

    # Merge admin verification / access overrides cleanly without mutating placement_settings
    overrides = await _find_all(getattr(db, "admin_colleges", None))
    for ov in overrides:
        key = str(ov.get("college_id") or "").strip().lower()
        if not key:
            continue
        if key not in colleges:
            continue
        if ov.get("verification_status") in ("verified", "pending", "rejected"):
            colleges[key]["verification_status"] = ov["verification_status"]
        if "is_active" in ov and ov["is_active"] is not None:
            colleges[key]["is_active"] = bool(ov["is_active"])

    return colleges


async def get_admin_placement_overview(db: AsyncIOMotorDatabase) -> AdminPlacementOverviewResponse:
    colleges_map = await _build_colleges_map(db)
    total_officers = await _count_docs(getattr(db, "users", None), {"role": "placement_officer"})
    total_drives = await _count_docs(getattr(db, "placement_drives", None))
    total_companies = await _count_docs(getattr(db, "companies", None))
    total_regs = await _count_docs(getattr(db, "placement_drive_registrations", None))
    total_offers = await _count_docs(getattr(db, "placement_offers", None))

    return AdminPlacementOverviewResponse(
        total_colleges=len(colleges_map),
        total_placement_officers=total_officers,
        total_placement_drives=total_drives,
        total_companies=total_companies,
        total_student_registrations=total_regs,
        total_placement_offers=total_offers,
    )


async def list_admin_colleges(
    db: AsyncIOMotorDatabase,
    *,
    search: str = "",
    verification_status: str = "all",
    account_status: str = "all",
    page: int = 1,
    page_size: int = 10,
) -> AdminCollegesListResponse:
    cmap = await _build_colleges_map(db)
    needle = (search or "").strip().lower()
    vf = (verification_status or "all").strip().lower()
    af = (account_status or "all").strip().lower()

    items: List[AdminCollegeItem] = []
    for data in cmap.values():
        if vf != "all" and data["verification_status"] != vf:
            continue
        if af == "active" and not data["is_active"]:
            continue
        if af == "inactive" and data["is_active"]:
            continue
        if needle:
            hay = f"{data['college_name']} {data['college_id']} {data['location']}".lower()
            if needle not in hay:
                continue
        items.append(AdminCollegeItem(
            college_id=data["college_id"],
            college_name=data["college_name"],
            college_logo=data["college_logo"],
            location=data["location"],
            registered_students=data["registered_students"],
            placement_officers=data["placement_officers"],
            total_drives=data["total_drives"],
            total_offers=data["total_offers"],
            registration_date=_iso_str(data["registration_date"]),
            verification_status=data["verification_status"],
            is_active=data["is_active"],
            contact_email=data["contact_email"],
            website=data["website"],
        ))

    items.sort(key=lambda x: (x.registered_students, x.total_drives, x.college_name.lower()), reverse=True)
    total = len(items)
    safe_size = max(1, min(page_size, 100))
    total_pages = max(1, (total + safe_size - 1) // safe_size)
    safe_page = max(1, min(page, total_pages))
    start = (safe_page - 1) * safe_size

    return AdminCollegesListResponse(
        items=items[start : start + safe_size],
        total=total,
        page=safe_page,
        page_size=safe_size,
        total_pages=total_pages,
    )


async def get_admin_college_detail(db: AsyncIOMotorDatabase, college_id: str) -> AdminCollegeItem:
    cmap = await _build_colleges_map(db)
    key = (college_id or "").strip().lower()
    data = cmap.get(key)
    if not data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="College not found.")
    return AdminCollegeItem(
        college_id=data["college_id"],
        college_name=data["college_name"],
        college_logo=data["college_logo"],
        location=data["location"],
        registered_students=data["registered_students"],
        placement_officers=data["placement_officers"],
        total_drives=data["total_drives"],
        total_offers=data["total_offers"],
        registration_date=_iso_str(data["registration_date"]),
        verification_status=data["verification_status"],
        is_active=data["is_active"],
        contact_email=data["contact_email"],
        website=data["website"],
    )


async def update_admin_college_status(
    db: AsyncIOMotorDatabase,
    college_id: str,
    payload: AdminCollegeStatusPayload,
    actor: dict,
) -> AdminCollegeItem:
    cmap = await _build_colleges_map(db)
    key = (college_id or "").strip().lower()
    if key not in cmap:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="College not found.")

    col = getattr(db, "admin_colleges", None)
    if col is not None:
        now = _utc_now()
        updates: Dict[str, Any] = {"college_id": key, "updated_at": now}
        if payload.verification_status is not None:
            updates["verification_status"] = payload.verification_status
        if payload.is_active is not None:
            updates["is_active"] = bool(payload.is_active)
        if payload.note:
            updates["note"] = payload.note.strip()

        existing = await col.find_one({"college_id": key})
        if existing:
            await col.update_one({"college_id": key}, {"$set": updates})
        else:
            updates["created_at"] = now
            await col.insert_one(updates)

    await _write_admin_audit(
        db,
        actor=actor,
        action="college_status_updated",
        target_type="college",
        target_id=key,
        summary=f"Updated college '{cmap[key]['college_name']}' status.",
        metadata={
            "verification_status": payload.verification_status,
            "is_active": payload.is_active,
            "note": payload.note,
        },
    )
    return await get_admin_college_detail(db, key)


async def list_admin_officers(
    db: AsyncIOMotorDatabase,
    *,
    search: str = "",
    college_id: str = "",
    account_status: str = "all",
    page: int = 1,
    page_size: int = 10,
) -> AdminOfficersListResponse:
    officers = await _find_all(getattr(db, "users", None), {"role": "placement_officer"}, {"hashed_password": 0})
    profiles = await _find_all(getattr(db, "user_profiles", None), {})
    prof_map = {str(p.get("user_id") or ""): p for p in profiles}

    logins = await _find_all(getattr(db, "placement_login_activity", None), {"status": "success"})
    last_login_map: Dict[str, datetime] = {}
    for lg in logins:
        uid = str(lg.get("user_id") or "")
        dt = _to_utc_dt(lg.get("created_at"))
        if uid and dt and (uid not in last_login_map or dt > last_login_map[uid]):
            last_login_map[uid] = dt

    needle = (search or "").strip().lower()
    cf = (college_id or "").strip().lower()
    af = (account_status or "all").strip().lower()

    items: List[AdminOfficerItem] = []
    for o in officers:
        uid = str(o.get("_id") or "")
        prof = prof_map.get(uid) or {}
        cid = str(o.get("college_id") or prof.get("college_id") or "").strip()
        cname = str(o.get("college_name") or prof.get("college") or "").strip()
        dept = str(prof.get("department") or prof.get("designation") or "Placement Cell").strip()
        is_active = bool(o.get("is_active", True))
        raw_st = str(o.get("account_status") or "").lower()
        st = "suspended" if raw_st == "suspended" else ("active" if is_active else "inactive")

        if cf and cf != "all" and cid.lower() != cf:
            continue
        if af != "all" and st != af:
            continue
        full_name = str(o.get("full_name") or o.get("username") or "Placement Officer").strip()
        email = str(o.get("email") or "").strip()
        if needle:
            hay = f"{full_name} {email} {cname} {dept}".lower()
            if needle not in hay:
                continue

        items.append(AdminOfficerItem(
            id=uid,
            full_name=full_name,
            email=email,
            college_id=cid,
            college_name=cname,
            department=dept,
            admin_role=str(o.get("admin_role") or "Placement Officer"),
            is_active=is_active,
            account_status=st,  # type: ignore[arg-type]
            is_platform_admin=bool(o.get("is_platform_admin", False)),
            last_login=_iso_str(last_login_map.get(uid)),
            created_at=_iso_str(o.get("created_at")),
        ))

    items.sort(key=lambda x: x.full_name.lower())
    total = len(items)
    safe_size = max(1, min(page_size, 100))
    total_pages = max(1, (total + safe_size - 1) // safe_size)
    safe_page = max(1, min(page, total_pages))
    start = (safe_page - 1) * safe_size

    return AdminOfficersListResponse(
        items=items[start : start + safe_size],
        total=total,
        page=safe_page,
        page_size=safe_size,
        total_pages=total_pages,
    )


async def update_admin_officer_status(
    db: AsyncIOMotorDatabase,
    officer_id: str,
    payload: AdminOfficerStatusPayload,
    actor: dict,
) -> AdminOfficerItem:
    try:
        oid = ObjectId(officer_id)
    except (InvalidId, Exception):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid officer ID format.")

    doc = await _find_one_user_safe(db.users, {"_id": oid, "role": "placement_officer"})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Placement officer not found.")

    if str(oid) == str(actor.get("_id") or "") and not payload.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot deactivate your own account.")

    now = _utc_now()
    # Explicitly DO NOT modify `admin_role` or RBAC permissions here
    await db.users.update_one(
        {"_id": oid},
        {
            "$set": {
                "is_active": bool(payload.is_active),
                "account_status": "active" if payload.is_active else "inactive",
                "status_reason": payload.reason.strip(),
                "updated_at": now,
            }
        },
    )
    await _write_admin_audit(
        db,
        actor=actor,
        action="officer_activated" if payload.is_active else "officer_deactivated",
        target_type="officer",
        target_id=str(oid),
        summary=f"{'Activated' if payload.is_active else 'Deactivated'} placement officer access.",
        metadata={"reason": payload.reason.strip()},
    )
    res = await list_admin_officers(db, search=str(doc.get("email") or ""), page=1, page_size=50)
    matched = next((o for o in res.items if o.id == str(oid)), None)
    if matched:
        return matched
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Officer record unavailable.")


async def list_admin_drives(
    db: AsyncIOMotorDatabase,
    *,
    search: str = "",
    college_id: str = "",
    status_filter: str = "all",
    academic_year: str = "",
    page: int = 1,
    page_size: int = 10,
) -> AdminDrivesListResponse:
    drives = await _find_all(getattr(db, "placement_drives", None))
    regs = await _find_all(getattr(db, "placement_drive_registrations", None), {}, {"drive_id": 1})
    offers = await _find_all(getattr(db, "placement_offers", None), {}, {"drive_id": 1})

    reg_counts: Dict[str, int] = defaultdict(int)
    for r in regs:
        reg_counts[str(r.get("drive_id") or "")] += 1
    offer_counts: Dict[str, int] = defaultdict(int)
    for o in offers:
        offer_counts[str(o.get("drive_id") or "")] += 1

    needle = (search or "").strip().lower()
    cf = (college_id or "").strip().lower()
    sf = (status_filter or "all").strip().lower()
    yf = (academic_year or "").strip().lower()

    rows: List[Tuple[datetime, AdminDriveMonitorItem]] = []
    for d in drives:
        did = str(d.get("_id") or "")
        cid = str(d.get("college_id") or "").strip()
        cname = str(d.get("college_name") or "").strip()
        dst = str(d.get("status") or "Draft").strip()
        ay = str(d.get("academic_year") or "").strip()
        title = str(d.get("title") or d.get("company_name") or "Placement Drive").strip()
        comp = str(d.get("company_name") or "").strip()

        if cf and cf != "all" and cid.lower() != cf:
            continue
        if sf != "all" and dst.lower() != sf:
            continue
        if yf and yf != "all" and ay.lower() != yf:
            continue
        if needle:
            hay = f"{title} {comp} {cname} {ay}".lower()
            if needle not in hay:
                continue

        dt = _to_utc_dt(d.get("created_at") or d.get("drive_date")) or datetime.fromtimestamp(0, tz=timezone.utc)
        rows.append((
            dt,
            AdminDriveMonitorItem(
                id=did,
                title=title,
                company_name=comp,
                college_id=cid,
                college_name=cname,
                academic_year=ay,
                drive_date=_iso_str(d.get("drive_date"))[:10] if d.get("drive_date") else "",
                status=dst,
                registrations_count=reg_counts.get(did, 0),
                offers_count=offer_counts.get(did, 0),
                created_at=_iso_str(d.get("created_at")),
            ),
        ))

    rows.sort(key=lambda x: x[0], reverse=True)
    total = len(rows)
    safe_size = max(1, min(page_size, 100))
    total_pages = max(1, (total + safe_size - 1) // safe_size)
    safe_page = max(1, min(page, total_pages))
    start = (safe_page - 1) * safe_size

    return AdminDrivesListResponse(
        items=[i for _, i in rows[start : start + safe_size]],
        total=total,
        page=safe_page,
        page_size=safe_size,
        total_pages=total_pages,
    )


async def get_admin_placement_activities(
    db: AsyncIOMotorDatabase,
    *,
    category: str = "all",
    college_id: str = "",
    limit: int = 30,
) -> AdminPlacementActivitiesResponse:
    cf = (college_id or "").strip().lower()
    cat_f = (category or "all").strip().lower()
    records: List[Tuple[datetime, AdminPlacementActivityRecord]] = []

    def _matches(doc: dict, cat: str) -> bool:
        if cat_f != "all" and cat_f != cat:
            return False
        if cf and cf != "all" and str(doc.get("college_id") or "").strip().lower() != cf:
            return False
        return True

    for d in await _find_all(getattr(db, "placement_drives", None)):
        if not _matches(d, "drive"):
            continue
        dt = _to_utc_dt(d.get("created_at") or d.get("drive_date")) or datetime.fromtimestamp(0, tz=timezone.utc)
        records.append((dt, AdminPlacementActivityRecord(
            id=f"drv-{d.get('_id')}",
            category="drive",
            title=str(d.get("title") or d.get("company_name") or "Placement Drive"),
            subtitle=str(d.get("company_name") or ""),
            college_name=str(d.get("college_name") or ""),
            status=str(d.get("status") or ""),
            timestamp=dt.isoformat(),
        )))

    for c in await _find_all(getattr(db, "companies", None)):
        if not _matches(c, "company"):
            continue
        dt = _to_utc_dt(c.get("created_at") or c.get("updated_at")) or datetime.fromtimestamp(0, tz=timezone.utc)
        records.append((dt, AdminPlacementActivityRecord(
            id=f"cmp-{c.get('_id')}",
            category="company",
            title=str(c.get("name") or "Company"),
            subtitle=str(c.get("industry") or c.get("location") or ""),
            college_name=str(c.get("college_name") or ""),
            status=str(c.get("status") or "Active"),
            timestamp=dt.isoformat(),
        )))

    for j in await _find_all(getattr(db, "jobs", None)):
        jtype = str(j.get("job_type") or j.get("type") or "").lower()
        cat = "internship" if "intern" in jtype else "job"
        if not _matches(j, cat):
            continue
        dt = _to_utc_dt(j.get("posted_at") or j.get("created_at")) or datetime.fromtimestamp(0, tz=timezone.utc)
        records.append((dt, AdminPlacementActivityRecord(
            id=f"job-{j.get('_id')}",
            category=cat,  # type: ignore[arg-type]
            title=str(j.get("title") or "Opportunity"),
            subtitle=str(j.get("company_name") or j.get("company") or ""),
            college_name=str(j.get("college_name") or ""),
            status="Active" if j.get("is_active", True) else "Closed",
            timestamp=dt.isoformat(),
        )))

    for iv in await _find_all(getattr(db, "placement_interviews", None)):
        if not _matches(iv, "interview"):
            continue
        dt = _to_utc_dt(iv.get("created_at") or iv.get("interview_date")) or datetime.fromtimestamp(0, tz=timezone.utc)
        records.append((dt, AdminPlacementActivityRecord(
            id=f"int-{iv.get('_id')}",
            category="interview",
            title=str(iv.get("title") or iv.get("round_name") or "Interview Session"),
            subtitle=str(iv.get("company_name") or ""),
            college_name=str(iv.get("college_name") or ""),
            status=str(iv.get("status") or "Scheduled"),
            timestamp=dt.isoformat(),
        )))

    for an in await _find_all(getattr(db, "placement_announcements", None)):
        if not _matches(an, "announcement"):
            continue
        dt = _to_utc_dt(an.get("published_at") or an.get("created_at")) or datetime.fromtimestamp(0, tz=timezone.utc)
        records.append((dt, AdminPlacementActivityRecord(
            id=f"ann-{an.get('_id')}",
            category="announcement",
            title=str(an.get("title") or "Announcement"),
            subtitle=str(an.get("category") or ""),
            college_name=str(an.get("college_name") or ""),
            status=str(an.get("status") or "published"),
            timestamp=dt.isoformat(),
        )))

    records.sort(key=lambda x: x[0], reverse=True)
    safe_limit = max(1, min(limit, 100))
    return AdminPlacementActivitiesResponse(
        items=[r for _, r in records[:safe_limit]],
        total=len(records),
    )


async def get_admin_placement_statistics(db: AsyncIOMotorDatabase) -> AdminPlacementStatisticsResponse:
    cmap = await _build_colleges_map(db)
    college_activity = [
        NamedCountPoint(name=c["college_name"][:26], value=c["total_drives"], secondary=c["total_offers"])
        for c in sorted(cmap.values(), key=lambda x: x["total_drives"] + x["total_offers"], reverse=True)[:10]
    ]

    drives = await _find_all(getattr(db, "placement_drives", None))
    by_year: Dict[str, int] = defaultdict(int)
    by_company: Dict[str, int] = defaultdict(int)
    for d in drives:
        yr = str(d.get("academic_year") or "Unspecified").strip()
        by_year[yr] += 1
        comp = str(d.get("company_name") or "Unknown").strip()
        by_company[comp] += 1

    drives_by_year = [NamedCountPoint(name=k, value=v) for k, v in sorted(by_year.items())]
    company_participation = [
        NamedCountPoint(name=k[:24], value=v)
        for k, v in sorted(by_company.items(), key=lambda x: -x[1])[:8]
    ]

    regs = await _find_all(getattr(db, "placement_drive_registrations", None), {}, {"application_status": 1, "status": 1})
    part_counts: Dict[str, int] = defaultdict(int)
    for r in regs:
        st = str(r.get("application_status") or r.get("status") or "Registered").strip().title()
        part_counts[st] += 1
    student_participation = [NamedCountPoint(name=k, value=v) for k, v in sorted(part_counts.items(), key=lambda x: -x[1])]

    offers = await _find_all(getattr(db, "placement_offers", None), {}, {"academic_year": 1, "status": 1})
    offer_by_year: Dict[str, int] = defaultdict(int)
    for o in offers:
        yr = str(o.get("academic_year") or "Unspecified").strip()
        offer_by_year[yr] += 1
    offer_statistics = [NamedCountPoint(name=k, value=v) for k, v in sorted(offer_by_year.items())]

    return AdminPlacementStatisticsResponse(
        college_activity=college_activity,
        drives_by_year=drives_by_year,
        company_participation=company_participation,
        student_participation=student_participation,
        offer_statistics=offer_statistics,
    )
