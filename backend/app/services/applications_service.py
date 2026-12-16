"""
app/services/applications_service.py
------------------------------------
Business logic for the Student Application Tracking Module.
Operates directly on the canonical `db.applications`, `db.jobs`, `db.resumes`,
and `db.notifications` collections with strict per-student `user_id` isolation.
"""
from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from bson import ObjectId
from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.schemas.applications import (
    APPLICATION_PIPELINE_STAGES,
    ApplicationCreate,
    ApplicationInterviewCreate,
    ApplicationInterviewItem,
    ApplicationInterviewUpdate,
    ApplicationOut,
    ApplicationReminderCreate,
    ApplicationReminderItem,
    ApplicationReminderUpdate,
    ApplicationsAnalyticsResponse,
    ApplicationsListResponse,
    ApplicationTimelineEntry,
    ApplicationUpdate,
    MonthlyActivityItem,
    SaveJobToTrackerPayload,
    StatusCountItem,
    UpcomingInterviewItem,
    UpcomingReminderItem,
)
from app.services.placement_students_service import belongs_to_college

_LEGACY_STATUS_MAP = {
    "interviewing": "Interview Scheduled",
    "offer": "Selected",
    "shortlist": "Shortlisted",
}


def _iso_str(val: Any) -> str:
    if isinstance(val, datetime):
        return val.isoformat()
    if isinstance(val, date):
        return val.isoformat()
    return str(val or "")


def _resolve_oid(raw_id: str, label: str = "Application") -> ObjectId:
    try:
        return ObjectId(raw_id)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {label} ID format.",
        )


def normalize_app_status(raw: Optional[str], default: str = "Applied") -> str:
    cleaned = str(raw or "").strip()
    if not cleaned:
        return default
    mapped = _LEGACY_STATUS_MAP.get(cleaned.lower())
    if mapped:
        return mapped
    for stage in APPLICATION_PIPELINE_STAGES:
        if stage.lower() == cleaned.lower():
            return stage
    return default


def normalize_app_type(raw: Optional[str]) -> str:
    cleaned = str(raw or "").strip().lower()
    if "intern" in cleaned:
        return "Internship"
    return "Job"


def _parse_date_str(raw: Optional[str]) -> Optional[date]:
    if not raw:
        return None
    s = str(raw).strip()[:10]
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


def _applied_dt_from_input(applied_date_str: Optional[str], fallback: datetime) -> Tuple[str, datetime]:
    parsed = _parse_date_str(applied_date_str)
    if parsed:
        dt = datetime(parsed.year, parsed.month, parsed.day, 12, 0, tzinfo=timezone.utc)
        return parsed.isoformat(), dt
    return fallback.date().isoformat(), fallback


def _safe_url_str(val: Optional[str]) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    if s.startswith(("http://", "https://")):
        return s
    return f"https://{s}"


async def _load_user_resumes_map(db: AsyncIOMotorDatabase, user_id: str) -> Tuple[Dict[str, str], List[dict]]:
    resumes_list: List[dict] = []
    resumes_map: Dict[str, str] = {}
    cursor = db.resumes.find({"user_id": user_id}).sort("updated_at", -1)
    async for r in cursor:
        rid = str(r["_id"])
        title = str(r.get("title") or r.get("original_filename") or "Resume")
        resumes_map[rid] = title
        resumes_list.append({
            "id": rid,
            "title": title,
            "is_approved": bool(r.get("phase2_approved", False)),
            "ats_score": r.get("ats_score"),
        })
    return resumes_map, resumes_list


def _hydrate_application_out(
    doc: Dict[str, Any],
    jobs_map: Optional[Dict[str, Dict[str, Any]]] = None,
    resumes_map: Optional[Dict[str, str]] = None,
) -> ApplicationOut:
    job_id = str(doc["job_id"]) if doc.get("job_id") else None
    job_doc = (jobs_map or {}).get(job_id or "", {}) if job_id else {}

    resume_id = str(doc["resume_id"]) if doc.get("resume_id") else None
    resume_used = str(doc.get("resume_used") or "").strip()
    if not resume_used and resume_id and resumes_map:
        resume_used = resumes_map.get(resume_id, "")

    now_iso = _iso_str(doc.get("updated_at") or doc.get("applied_at") or doc.get("created_at"))
    applied_raw = doc.get("applied_date") or doc.get("applied_at") or doc.get("created_at")
    applied_date_str = _iso_str(applied_raw)[:10]

    canonical_status = normalize_app_status(doc.get("status"), default="Applied")
    app_type = normalize_app_type(doc.get("application_type") or job_doc.get("job_type") or job_doc.get("opportunity_type"))

    history_items: List[ApplicationTimelineEntry] = []
    for h in doc.get("status_history") or []:
        history_items.append(
            ApplicationTimelineEntry(
                id=str(h.get("id") or uuid.uuid4().hex[:8]),
                status=normalize_app_status(h.get("status"), default=canonical_status),
                previous_status=(
                    normalize_app_status(h.get("previous_status"))
                    if h.get("previous_status")
                    else None
                ),
                note=str(h.get("note") or ""),
                changed_by=str(h.get("changed_by") or "Student"),
                changed_at=_iso_str(h.get("changed_at") or now_iso),
            )
        )
    if not history_items:
        history_items.append(
            ApplicationTimelineEntry(
                id="initial",
                status=canonical_status,
                previous_status=None,
                note=str(doc.get("notes") or "Application tracked"),
                changed_by="Student",
                changed_at=_iso_str(doc.get("applied_at") or doc.get("created_at") or now_iso),
            )
        )

    today_str = datetime.now(timezone.utc).date().isoformat()
    interviews_out: List[ApplicationInterviewItem] = []
    upcoming_iv_dates: List[str] = []
    for iv in doc.get("interviews") or []:
        iv_date = str(iv.get("interview_date") or "")[:10]
        iv_status = str(iv.get("status") or "scheduled")
        if iv_status not in ("scheduled", "completed", "cancelled"):
            iv_status = "scheduled"
        if iv_status == "scheduled" and iv_date >= today_str:
            upcoming_iv_dates.append(iv_date)
        interviews_out.append(
            ApplicationInterviewItem(
                id=str(iv.get("id") or uuid.uuid4().hex[:8]),
                round_name=str(iv.get("round_name") or "Interview Round"),
                interview_date=iv_date,
                interview_time=str(iv.get("interview_time") or ""),
                meeting_link=str(iv.get("meeting_link") or ""),
                location_or_mode=str(iv.get("location_or_mode") or "Online"),
                prep_notes=str(iv.get("prep_notes") or ""),
                status=iv_status,  # type: ignore[arg-type]
                reminder_enabled=bool(iv.get("reminder_enabled", True)),
                notification_sent=bool(iv.get("notification_sent", False)),
                created_at=_iso_str(iv.get("created_at") or now_iso),
            )
        )

    reminders_out: List[ApplicationReminderItem] = []
    pending_rem_count = 0
    for rem in doc.get("reminders") or []:
        completed = bool(rem.get("is_completed", False))
        if not completed:
            pending_rem_count += 1
        rem_type = str(rem.get("reminder_type") or "follow_up")
        if rem_type not in ("follow_up", "interview", "deadline", "custom"):
            rem_type = "follow_up"
        reminders_out.append(
            ApplicationReminderItem(
                id=str(rem.get("id") or uuid.uuid4().hex[:8]),
                title=str(rem.get("title") or "Follow-up Reminder"),
                remind_date=str(rem.get("remind_date") or "")[:10],
                remind_time=str(rem.get("remind_time") or ""),
                reminder_type=rem_type,  # type: ignore[arg-type]
                note=str(rem.get("note") or ""),
                is_completed=completed,
                notification_sent=bool(rem.get("notification_sent", False)),
                created_at=_iso_str(rem.get("created_at") or now_iso),
            )
        )

    next_iv = min(upcoming_iv_dates) if upcoming_iv_dates else None

    return ApplicationOut(
        id=str(doc["_id"]),
        user_id=str(doc.get("user_id") or ""),
        job_id=job_id,
        company_name=str(doc.get("company_name") or job_doc.get("company_name") or "Unknown Company"),
        job_title=str(doc.get("job_title") or job_doc.get("title") or "Role"),
        job_description=str(doc.get("job_description") or job_doc.get("description") or ""),
        application_type=app_type,
        company_website=str(doc.get("company_website") or ""),
        application_url=str(doc.get("application_url") or job_doc.get("external_url") or ""),
        applied_date=applied_date_str,
        status=canonical_status,
        location=str(doc.get("location") or job_doc.get("location") or ""),
        salary=str(doc.get("salary") or job_doc.get("stipend") or job_doc.get("salary") or ""),
        resume_id=resume_id,
        resume_used=resume_used,
        notes=str(doc.get("notes") or ""),
        source=str(doc.get("source") or ("campus_placement" if job_doc.get("college_id") else ("bimba_jobs" if job_id else "manual"))),
        rejection_reason=str(doc.get("rejection_reason") or ""),
        status_history=history_items,
        interviews=interviews_out,
        reminders=reminders_out,
        next_interview_date=next_iv,
        pending_reminders_count=pending_rem_count,
        created_at=_iso_str(doc.get("created_at") or doc.get("applied_at") or now_iso),
        updated_at=now_iso,
    )


async def _load_jobs_map_for_apps(db: AsyncIOMotorDatabase, app_docs: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    oids: List[ObjectId] = []
    for a in app_docs:
        jid = a.get("job_id")
        if jid:
            try:
                oids.append(ObjectId(str(jid)))
            except Exception:
                continue
    out: Dict[str, Dict[str, Any]] = {}
    if not oids:
        return out
    async for j in db.jobs.find({"_id": {"$in": oids}}):
        out[str(j["_id"])] = j
    return out


async def _get_owned_app_doc(
    db: AsyncIOMotorDatabase,
    user_id: str,
    application_id: str,
) -> Dict[str, Any]:
    oid = _resolve_oid(application_id, "Application")
    doc = await db.applications.find_one({"_id": oid, "user_id": user_id})
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Application not found.",
        )
    return doc


async def list_student_applications(
    db: AsyncIOMotorDatabase,
    user_id: str,
    search: str = "",
    status_filter: str = "all",
    app_type: str = "all",
    sort_by: str = "applied_date",
    sort_order: str = "desc",
    page: int = 1,
    page_size: int = 20,
) -> ApplicationsListResponse:
    raw_docs = [a async for a in db.applications.find({"user_id": user_id})]
    jobs_map = await _load_jobs_map_for_apps(db, raw_docs)
    resumes_map, resumes_list = await _load_user_resumes_map(db, user_id)

    hydrated = [_hydrate_application_out(d, jobs_map=jobs_map, resumes_map=resumes_map) for d in raw_docs]

    q = (search or "").strip().lower()
    st_filter = (status_filter or "all").strip()
    t_filter = (app_type or "all").strip()

    filtered: List[ApplicationOut] = []
    for item in hydrated:
        if st_filter and st_filter.lower() != "all":
            if item.status.lower() != normalize_app_status(st_filter, default=st_filter).lower():
                continue
        if t_filter and t_filter.lower() != "all":
            if item.application_type.lower() != t_filter.lower():
                continue
        if q:
            hay = f"{item.company_name} {item.job_title} {item.location} {item.notes} {item.status} {item.resume_used}".lower()
            if q not in hay:
                continue
        filtered.append(item)

    reverse = (sort_order or "desc").lower() != "asc"
    stage_order = {s: idx for idx, s in enumerate(APPLICATION_PIPELINE_STAGES)}

    if sort_by == "status":
        filtered.sort(key=lambda x: (stage_order.get(x.status, 99), x.applied_date), reverse=reverse)
    elif sort_by == "company":
        filtered.sort(key=lambda x: x.company_name.lower(), reverse=reverse)
    elif sort_by == "updated_at":
        filtered.sort(key=lambda x: x.updated_at, reverse=reverse)
    else:
        filtered.sort(key=lambda x: (x.applied_date, x.updated_at), reverse=reverse)

    total = len(filtered)
    safe_ps = max(1, min(page_size, 100))
    total_pages = max(1, (total + safe_ps - 1) // safe_ps)
    safe_page = max(1, min(page, total_pages))
    start = (safe_page - 1) * safe_ps
    paged_items = filtered[start : start + safe_ps]

    return ApplicationsListResponse(
        total=total,
        page=safe_page,
        page_size=safe_ps,
        total_pages=total_pages,
        items=paged_items,
        resumes=resumes_list,
    )


async def get_student_application(
    db: AsyncIOMotorDatabase,
    user_id: str,
    application_id: str,
) -> ApplicationOut:
    doc = await _get_owned_app_doc(db, user_id, application_id)
    jobs_map = await _load_jobs_map_for_apps(db, [doc])
    resumes_map, _ = await _load_user_resumes_map(db, user_id)
    return _hydrate_application_out(doc, jobs_map=jobs_map, resumes_map=resumes_map)


async def create_student_application(
    db: AsyncIOMotorDatabase,
    user_id: str,
    payload: ApplicationCreate,
) -> ApplicationOut:
    now = datetime.now(timezone.utc)
    applied_date_str, applied_dt = _applied_dt_from_input(payload.applied_date, now)
    resumes_map, _ = await _load_user_resumes_map(db, user_id)

    resume_id = (payload.resume_id or "").strip() or None
    resume_used = (payload.resume_used or "").strip()
    if resume_id and not resume_used:
        resume_used = resumes_map.get(resume_id, "")

    canonical_status = normalize_app_status(payload.status, default="Applied")
    history_entry = {
        "id": uuid.uuid4().hex[:10],
        "status": canonical_status,
        "previous_status": None,
        "note": payload.notes.strip() or f"Application added with status '{canonical_status}'",
        "changed_by": "Student",
        "changed_at": now,
    }

    job_id = (payload.job_id or "").strip() or None
    if job_id:
        existing = await db.applications.find_one({"user_id": user_id, "job_id": job_id})
        if existing:
            return await get_student_application(db, user_id, str(existing["_id"]))

    doc: Dict[str, Any] = {
        "user_id": user_id,
        "job_id": job_id,
        "company_name": payload.company_name.strip(),
        "job_title": payload.job_title.strip(),
        "job_description": payload.job_description.strip(),
        "application_type": normalize_app_type(payload.application_type),
        "company_website": _safe_url_str(payload.company_website),
        "application_url": _safe_url_str(payload.application_url),
        "applied_date": applied_date_str,
        "applied_at": applied_dt,
        "status": canonical_status,
        "location": payload.location.strip(),
        "salary": payload.salary.strip(),
        "resume_id": resume_id,
        "resume_used": resume_used,
        "notes": payload.notes.strip(),
        "source": "bimba_jobs" if job_id else "manual",
        "status_history": [history_entry],
        "interviews": [],
        "reminders": [],
        "created_at": now,
        "updated_at": now,
    }
    res = await db.applications.insert_one(doc)
    doc["_id"] = res.inserted_id
    return _hydrate_application_out(doc, resumes_map=resumes_map)


async def save_job_to_tracker(
    db: AsyncIOMotorDatabase,
    user_id: str,
    current_user: Dict[str, Any],
    job_id: str,
    payload: SaveJobToTrackerPayload,
) -> ApplicationOut:
    job_oid = _resolve_oid(job_id, "Job")
    job_doc = await db.jobs.find_one({"_id": job_oid})
    if not job_doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    if job_doc.get("college_id"):
        stu_profile = await db.user_profiles.find_one({"user_id": user_id}) or {}
        stu_cid = str(current_user.get("college_id") or stu_profile.get("college_id") or "").strip()
        stu_cname = str(current_user.get("college_name") or stu_profile.get("college") or "").strip()
        if not belongs_to_college(
            stu_cid,
            stu_cname,
            str(job_doc.get("college_id") or ""),
            str(job_doc.get("college_name") or ""),
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This campus opportunity belongs to another institution.",
            )

    existing = await db.applications.find_one({"user_id": user_id, "job_id": job_id})
    now = datetime.now(timezone.utc)
    target_status = normalize_app_status(payload.status, default="Interested")
    resumes_map, _ = await _load_user_resumes_map(db, user_id)
    resume_id = (payload.resume_id or "").strip() or None
    resume_used = resumes_map.get(resume_id or "", "") if resume_id else ""

    if existing:
        updates: Dict[str, Any] = {"updated_at": now}
        prev_status = normalize_app_status(existing.get("status"), default="Applied")
        if payload.notes.strip():
            updates["notes"] = payload.notes.strip()
        if resume_id:
            updates["resume_id"] = resume_id
            updates["resume_used"] = resume_used
        history = list(existing.get("status_history") or [])
        if target_status != prev_status:
            updates["status"] = target_status
            history.append({
                "id": uuid.uuid4().hex[:10],
                "status": target_status,
                "previous_status": prev_status,
                "note": payload.notes.strip() or f"Updated from Bimba Jobs to '{target_status}'",
                "changed_by": "Student",
                "changed_at": now,
            })
            updates["status_history"] = history
        await db.applications.update_one({"_id": existing["_id"]}, {"$set": updates})
        return await get_student_application(db, user_id, str(existing["_id"]))

    app_type = normalize_app_type(job_doc.get("opportunity_type") or job_doc.get("job_type"))
    company_website = ""
    if job_doc.get("company_id"):
        try:
            comp_doc = await db.companies.find_one({"_id": ObjectId(str(job_doc["company_id"]))})
            if comp_doc:
                company_website = str(comp_doc.get("website") or "")
        except Exception:
            pass

    app_url = str(job_doc.get("external_url") or job_doc.get("original_listing_url") or "")
    salary_str = str(job_doc.get("stipend") or job_doc.get("salary") or "").strip()

    doc: Dict[str, Any] = {
        "user_id": user_id,
        "job_id": job_id,
        "company_name": str(job_doc.get("company_name") or "Company"),
        "job_title": str(job_doc.get("title") or "Role"),
        "job_description": str(job_doc.get("description") or ""),
        "application_type": app_type,
        "company_website": _safe_url_str(company_website),
        "application_url": _safe_url_str(app_url),
        "applied_date": now.date().isoformat(),
        "applied_at": now,
        "status": target_status,
        "location": str(job_doc.get("location") or ""),
        "salary": salary_str,
        "resume_id": resume_id,
        "resume_used": resume_used,
        "notes": payload.notes.strip(),
        "source": "campus_placement" if job_doc.get("college_id") else "bimba_jobs",
        "status_history": [
            {
                "id": uuid.uuid4().hex[:10],
                "status": target_status,
                "previous_status": None,
                "note": payload.notes.strip() or f"Saved from Bimba AI Jobs ({target_status})",
                "changed_by": "Student",
                "changed_at": now,
            }
        ],
        "interviews": [],
        "reminders": [],
        "created_at": now,
        "updated_at": now,
    }
    res = await db.applications.insert_one(doc)
    doc["_id"] = res.inserted_id
    return _hydrate_application_out(doc, jobs_map={job_id: job_doc}, resumes_map=resumes_map)


async def update_student_application(
    db: AsyncIOMotorDatabase,
    user_id: str,
    application_id: str,
    payload: ApplicationUpdate,
) -> ApplicationOut:
    existing = await _get_owned_app_doc(db, user_id, application_id)
    now = datetime.now(timezone.utc)
    updates: Dict[str, Any] = {"updated_at": now}
    resumes_map, _ = await _load_user_resumes_map(db, user_id)

    if payload.company_name is not None:
        updates["company_name"] = payload.company_name.strip()
    if payload.job_title is not None:
        updates["job_title"] = payload.job_title.strip()
    if payload.job_description is not None:
        updates["job_description"] = payload.job_description.strip()
    if payload.application_type is not None:
        updates["application_type"] = normalize_app_type(payload.application_type)
    if payload.company_website is not None:
        updates["company_website"] = _safe_url_str(payload.company_website)
    if payload.application_url is not None:
        updates["application_url"] = _safe_url_str(payload.application_url)
    if payload.applied_date is not None:
        d_str, d_dt = _applied_dt_from_input(payload.applied_date, now)
        updates["applied_date"] = d_str
        updates["applied_at"] = d_dt
    if payload.location is not None:
        updates["location"] = payload.location.strip()
    if payload.salary is not None:
        updates["salary"] = payload.salary.strip()
    if payload.resume_id is not None:
        rid = payload.resume_id.strip() or None
        updates["resume_id"] = rid
        if payload.resume_used is None:
            updates["resume_used"] = resumes_map.get(rid or "", "") if rid else ""
    if payload.resume_used is not None:
        updates["resume_used"] = payload.resume_used.strip()
    if payload.notes is not None:
        updates["notes"] = payload.notes.strip()

    if payload.status is not None:
        prev_status = normalize_app_status(existing.get("status"), default="Applied")
        next_status = normalize_app_status(payload.status, default=prev_status)
        if next_status != prev_status:
            updates["status"] = next_status
            history = list(existing.get("status_history") or [])
            if not history:
                history.append({
                    "id": "initial",
                    "status": prev_status,
                    "previous_status": None,
                    "note": str(existing.get("notes") or "Initial stage"),
                    "changed_by": "Student",
                    "changed_at": existing.get("applied_at") or existing.get("created_at") or now,
                })
            history.append({
                "id": uuid.uuid4().hex[:10],
                "status": next_status,
                "previous_status": prev_status,
                "note": (payload.notes.strip() if payload.notes is not None else "") or f"Stage updated to '{next_status}'",
                "changed_by": "Student",
                "changed_at": now,
            })
            updates["status_history"] = history

    await db.applications.update_one({"_id": existing["_id"]}, {"$set": updates})
    return await get_student_application(db, user_id, application_id)


async def change_application_status(
    db: AsyncIOMotorDatabase,
    user_id: str,
    application_id: str,
    new_status: str,
    note: str = "",
) -> ApplicationOut:
    existing = await _get_owned_app_doc(db, user_id, application_id)
    now = datetime.now(timezone.utc)
    prev_status = normalize_app_status(existing.get("status"), default="Applied")
    canonical_status = normalize_app_status(new_status, default=prev_status)

    history = list(existing.get("status_history") or [])
    if not history:
        history.append({
            "id": "initial",
            "status": prev_status,
            "previous_status": None,
            "note": str(existing.get("notes") or "Initial stage"),
            "changed_by": "Student",
            "changed_at": existing.get("applied_at") or existing.get("created_at") or now,
        })

    history.append({
        "id": uuid.uuid4().hex[:10],
        "status": canonical_status,
        "previous_status": prev_status,
        "note": note.strip() or f"Moved from '{prev_status}' to '{canonical_status}'",
        "changed_by": "Student",
        "changed_at": now,
    })

    updates: Dict[str, Any] = {
        "status": canonical_status,
        "status_history": history,
        "updated_at": now,
    }
    if note.strip() and not str(existing.get("notes") or "").strip():
        updates["notes"] = note.strip()

    await db.applications.update_one({"_id": existing["_id"]}, {"$set": updates})
    return await get_student_application(db, user_id, application_id)


async def delete_student_application(
    db: AsyncIOMotorDatabase,
    user_id: str,
    application_id: str,
) -> dict:
    existing = await _get_owned_app_doc(db, user_id, application_id)
    await db.applications.delete_one({"_id": existing["_id"], "user_id": user_id})
    return {"deleted": True, "id": application_id}


async def _create_app_notification(
    db: AsyncIOMotorDatabase,
    user_id: str,
    application_id: str,
    title: str,
    message: str,
    category: str = "reminder",
) -> None:
    await db.notifications.insert_one({
        "user_id": user_id,
        "application_id": application_id,
        "category": category,
        "title": title,
        "message": message,
        "is_read": False,
        "created_at": datetime.now(timezone.utc),
    })


async def dispatch_due_application_notifications(
    db: AsyncIOMotorDatabase,
    user_id: str,
) -> int:
    """
    Create real notifications in `db.notifications` for upcoming interviews or follow-up
    reminders occurring within the next 48 hours that have not been notified yet.
    """
    today = datetime.now(timezone.utc).date()
    horizon = today + timedelta(days=2)
    dispatched = 0

    async for app_doc in db.applications.find({"user_id": user_id}):
        app_id = str(app_doc["_id"])
        cname = str(app_doc.get("company_name") or "Company")
        jtitle = str(app_doc.get("job_title") or "Role")
        changed = False

        interviews = list(app_doc.get("interviews") or [])
        for iv in interviews:
            if iv.get("status", "scheduled") == "scheduled" and iv.get("reminder_enabled", True) and not iv.get("notification_sent", False):
                iv_date = _parse_date_str(iv.get("interview_date"))
                if iv_date and today <= iv_date <= horizon:
                    time_txt = f" at {iv['interview_time']}" if iv.get("interview_time") else ""
                    await _create_app_notification(
                        db,
                        user_id,
                        app_id,
                        title=f"Upcoming Interview: {cname} ({jtitle})",
                        message=f"{iv.get('round_name') or 'Interview'} scheduled for {iv_date.isoformat()}{time_txt}.",
                        category="interview",
                    )
                    iv["notification_sent"] = True
                    changed = True
                    dispatched += 1

        reminders = list(app_doc.get("reminders") or [])
        for rem in reminders:
            if not rem.get("is_completed", False) and not rem.get("notification_sent", False):
                r_date = _parse_date_str(rem.get("remind_date"))
                if r_date and r_date <= horizon:
                    time_txt = f" ({rem['remind_time']})" if rem.get("remind_time") else ""
                    await _create_app_notification(
                        db,
                        user_id,
                        app_id,
                        title=f"Reminder: {rem.get('title') or 'Follow-up'} — {cname}",
                        message=f"{jtitle} • Due {r_date.isoformat()}{time_txt}. {rem.get('note') or ''}".strip(),
                        category="reminder",
                    )
                    rem["notification_sent"] = True
                    changed = True
                    dispatched += 1

        if changed:
            await db.applications.update_one(
                {"_id": app_doc["_id"]},
                {"$set": {"interviews": interviews, "reminders": reminders}},
            )

    return dispatched


async def add_application_interview(
    db: AsyncIOMotorDatabase,
    user_id: str,
    application_id: str,
    payload: ApplicationInterviewCreate,
) -> ApplicationOut:
    existing = await _get_owned_app_doc(db, user_id, application_id)
    now = datetime.now(timezone.utc)
    parsed_date = _parse_date_str(payload.interview_date)
    if not parsed_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide a valid interview_date in YYYY-MM-DD format.",
        )

    interviews = list(existing.get("interviews") or [])
    new_iv = {
        "id": uuid.uuid4().hex[:10],
        "round_name": payload.round_name.strip(),
        "interview_date": parsed_date.isoformat(),
        "interview_time": payload.interview_time.strip(),
        "meeting_link": _safe_url_str(payload.meeting_link),
        "location_or_mode": payload.location_or_mode.strip() or "Online",
        "prep_notes": payload.prep_notes.strip(),
        "status": "scheduled",
        "reminder_enabled": bool(payload.reminder_enabled),
        "notification_sent": False,
        "created_at": now,
    }
    interviews.append(new_iv)

    updates: Dict[str, Any] = {"interviews": interviews, "updated_at": now}
    prev_status = normalize_app_status(existing.get("status"), default="Applied")
    history = list(existing.get("status_history") or [])
    if prev_status in ("Interested", "Applied", "Under Review", "Shortlisted", "Assessment"):
        updates["status"] = "Interview Scheduled"
        history.append({
            "id": uuid.uuid4().hex[:10],
            "status": "Interview Scheduled",
            "previous_status": prev_status,
            "note": f"Scheduled {new_iv['round_name']} on {parsed_date.isoformat()}",
            "changed_by": "Student",
            "changed_at": now,
        })
        updates["status_history"] = history

    await db.applications.update_one({"_id": existing["_id"]}, {"$set": updates})
    await dispatch_due_application_notifications(db, user_id)
    return await get_student_application(db, user_id, application_id)


async def update_application_interview(
    db: AsyncIOMotorDatabase,
    user_id: str,
    application_id: str,
    interview_id: str,
    payload: ApplicationInterviewUpdate,
) -> ApplicationOut:
    existing = await _get_owned_app_doc(db, user_id, application_id)
    interviews = list(existing.get("interviews") or [])
    target = next((iv for iv in interviews if str(iv.get("id")) == interview_id), None)
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interview entry not found.")

    if payload.round_name is not None:
        target["round_name"] = payload.round_name.strip()
    if payload.interview_date is not None:
        parsed_date = _parse_date_str(payload.interview_date)
        if not parsed_date:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid interview_date format.")
        target["interview_date"] = parsed_date.isoformat()
        target["notification_sent"] = False
    if payload.interview_time is not None:
        target["interview_time"] = payload.interview_time.strip()
    if payload.meeting_link is not None:
        target["meeting_link"] = _safe_url_str(payload.meeting_link)
    if payload.location_or_mode is not None:
        target["location_or_mode"] = payload.location_or_mode.strip()
    if payload.prep_notes is not None:
        target["prep_notes"] = payload.prep_notes.strip()
    if payload.status is not None:
        target["status"] = payload.status
    if payload.reminder_enabled is not None:
        target["reminder_enabled"] = payload.reminder_enabled

    await db.applications.update_one(
        {"_id": existing["_id"]},
        {"$set": {"interviews": interviews, "updated_at": datetime.now(timezone.utc)}},
    )
    await dispatch_due_application_notifications(db, user_id)
    return await get_student_application(db, user_id, application_id)


async def delete_application_interview(
    db: AsyncIOMotorDatabase,
    user_id: str,
    application_id: str,
    interview_id: str,
) -> ApplicationOut:
    existing = await _get_owned_app_doc(db, user_id, application_id)
    interviews = [iv for iv in (existing.get("interviews") or []) if str(iv.get("id")) != interview_id]
    await db.applications.update_one(
        {"_id": existing["_id"]},
        {"$set": {"interviews": interviews, "updated_at": datetime.now(timezone.utc)}},
    )
    return await get_student_application(db, user_id, application_id)


async def add_application_reminder(
    db: AsyncIOMotorDatabase,
    user_id: str,
    application_id: str,
    payload: ApplicationReminderCreate,
) -> ApplicationOut:
    existing = await _get_owned_app_doc(db, user_id, application_id)
    parsed_date = _parse_date_str(payload.remind_date)
    if not parsed_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide a valid remind_date in YYYY-MM-DD format.",
        )

    now = datetime.now(timezone.utc)
    reminders = list(existing.get("reminders") or [])
    new_rem = {
        "id": uuid.uuid4().hex[:10],
        "title": payload.title.strip(),
        "remind_date": parsed_date.isoformat(),
        "remind_time": payload.remind_time.strip(),
        "reminder_type": payload.reminder_type,
        "note": payload.note.strip(),
        "is_completed": False,
        "notification_sent": False,
        "created_at": now,
    }
    reminders.append(new_rem)
    await db.applications.update_one(
        {"_id": existing["_id"]},
        {"$set": {"reminders": reminders, "updated_at": now}},
    )
    await dispatch_due_application_notifications(db, user_id)
    return await get_student_application(db, user_id, application_id)


async def update_application_reminder(
    db: AsyncIOMotorDatabase,
    user_id: str,
    application_id: str,
    reminder_id: str,
    payload: ApplicationReminderUpdate,
) -> ApplicationOut:
    existing = await _get_owned_app_doc(db, user_id, application_id)
    reminders = list(existing.get("reminders") or [])
    target = next((r for r in reminders if str(r.get("id")) == reminder_id), None)
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reminder not found.")

    if payload.title is not None:
        target["title"] = payload.title.strip()
    if payload.remind_date is not None:
        parsed_date = _parse_date_str(payload.remind_date)
        if not parsed_date:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid remind_date format.")
        target["remind_date"] = parsed_date.isoformat()
        target["notification_sent"] = False
    if payload.remind_time is not None:
        target["remind_time"] = payload.remind_time.strip()
    if payload.note is not None:
        target["note"] = payload.note.strip()
    if payload.is_completed is not None:
        target["is_completed"] = payload.is_completed

    await db.applications.update_one(
        {"_id": existing["_id"]},
        {"$set": {"reminders": reminders, "updated_at": datetime.now(timezone.utc)}},
    )
    return await get_student_application(db, user_id, application_id)


async def delete_application_reminder(
    db: AsyncIOMotorDatabase,
    user_id: str,
    application_id: str,
    reminder_id: str,
) -> ApplicationOut:
    existing = await _get_owned_app_doc(db, user_id, application_id)
    reminders = [r for r in (existing.get("reminders") or []) if str(r.get("id")) != reminder_id]
    await db.applications.update_one(
        {"_id": existing["_id"]},
        {"$set": {"reminders": reminders, "updated_at": datetime.now(timezone.utc)}},
    )
    return await get_student_application(db, user_id, application_id)


async def compute_applications_analytics(
    db: AsyncIOMotorDatabase,
    user_id: str,
) -> ApplicationsAnalyticsResponse:
    dispatched = await dispatch_due_application_notifications(db, user_id)

    raw_docs = [a async for a in db.applications.find({"user_id": user_id})]
    jobs_map = await _load_jobs_map_for_apps(db, raw_docs)
    hydrated = [_hydrate_application_out(d, jobs_map=jobs_map) for d in raw_docs]

    counts_by_stage: Dict[str, int] = {stage: 0 for stage in APPLICATION_PIPELINE_STAGES}
    jobs_count = 0
    internships_count = 0
    month_buckets: Dict[str, Dict[str, int]] = defaultdict(lambda: {"count": 0, "jobs": 0, "internships": 0})
    upcoming_interviews: List[UpcomingInterviewItem] = []
    upcoming_reminders: List[UpcomingReminderItem] = []

    today_str = datetime.now(timezone.utc).date().isoformat()

    for item in hydrated:
        counts_by_stage[item.status] = counts_by_stage.get(item.status, 0) + 1
        if item.application_type == "Internship":
            internships_count += 1
        else:
            jobs_count += 1

        ym = (item.applied_date or "")[:7]
        if len(ym) == 7 and ym[4] == "-":
            month_buckets[ym]["count"] += 1
            if item.application_type == "Internship":
                month_buckets[ym]["internships"] += 1
            else:
                month_buckets[ym]["jobs"] += 1

        for iv in item.interviews:
            if iv.status == "scheduled" and iv.interview_date >= today_str:
                upcoming_interviews.append(
                    UpcomingInterviewItem(
                        application_id=item.id,
                        company_name=item.company_name,
                        job_title=item.job_title,
                        interview_id=iv.id,
                        round_name=iv.round_name,
                        interview_date=iv.interview_date,
                        interview_time=iv.interview_time,
                        meeting_link=iv.meeting_link,
                        location_or_mode=iv.location_or_mode,
                        prep_notes=iv.prep_notes,
                    )
                )

        for rem in item.reminders:
            if not rem.is_completed:
                upcoming_reminders.append(
                    UpcomingReminderItem(
                        application_id=item.id,
                        company_name=item.company_name,
                        job_title=item.job_title,
                        reminder_id=rem.id,
                        title=rem.title,
                        remind_date=rem.remind_date,
                        remind_time=rem.remind_time,
                        reminder_type=rem.reminder_type,
                        note=rem.note,
                    )
                )

    # Build chronological last 6 months (including any earlier real months present)
    now_dt = datetime.now(timezone.utc)
    recent_months: List[str] = []
    y, m = now_dt.year, now_dt.month
    for _ in range(6):
        recent_months.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    all_month_keys = sorted(set(recent_months) | set(month_buckets.keys()))
    monthly_activity: List[MonthlyActivityItem] = []
    for ym in all_month_keys[-12:]:
        try:
            dt_m = datetime.strptime(ym, "%Y-%m")
            lbl = dt_m.strftime("%b %Y")
        except ValueError:
            lbl = ym
        b = month_buckets[ym]
        monthly_activity.append(
            MonthlyActivityItem(
                month=ym,
                label=lbl,
                count=b["count"],
                jobs=b["jobs"],
                internships=b["internships"],
            )
        )

    upcoming_interviews.sort(key=lambda x: (x.interview_date, x.interview_time))
    upcoming_reminders.sort(key=lambda x: (x.remind_date, x.remind_time))

    status_distribution = [
        StatusCountItem(status=stage, count=counts_by_stage.get(stage, 0))
        for stage in APPLICATION_PIPELINE_STAGES
        if counts_by_stage.get(stage, 0) > 0
    ]

    return ApplicationsAnalyticsResponse(
        total_applications=len(hydrated),
        interested=counts_by_stage["Interested"],
        applied=counts_by_stage["Applied"],
        under_review=counts_by_stage["Under Review"],
        shortlisted=counts_by_stage["Shortlisted"],
        assessment=counts_by_stage["Assessment"],
        interview_scheduled=counts_by_stage["Interview Scheduled"],
        selected=counts_by_stage["Selected"],
        rejected=counts_by_stage["Rejected"],
        withdrawn=counts_by_stage["Withdrawn"],
        jobs_count=jobs_count,
        internships_count=internships_count,
        status_distribution=status_distribution,
        monthly_activity=monthly_activity,
        upcoming_interviews=upcoming_interviews[:12],
        upcoming_reminders=upcoming_reminders[:12],
        due_notifications_dispatched=dispatched,
    )
