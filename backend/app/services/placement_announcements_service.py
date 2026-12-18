"""
app/services/placement_announcements_service.py
-----------------------------------------------
Service layer for the Announcements Management Module
(`/placement/announcements` and `/announcements`).

Handles:
  - College-isolated announcement CRUD & audit history
  - Rich-text HTML sanitization
  - Timezone-aware auto-publishing of scheduled announcements & auto-expiration
  - 7 target audience modes + accurate recipient estimation
  - Deduplicated in-app notifications (`db.notifications` with `announcement_id`)
  - Read receipts, view counts, and mandatory "I Acknowledge" tracking
  - Secure PDF / DOCX / JPG / PNG attachments (Cloudinary + safe download fallback)
"""
from __future__ import annotations

import base64
import html
import logging
import math
import os
import re
import smtplib
import uuid
from datetime import datetime, timezone
from email.message import EmailMessage
from typing import Any, Dict, List, Optional, Set, Tuple

from bson import ObjectId
from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.schemas.placement_announcements import (
    ANNOUNCEMENT_PRIORITIES,
    PREDEFINED_ANNOUNCEMENT_CATEGORIES,
    AnnouncementAttachmentItem,
    AnnouncementAudienceEstimateResponse,
    AnnouncementAudiencePayload,
    AnnouncementCreatePayload,
    AnnouncementDashboardAnalytics,
    AnnouncementEngagementAnalyticsResponse,
    AnnouncementHistoryItem,
    AnnouncementOfficerDetailResponse,
    AnnouncementOfficerItem,
    AnnouncementOfficerListResponse,
    AnnouncementPublishActionPayload,
    AnnouncementRecipientRow,
    AnnouncementUpdatePayload,
    StudentAnnouncementItem,
    StudentAnnouncementsListResponse,
)
from app.services.placement_students_service import (
    belongs_to_college,
    extract_student_department,
    extract_student_usn,
)
from app.services.storage_service import upload_announcement_attachment

logger = logging.getLogger(__name__)

MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024  # 10 MB

ALLOWED_ATTACHMENT_MIMES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}


def _iso_str(val: Any) -> str:
    if isinstance(val, datetime):
        return val.astimezone(timezone.utc).isoformat() if val.tzinfo else val.replace(tzinfo=timezone.utc).isoformat()
    if val is not None and hasattr(val, "isoformat"):
        return str(val.isoformat())
    return str(val or "")


def _parse_utc_dt(raw: Any) -> Optional[datetime]:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw.astimezone(timezone.utc) if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    s = str(raw or "").strip()
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid ISO date/time format: '{s}'. Expected YYYY-MM-DDTHH:MM.",
        )


def _resolve_oid(raw_id: str, label: str = "Announcement") -> ObjectId:
    try:
        return ObjectId(raw_id)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid {label} ID.")


def sanitize_rich_html(raw_html: str) -> str:
    """Remove executable scripts, dangerous tags, inline JS handlers, and javascript: URIs."""
    text = str(raw_html or "").strip()
    if not text:
        return ""
    text = re.sub(r"<\s*(script|style|iframe|object|embed|form|input)[^>]*>.*?<\s*/\s*\1\s*>", "", text, flags=re.I | re.S)
    text = re.sub(r"<\s*(script|style|iframe|object|embed|form|input)[^>]*/?\s*>", "", text, flags=re.I)
    text = re.sub(r"\son[a-z]+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", "", text, flags=re.I)
    text = re.sub(r"(href|src)\s*=\s*(['\"])\s*(?:javascript|vbscript|data:text/html)[^'\"]*\2", r'\1="#"', text, flags=re.I)
    return text


def _make_history(action: str, actor: str, detail: str = "", now: Optional[datetime] = None) -> Dict[str, Any]:
    ts = (now or datetime.now(timezone.utc)).isoformat()
    return {
        "id": uuid.uuid4().hex[:10],
        "action": action,
        "actor": actor or "Placement Officer",
        "detail": detail,
        "timestamp": ts,
    }


def _default_academic_year() -> str:
    now = datetime.now(timezone.utc)
    start_yr = now.year if now.month >= 6 else now.year - 1
    return f"{start_yr}-{str(start_yr + 1)[-2:]}"


async def get_college_announcement_categories(db: AsyncIOMotorDatabase, college_id: str) -> List[str]:
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    custom = settings_doc.get("announcement_categories")
    if isinstance(custom, list) and custom:
        cleaned = [str(c).strip() for c in custom if str(c).strip()]
        if cleaned:
            return list(dict.fromkeys(cleaned))
    return list(PREDEFINED_ANNOUNCEMENT_CATEGORIES)


async def _load_college_students(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
) -> List[Dict[str, Any]]:
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    min_cgpa = float(settings_doc.get("min_eligible_cgpa") if settings_doc.get("min_eligible_cgpa") is not None else 6.0)
    max_backlogs = settings_doc.get("max_backlogs")
    def_year = str(settings_doc.get("default_academic_year") or _default_academic_year()).strip()

    profiles_by_uid: Dict[str, dict] = {}
    async for prof in db.user_profiles.find({}):
        uid = str(prof.get("user_id") or "")
        if uid:
            profiles_by_uid[uid] = prof

    out: List[Dict[str, Any]] = []
    async for u in db.users.find({"role": "student"}):
        uid = str(u.get("_id") or "")
        if not uid or u.get("is_active") is False:
            continue
        prof = profiles_by_uid.get(uid) or {}
        if not belongs_to_college(
            u.get("college_id") or prof.get("college_id"),
            u.get("college_name") or prof.get("college"),
            college_id,
            college_name,
        ):
            continue

        dept = extract_student_department(u, prof) or "General"
        ac_year = str(prof.get("academic_year") or u.get("academic_year") or def_year).strip()
        grad_year = str(prof.get("graduation_year") or u.get("graduation_year") or "").strip()

        raw_cgpa = prof.get("cgpa") if prof.get("cgpa") is not None else u.get("cgpa")
        try:
            cgpa_val = float(raw_cgpa) if raw_cgpa is not None and str(raw_cgpa).strip() != "" else None
        except (TypeError, ValueError):
            cgpa_val = None
        raw_bl = prof.get("backlogs") if prof.get("backlogs") is not None else u.get("backlogs")
        try:
            bl_val = int(raw_bl) if raw_bl is not None and str(raw_bl).strip() != "" else None
        except (TypeError, ValueError):
            bl_val = None

        if prof.get("eligible") is not None:
            is_el = bool(prof.get("eligible"))
        elif u.get("eligible") is not None:
            is_el = bool(u.get("eligible"))
        elif cgpa_val is not None:
            is_el = cgpa_val >= min_cgpa and (max_backlogs is None or bl_val is None or bl_val <= int(max_backlogs))
        else:
            is_el = False

        out.append({
            "student_id": uid,
            "full_name": str(u.get("full_name") or u.get("name") or "Student"),
            "email": str(u.get("email") or ""),
            "usn": extract_student_usn(u, prof),
            "department": dept,
            "academic_year": ac_year,
            "graduation_year": grad_year,
            "eligible": is_el,
        })

    out.sort(key=lambda s: s["full_name"].lower())
    return out


async def resolve_target_students(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    audience: Dict[str, Any],
    students_cache: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    students = students_cache if students_cache is not None else await _load_college_students(db, college_id, college_name)
    t_type = str(audience.get("target_audience_type") or "all_students")

    if t_type == "all_students":
        return students

    if t_type == "departments":
        depts = {str(d).strip().lower() for d in (audience.get("target_departments") or []) if str(d).strip()}
        return [s for s in students if s["department"].lower() in depts] if depts else []

    if t_type == "academic_years":
        years = {str(y).strip() for y in (audience.get("target_academic_years") or []) if str(y).strip()}
        return [s for s in students if s["academic_year"] in years] if years else []

    if t_type == "graduation_batches":
        batches = {str(b).strip() for b in (audience.get("target_graduation_batches") or []) if str(b).strip()}
        return [s for s in students if s["graduation_year"] in batches] if batches else []

    if t_type == "eligible_students":
        return [s for s in students if s["eligible"]]

    if t_type == "drive_registered":
        did = str(audience.get("target_drive_id") or "").strip()
        if not did:
            return []
        reg_sids: Set[str] = set()
        async for r in db.placement_drive_registrations.find({"college_id": college_id, "drive_id": did}):
            sid = str(r.get("student_id") or "")
            if sid:
                reg_sids.add(sid)
        try:
            drv = await db.placement_drives.find_one({"_id": ObjectId(did), "college_id": college_id})
            if drv:
                for sid in drv.get("registered_student_ids") or []:
                    if str(sid):
                        reg_sids.add(str(sid))
        except Exception:
            pass
        return [s for s in students if s["student_id"] in reg_sids]

    if t_type == "selected_students":
        chosen = {str(sid).strip() for sid in (audience.get("target_student_ids") or []) if str(sid).strip()}
        return [s for s in students if s["student_id"] in chosen]

    return []


def _send_optional_email_batch(
    title: str,
    short_description: str,
    college_name: str,
    recipient_emails: List[str],
) -> None:
    """Send announcement notification via SMTP ONLY if SMTP env variables are configured."""
    smtp_host = (os.getenv("SMTP_HOST") or "").strip()
    smtp_user = (os.getenv("SMTP_USER") or "").strip()
    smtp_pass = (os.getenv("SMTP_PASS") or "").strip()
    if not smtp_host or not smtp_user or not recipient_emails:
        return
    try:
        smtp_port = int(os.getenv("SMTP_PORT") or "587")
        with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as srv:
            srv.starttls()
            if smtp_pass:
                srv.login(smtp_user, smtp_pass)
            for addr in recipient_emails[:100]:
                msg = EmailMessage()
                msg["Subject"] = f"[{college_name}] {title}"
                msg["From"] = smtp_user
                msg["To"] = addr
                msg.set_content(f"{title}\n\n{short_description}\n\nLog in to Bimba AI to read the full announcement.")
                srv.send_message(msg)
    except Exception as exc:
        logger.warning("Optional email notification skipped/failed: %s", exc)


async def _dispatch_announcement_notifications(
    db: AsyncIOMotorDatabase,
    ann_doc: dict,
    targets: List[Dict[str, Any]],
    now: datetime,
) -> int:
    aid = str(ann_doc["_id"])
    college_id = str(ann_doc.get("college_id") or "")
    college_name = str(ann_doc.get("college_name") or "College")
    priority = str(ann_doc.get("priority") or "Normal")
    title = str(ann_doc.get("title") or "Placement Announcement")
    short_desc = str(ann_doc.get("short_description") or ann_doc.get("category") or "New placement announcement published.")

    prefixed_title = f"[{priority.upper()}] {title}" if priority in ("Urgent", "Important") else title
    sent = 0
    email_addrs: List[str] = []

    for stu in targets:
        sid = stu["student_id"]
        dedup_key = f"ann:{aid}:{sid}"
        existing = await db.notifications.find_one({"user_id": sid, "dedup_key": dedup_key})
        if existing:
            continue
        await db.notifications.insert_one({
            "user_id": sid,
            "college_id": college_id,
            "announcement_id": aid,
            "category": "announcement",
            "priority": priority,
            "title": prefixed_title,
            "message": short_desc,
            "dedup_key": dedup_key,
            "is_read": False,
            "created_at": now,
        })
        sent += 1
        if stu.get("email"):
            email_addrs.append(stu["email"])

    if bool(ann_doc.get("send_email_notification")) and email_addrs:
        _send_optional_email_batch(prefixed_title, short_desc, college_name, email_addrs)

    return sent


def compute_effective_status(ann_doc: dict, now: Optional[datetime] = None) -> str:
    cur_now = now or datetime.now(timezone.utc)
    raw = str(ann_doc.get("status") or "Draft").strip()
    if raw in ("Draft", "Archived", "Expired"):
        return raw

    pub_dt = _parse_utc_dt(ann_doc.get("publish_at"))
    exp_dt = _parse_utc_dt(ann_doc.get("expiry_at"))

    if exp_dt is not None and exp_dt <= cur_now:
        return "Expired"

    if raw == "Scheduled":
        if pub_dt is None or pub_dt <= cur_now:
            return "Published"
        return "Scheduled"

    return "Published"


async def sync_announcement_schedule_states(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    students_cache: Optional[List[Dict[str, Any]]] = None,
) -> List[dict]:
    """
    Timezone-aware schedule processor:
      - Auto-publishes due `Scheduled` announcements & dispatches deduplicated student notifications
      - Auto-expires `Published` / `Scheduled` announcements once `expiry_at <= now`
    """
    now = datetime.now(timezone.utc)
    docs = [d async for d in db.placement_announcements.find({"college_id": college_id})]
    updated_docs: List[dict] = []

    for doc in docs:
        stored_st = str(doc.get("status") or "Draft")
        eff_st = compute_effective_status(doc, now)
        if eff_st != stored_st:
            hist = list(doc.get("history") or [])
            if stored_st == "Scheduled" and eff_st == "Published":
                hist.append(_make_history("Auto-Published", "Scheduler", "Scheduled publish time reached", now))
                targets = await resolve_target_students(db, college_id, college_name, doc, students_cache=students_cache)
                await _dispatch_announcement_notifications(db, doc, targets, now)
            elif eff_st == "Expired":
                hist.append(_make_history("Auto-Expired", "Scheduler", "Expiry date reached", now))

            await db.placement_announcements.update_one(
                {"_id": doc["_id"]},
                {"$set": {"status": eff_st, "history": hist, "updated_at": now}},
            )
            doc["status"] = eff_st
            doc["history"] = hist
            doc["updated_at"] = now
        updated_docs.append(doc)

    return updated_docs


def _format_attachments(raw_atts: List[dict], for_student: bool = False) -> List[AnnouncementAttachmentItem]:
    out: List[AnnouncementAttachmentItem] = []
    for a in raw_atts or []:
        att_id = str(a.get("id") or "")
        ann_id = str(a.get("announcement_id") or "")
        dl_path = (
            f"/api/announcements/{ann_id}/attachments/{att_id}"
            if for_student and ann_id
            else (f"/api/placement/announcements/{ann_id}/attachments/{att_id}" if ann_id else "")
        )
        out.append(
            AnnouncementAttachmentItem(
                id=att_id,
                filename=str(a.get("filename") or "attachment"),
                content_type=str(a.get("content_type") or "application/octet-stream"),
                size_bytes=int(a.get("size_bytes") or 0),
                file_ext=str(a.get("file_ext") or ""),
                download_url=dl_path,
                external_url=str(a.get("external_url") or ""),
                uploaded_at=str(a.get("uploaded_at") or ""),
            )
        )
    return out


async def build_officer_announcement_item(
    db: AsyncIOMotorDatabase,
    doc: dict,
    college_id: str,
    college_name: str,
    students_cache: Optional[List[Dict[str, Any]]] = None,
    engagements_for_ann: Optional[List[dict]] = None,
) -> AnnouncementOfficerItem:
    aid = str(doc["_id"])
    targets = await resolve_target_students(db, college_id, college_name, doc, students_cache=students_cache)
    target_sids = {s["student_id"] for s in targets}
    targeted_cnt = len(target_sids)

    engs = (
        engagements_for_ann
        if engagements_for_ann is not None
        else [e async for e in db.announcement_engagements.find({"announcement_id": aid})]
    )
    viewed_sids = {str(e["student_id"]) for e in engs if e.get("is_read") and str(e.get("student_id") or "") in target_sids}
    ack_sids = {str(e["student_id"]) for e in engs if e.get("is_acknowledged") and str(e.get("student_id") or "") in target_sids}
    total_views = sum(int(e.get("view_count") or (1 if e.get("is_read") else 0)) for e in engs if str(e.get("student_id") or "") in target_sids)

    viewed_cnt = len(viewed_sids)
    ack_cnt = len(ack_sids)
    read_pct = round((viewed_cnt / targeted_cnt) * 100.0, 1) if targeted_cnt > 0 else 0.0
    pending_ack = max(0, targeted_cnt - ack_cnt) if bool(doc.get("acknowledgement_required")) else 0

    atts = [{**a, "announcement_id": aid} for a in (doc.get("attachments") or [])]

    return AnnouncementOfficerItem(
        id=aid,
        college_id=college_id,
        college_name=str(doc.get("college_name") or college_name),
        title=str(doc.get("title") or ""),
        short_description=str(doc.get("short_description") or ""),
        content_html=str(doc.get("content_html") or ""),
        category=str(doc.get("category") or "General Announcement"),
        priority=str(doc.get("priority") or "Normal"),
        status=str(doc.get("status") or "Draft"),
        target_audience_type=str(doc.get("target_audience_type") or "all_students"),
        target_departments=list(doc.get("target_departments") or []),
        target_academic_years=list(doc.get("target_academic_years") or []),
        target_graduation_batches=list(doc.get("target_graduation_batches") or []),
        target_drive_id=str(doc.get("target_drive_id") or ""),
        target_student_ids=list(doc.get("target_student_ids") or []),
        publish_at=_iso_str(doc.get("publish_at")),
        expiry_at=_iso_str(doc.get("expiry_at")),
        is_pinned=bool(doc.get("is_pinned", False)),
        acknowledgement_required=bool(doc.get("acknowledgement_required", False)),
        allow_expired_view=bool(doc.get("allow_expired_view", True)),
        send_email_notification=bool(doc.get("send_email_notification", False)),
        attachments=_format_attachments(atts, for_student=False),
        targeted_count=targeted_cnt,
        viewed_count=viewed_cnt,
        total_views=total_views,
        read_percentage=read_pct,
        acknowledged_count=ack_cnt,
        pending_acknowledgement_count=pending_ack,
        created_by_name=str(doc.get("created_by_name") or "Placement Officer"),
        created_at=_iso_str(doc.get("created_at")),
        updated_at=_iso_str(doc.get("updated_at")),
    )


async def get_college_announcement_doc(
    db: AsyncIOMotorDatabase,
    announcement_id: str,
    college_id: str,
) -> dict:
    oid = _resolve_oid(announcement_id, "Announcement")
    doc = await db.placement_announcements.find_one({"_id": oid, "college_id": college_id})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Announcement not found.")
    return doc


async def load_officer_announcements_dataset(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    search: str = "",
    category: str = "all",
    priority: str = "all",
    status_filter: str = "all",
    page: int = 1,
    page_size: int = 12,
) -> AnnouncementOfficerListResponse:
    students = await _load_college_students(db, college_id, college_name)
    all_docs = await sync_announcement_schedule_states(db, college_id, college_name, students_cache=students)

    engs_by_ann: Dict[str, List[dict]] = {}
    async for e in db.announcement_engagements.find({"college_id": college_id}):
        engs_by_ann.setdefault(str(e.get("announcement_id") or ""), []).append(e)

    built_all: List[AnnouncementOfficerItem] = []
    for doc in all_docs:
        aid = str(doc["_id"])
        item = await build_officer_announcement_item(
            db, doc, college_id, college_name, students_cache=students, engagements_for_ann=engs_by_ann.get(aid, [])
        )
        built_all.append(item)

    # Sort pinned first, then updated_at desc
    built_all.sort(key=lambda x: (x.is_pinned, x.updated_at or x.created_at), reverse=True)

    # Analytics summary
    pub_cnt = sum(1 for a in built_all if a.status == "Published")
    sch_cnt = sum(1 for a in built_all if a.status == "Scheduled")
    drf_cnt = sum(1 for a in built_all if a.status == "Draft")
    exp_cnt = sum(1 for a in built_all if a.status == "Expired")
    arc_cnt = sum(1 for a in built_all if a.status == "Archived")
    tot_views = sum(a.total_views for a in built_all)

    urgent_list = [a for a in built_all if a.priority == "Urgent" and a.status in ("Published", "Scheduled")][:5]
    sched_list = sorted([a for a in built_all if a.status == "Scheduled"], key=lambda x: x.publish_at)[:5]
    most_viewed = sorted([a for a in built_all if a.total_views > 0], key=lambda x: -x.total_views)[:5]
    ack_summary = [
        {
            "announcement_id": a.id,
            "title": a.title,
            "targeted": a.targeted_count,
            "acknowledged": a.acknowledged_count,
            "pending": a.pending_acknowledgement_count,
            "percentage": round((a.acknowledged_count / a.targeted_count) * 100.0, 1) if a.targeted_count > 0 else 0.0,
        }
        for a in built_all
        if a.acknowledgement_required and a.status == "Published"
    ][:6]

    analytics = AnnouncementDashboardAnalytics(
        total_announcements=len(built_all),
        published_announcements=pub_cnt,
        scheduled_announcements=sch_cnt,
        draft_announcements=drf_cnt,
        expired_announcements=exp_cnt,
        archived_announcements=arc_cnt,
        total_student_views=tot_views,
        recent_announcements=built_all[:5],
        urgent_announcements=urgent_list,
        upcoming_scheduled=sched_list,
        most_viewed_announcements=most_viewed,
        acknowledgement_summary=ack_summary,
    )

    # Filtered items
    q = search.strip().lower()
    filtered = []
    for item in built_all:
        if status_filter != "all" and item.status.lower() != status_filter.strip().lower():
            continue
        if category != "all" and item.category.lower() != category.strip().lower():
            continue
        if priority != "all" and item.priority.lower() != priority.strip().lower():
            continue
        if q:
            hay = f"{item.title} {item.short_description} {item.category}".lower()
            if q not in hay:
                continue
        filtered.append(item)

    total = len(filtered)
    total_pages = max(1, math.ceil(total / page_size))
    safe_page = min(max(1, page), total_pages)
    start = (safe_page - 1) * page_size

    # Metadata lists for creation UI
    categories = await get_college_announcement_categories(db, college_id)
    depts = sorted({s["department"] for s in students if s["department"]})
    ac_years = sorted({s["academic_year"] for s in students if s["academic_year"]}, reverse=True)
    batches = sorted({s["graduation_year"] for s in students if s["graduation_year"]}, reverse=True)
    drives_list = [
        {"id": str(d["_id"]), "title": str(d.get("drive_title") or d.get("company_name") or "Drive")}
        async for d in db.placement_drives.find({"college_id": college_id})
    ]
    students_picker = [
        {"student_id": s["student_id"], "label": f"{s['full_name']} ({s['usn'] or s['department']})"}
        for s in students
    ]

    return AnnouncementOfficerListResponse(
        total=total,
        page=safe_page,
        page_size=page_size,
        total_pages=total_pages,
        items=filtered[start : start + page_size],
        analytics=analytics,
        categories=categories,
        departments=depts,
        academic_years=ac_years,
        graduation_batches=batches,
        drives=drives_list,
        students_picker=students_picker,
    )


async def create_placement_announcement(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    officer: dict,
    payload: AnnouncementCreatePayload,
) -> AnnouncementOfficerDetailResponse:
    now = datetime.now(timezone.utc)
    actor = str(officer.get("full_name") or "Placement Officer")
    officer_id = str(officer.get("_id") or "")

    pub_dt = _parse_utc_dt(payload.publish_at)
    exp_dt = _parse_utc_dt(payload.expiry_at)
    if pub_dt and exp_dt and exp_dt <= pub_dt:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Expiry date must be later than publish date.")

    if payload.publish_mode == "schedule":
        if not pub_dt:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Publish date & time is required when scheduling.")
        st = "Published" if pub_dt <= now else "Scheduled"
    elif payload.publish_mode == "publish_now":
        pub_dt = now
        if exp_dt and exp_dt <= now:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Expiry date must be in the future.")
        st = "Published"
    else:
        st = "Draft"

    clean_html = sanitize_rich_html(payload.content_html)
    doc = {
        "college_id": college_id,
        "college_name": college_name,
        "title": payload.title.strip(),
        "short_description": payload.short_description.strip(),
        "content_html": clean_html,
        "category": payload.category.strip() or "General Announcement",
        "priority": payload.priority,
        "status": st,
        "target_audience_type": payload.target_audience_type,
        "target_departments": payload.target_departments,
        "target_academic_years": payload.target_academic_years,
        "target_graduation_batches": payload.target_graduation_batches,
        "target_drive_id": payload.target_drive_id,
        "target_student_ids": payload.target_student_ids,
        "publish_at": pub_dt,
        "expiry_at": exp_dt,
        "is_pinned": payload.is_pinned,
        "acknowledgement_required": payload.acknowledgement_required,
        "allow_expired_view": payload.allow_expired_view,
        "send_email_notification": payload.send_email_notification,
        "attachments": [],
        "created_by": officer_id,
        "created_by_name": actor,
        "created_at": now,
        "updated_at": now,
        "history": [_make_history(f"Announcement Created ({st})", actor, f"Category: {payload.category} • Priority: {payload.priority}", now)],
    }
    ins = await db.placement_announcements.insert_one(doc)
    doc["_id"] = ins.inserted_id

    if st == "Published":
        targets = await resolve_target_students(db, college_id, college_name, doc)
        await _dispatch_announcement_notifications(db, doc, targets, now)

    return await build_officer_detail(db, doc, college_id, college_name)


async def build_officer_detail(
    db: AsyncIOMotorDatabase,
    doc: dict,
    college_id: str,
    college_name: str,
) -> AnnouncementOfficerDetailResponse:
    item = await build_officer_announcement_item(db, doc, college_id, college_name)
    history = [AnnouncementHistoryItem(**h) for h in (doc.get("history") or [])]
    return AnnouncementOfficerDetailResponse(**item.model_dump(), history=history)


async def update_placement_announcement(
    db: AsyncIOMotorDatabase,
    doc: dict,
    college_id: str,
    college_name: str,
    actor: str,
    payload: AnnouncementUpdatePayload,
) -> AnnouncementOfficerDetailResponse:
    now = datetime.now(timezone.utc)
    updates: Dict[str, Any] = {"updated_at": now}
    data = payload.model_dump(exclude_unset=True)

    if "content_html" in data and data["content_html"] is not None:
        data["content_html"] = sanitize_rich_html(data["content_html"])
    if "publish_at" in data:
        data["publish_at"] = _parse_utc_dt(data["publish_at"])
    if "expiry_at" in data:
        data["expiry_at"] = _parse_utc_dt(data["expiry_at"])

    pub_check = data.get("publish_at", _parse_utc_dt(doc.get("publish_at")))
    exp_check = data.get("expiry_at", _parse_utc_dt(doc.get("expiry_at")))
    if pub_check and exp_check and exp_check <= pub_check:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Expiry date must be later than publish date.")

    updates.update(data)
    hist = list(doc.get("history") or [])
    hist.append(_make_history("Announcement Updated", actor, ", ".join(sorted(data.keys())), now))
    updates["history"] = hist

    await db.placement_announcements.update_one({"_id": doc["_id"]}, {"$set": updates})
    fresh = await get_college_announcement_doc(db, str(doc["_id"]), college_id)
    if fresh.get("status") == "Published":
        targets = await resolve_target_students(db, college_id, college_name, fresh)
        await _dispatch_announcement_notifications(db, fresh, targets, now)
    return await build_officer_detail(db, fresh, college_id, college_name)


async def apply_publish_action(
    db: AsyncIOMotorDatabase,
    doc: dict,
    college_id: str,
    college_name: str,
    actor: str,
    payload: AnnouncementPublishActionPayload,
) -> AnnouncementOfficerDetailResponse:
    now = datetime.now(timezone.utc)
    hist = list(doc.get("history") or [])
    updates: Dict[str, Any] = {"updated_at": now}
    action = payload.action

    if action == "publish_now":
        updates["status"] = "Published"
        updates["publish_at"] = now
        hist.append(_make_history("Published Immediately", actor, "", now))
    elif action == "schedule":
        pub_dt = _parse_utc_dt(payload.publish_at)
        if not pub_dt:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="publish_at is required for scheduling.")
        updates["publish_at"] = pub_dt
        updates["status"] = "Published" if pub_dt <= now else "Scheduled"
        hist.append(_make_history("Scheduled Publishing", actor, f"Publish at {pub_dt.isoformat()}", now))
    elif action == "cancel_schedule":
        updates["status"] = "Draft"
        hist.append(_make_history("Cancelled Scheduled Publishing", actor, "Reverted to Draft", now))
    elif action == "archive":
        updates["status"] = "Archived"
        hist.append(_make_history("Archived Announcement", actor, "", now))
    elif action == "extend_expiry":
        exp_dt = _parse_utc_dt(payload.expiry_at)
        if not exp_dt or exp_dt <= now:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Extended expiry date must be in the future.")
        updates["expiry_at"] = exp_dt
        if doc.get("status") == "Expired":
            updates["status"] = "Published"
        hist.append(_make_history("Extended Expiry Date", actor, f"New expiry: {exp_dt.isoformat()}", now))

    updates["history"] = hist
    await db.placement_announcements.update_one({"_id": doc["_id"]}, {"$set": updates})
    fresh = await get_college_announcement_doc(db, str(doc["_id"]), college_id)

    if fresh.get("status") == "Published":
        targets = await resolve_target_students(db, college_id, college_name, fresh)
        await _dispatch_announcement_notifications(db, fresh, targets, now)

    return await build_officer_detail(db, fresh, college_id, college_name)


async def add_validated_attachment(
    db: AsyncIOMotorDatabase,
    doc: dict,
    college_id: str,
    college_name: str,
    actor: str,
    filename: str,
    raw_bytes: bytes,
) -> AnnouncementOfficerDetailResponse:
    if not raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded attachment is empty.")
    if len(raw_bytes) > MAX_ATTACHMENT_BYTES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Attachment exceeds 10 MB maximum size limit.")

    clean_name = os.path.basename(filename or "attachment").strip() or "attachment"
    ext = os.path.splitext(clean_name)[1].lower()
    if ext not in ALLOWED_ATTACHMENT_MIMES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Supported attachment formats: PDF, DOCX, JPG, PNG.")

    # Magic-byte validation
    if ext == ".pdf" and not raw_bytes.startswith(b"%PDF"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid PDF file signature.")
    if ext == ".docx" and not raw_bytes.startswith(b"PK"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid DOCX archive signature.")
    if ext in (".jpg", ".jpeg") and not raw_bytes.startswith(b"\xff\xd8\xff"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid JPEG image signature.")
    if ext == ".png" and not raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid PNG image signature.")

    is_img = ext in (".jpg", ".jpeg", ".png")
    cloud_meta = upload_announcement_attachment(raw_bytes, clean_name, college_id, is_image=is_img)
    att_id = uuid.uuid4().hex[:12]
    now = datetime.now(timezone.utc)

    att_record: Dict[str, Any] = {
        "id": att_id,
        "filename": clean_name,
        "content_type": ALLOWED_ATTACHMENT_MIMES[ext],
        "size_bytes": len(raw_bytes),
        "file_ext": ext,
        "external_url": cloud_meta.get("url", "") if cloud_meta else "",
        "cloudinary_public_id": cloud_meta.get("public_id", "") if cloud_meta else "",
        # Store inline base64 bytes so direct download always works securely (and seamlessly when Cloudinary is offline)
        "inline_b64": base64.b64encode(raw_bytes).decode("ascii"),
        "uploaded_at": now.isoformat(),
    }

    atts = list(doc.get("attachments") or [])
    atts.append(att_record)
    hist = list(doc.get("history") or [])
    hist.append(_make_history("Attachment Added", actor, clean_name, now))
    await db.placement_announcements.update_one(
        {"_id": doc["_id"]},
        {"$set": {"attachments": atts, "history": hist, "updated_at": now}},
    )
    fresh = await get_college_announcement_doc(db, str(doc["_id"]), college_id)
    return await build_officer_detail(db, fresh, college_id, college_name)


async def build_engagement_analytics(
    db: AsyncIOMotorDatabase,
    doc: dict,
    college_id: str,
    college_name: str,
    search: str = "",
) -> AnnouncementEngagementAnalyticsResponse:
    aid = str(doc["_id"])
    targets = await resolve_target_students(db, college_id, college_name, doc)
    engs = {str(e["student_id"]): e async for e in db.announcement_engagements.find({"announcement_id": aid})}

    rows: List[AnnouncementRecipientRow] = []
    viewed = 0
    total_views = 0
    acked = 0
    q = search.strip().lower()

    for s in targets:
        sid = s["student_id"]
        e = engs.get(sid) or {}
        is_rd = bool(e.get("is_read", False))
        is_ack = bool(e.get("is_acknowledged", False))
        vcnt = int(e.get("view_count") or (1 if is_rd else 0))
        if is_rd:
            viewed += 1
        total_views += vcnt
        if is_ack:
            acked += 1

        row = AnnouncementRecipientRow(
            student_id=sid,
            full_name=s["full_name"],
            usn=s["usn"],
            department=s["department"],
            academic_year=s["academic_year"],
            graduation_year=s["graduation_year"],
            is_read=is_rd,
            read_at=_iso_str(e.get("read_at")),
            view_count=vcnt,
            is_acknowledged=is_ack,
            acknowledged_at=_iso_str(e.get("acknowledged_at")),
        )
        if q:
            hay = f"{row.full_name} {row.usn} {row.department} {row.academic_year}".lower()
            if q not in hay:
                continue
        rows.append(row)

    total_t = len(targets)
    unviewed = max(0, total_t - viewed)
    read_pct = round((viewed / total_t) * 100.0, 1) if total_t > 0 else 0.0
    ack_req = bool(doc.get("acknowledgement_required", False))
    pending_ack = max(0, total_t - acked) if ack_req else 0

    return AnnouncementEngagementAnalyticsResponse(
        announcement_id=aid,
        title=str(doc.get("title") or ""),
        status=str(doc.get("status") or "Draft"),
        acknowledgement_required=ack_req,
        total_targeted=total_t,
        viewed_count=viewed,
        unviewed_count=unviewed,
        total_views=total_views,
        read_percentage=read_pct,
        acknowledged_count=acked,
        pending_acknowledgement_count=pending_ack,
        recipients=rows,
    )


# ── Student-Facing Services ───────────────────────────────────────────────────


async def _resolve_student_college(db: AsyncIOMotorDatabase, current_user: dict) -> Tuple[str, str, str]:
    uid = str(current_user["_id"])
    prof = await db.user_profiles.find_one({"user_id": uid}) or {}
    cid = str(current_user.get("college_id") or prof.get("college_id") or "").strip()
    cname = str(current_user.get("college_name") or prof.get("college") or cid).strip()
    return uid, cid, cname


async def list_student_announcements(
    db: AsyncIOMotorDatabase,
    current_user: dict,
    search: str = "",
    category: str = "all",
    priority: str = "all",
    unread_only: bool = False,
    include_expired: bool = False,
) -> StudentAnnouncementsListResponse:
    uid, college_id, college_name = await _resolve_student_college(db, current_user)
    if not college_id and not college_name:
        return StudentAnnouncementsListResponse()

    students = await _load_college_students(db, college_id, college_name)
    all_docs = await sync_announcement_schedule_states(db, college_id, college_name, students_cache=students)

    engs_by_ann: Dict[str, dict] = {}
    async for e in db.announcement_engagements.find({"student_id": uid}):
        engs_by_ann[str(e.get("announcement_id") or "")] = e

    categories_seen: Set[str] = set()
    items: List[StudentAnnouncementItem] = []
    unread_cnt = 0
    urgent_cnt = 0
    pending_ack_cnt = 0

    priority_rank = {"Urgent": 0, "Important": 1, "Normal": 2}
    q = search.strip().lower()

    for doc in all_docs:
        st = str(doc.get("status") or "Draft")
        if st == "Published":
            pass
        elif st == "Expired" and include_expired and bool(doc.get("allow_expired_view", True)):
            pass
        else:
            continue

        targets = await resolve_target_students(db, college_id, college_name, doc, students_cache=students)
        if not any(t["student_id"] == uid for t in targets):
            continue

        aid = str(doc["_id"])
        eng = engs_by_ann.get(aid) or {}
        is_rd = bool(eng.get("is_read", False))
        is_ack = bool(eng.get("is_acknowledged", False))
        ack_req = bool(doc.get("acknowledgement_required", False))
        prio = str(doc.get("priority") or "Normal")
        cat = str(doc.get("category") or "General Announcement")
        categories_seen.add(cat)

        if st == "Published":
            if not is_rd:
                unread_cnt += 1
            if prio == "Urgent":
                urgent_cnt += 1
            if ack_req and not is_ack:
                pending_ack_cnt += 1

        if category != "all" and cat.lower() != category.strip().lower():
            continue
        if priority != "all" and prio.lower() != priority.strip().lower():
            continue
        if unread_only and is_rd:
            continue
        if q:
            hay = f"{doc.get('title','')} {doc.get('short_description','')} {cat}".lower()
            if q not in hay:
                continue

        atts = [{**a, "announcement_id": aid} for a in (doc.get("attachments") or [])]
        items.append(
            StudentAnnouncementItem(
                id=aid,
                college_name=str(doc.get("college_name") or college_name),
                title=str(doc.get("title") or ""),
                short_description=str(doc.get("short_description") or ""),
                content_html=str(doc.get("content_html") or ""),
                category=cat,
                priority=prio,
                status=st,
                is_pinned=bool(doc.get("is_pinned", False)),
                acknowledgement_required=ack_req,
                is_read=is_rd,
                read_at=_iso_str(eng.get("read_at")),
                is_acknowledged=is_ack,
                acknowledged_at=_iso_str(eng.get("acknowledged_at")),
                publish_at=_iso_str(doc.get("publish_at")),
                expiry_at=_iso_str(doc.get("expiry_at")),
                attachments=_format_attachments(atts, for_student=True),
                created_by_name=str(doc.get("created_by_name") or "Placement Office"),
            )
        )

    items.sort(
        key=lambda x: (
            0 if x.is_pinned else 1,
            priority_rank.get(x.priority, 2),
            "" if not x.publish_at else x.publish_at,
        )
    )
    # Reverse publish_at within same pin/priority bucket cleanly
    items.sort(key=lambda x: x.publish_at, reverse=True)
    items.sort(key=lambda x: (0 if x.is_pinned else 1, priority_rank.get(x.priority, 2)))

    return StudentAnnouncementsListResponse(
        total=len(items),
        unread_count=unread_cnt,
        urgent_count=urgent_cnt,
        pending_ack_count=pending_ack_cnt,
        categories=sorted(categories_seen),
        items=items,
    )


async def get_student_announcement_authorized(
    db: AsyncIOMotorDatabase,
    announcement_id: str,
    current_user: dict,
) -> Tuple[dict, dict, str, str]:
    uid, college_id, college_name = await _resolve_student_college(db, current_user)
    oid = _resolve_oid(announcement_id, "Announcement")
    doc = await db.placement_announcements.find_one({"_id": oid})
    if not doc or not belongs_to_college(doc.get("college_id"), doc.get("college_name"), college_id, college_name):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Announcement not found.")

    await sync_announcement_schedule_states(db, str(doc.get("college_id") or college_id), college_name)
    doc = await db.placement_announcements.find_one({"_id": oid})
    assert doc is not None

    st = str(doc.get("status") or "Draft")
    if st not in ("Published", "Expired") or (st == "Expired" and not bool(doc.get("allow_expired_view", True))):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Announcement is not available.")

    targets = await resolve_target_students(db, str(doc.get("college_id") or college_id), college_name, doc)
    student_rec = next((t for t in targets if t["student_id"] == uid), None)
    if not student_rec:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This announcement is not targeted to your account.")

    return doc, student_rec, college_id, college_name


async def record_student_read(
    db: AsyncIOMotorDatabase,
    announcement_id: str,
    current_user: dict,
) -> StudentAnnouncementItem:
    doc, stu, college_id, college_name = await get_student_announcement_authorized(db, announcement_id, current_user)
    aid = str(doc["_id"])
    uid = stu["student_id"]
    now = datetime.now(timezone.utc)

    existing = await db.announcement_engagements.find_one({"announcement_id": aid, "student_id": uid})
    prev_views = int(existing.get("view_count") or 0) if existing else 0
    read_at = existing.get("read_at") if existing and existing.get("read_at") else now

    await db.announcement_engagements.update_one(
        {"announcement_id": aid, "student_id": uid},
        {
            "$set": {
                "announcement_id": aid,
                "college_id": str(doc.get("college_id") or college_id),
                "student_id": uid,
                "student_name": stu["full_name"],
                "usn": stu["usn"],
                "department": stu["department"],
                "is_read": True,
                "read_at": read_at,
                "view_count": prev_views + 1,
                "updated_at": now,
            },
            "$setOnInsert": {"is_acknowledged": False, "acknowledged_at": None, "created_at": now},
        },
        upsert=True,
    )

    # Also mark corresponding notification(s) read
    await db.notifications.update_many(
        {"user_id": uid, "announcement_id": aid},
        {"$set": {"is_read": True}},
    )

    eng = await db.announcement_engagements.find_one({"announcement_id": aid, "student_id": uid}) or {}
    atts = [{**a, "announcement_id": aid} for a in (doc.get("attachments") or [])]
    return StudentAnnouncementItem(
        id=aid,
        college_name=str(doc.get("college_name") or college_name),
        title=str(doc.get("title") or ""),
        short_description=str(doc.get("short_description") or ""),
        content_html=str(doc.get("content_html") or ""),
        category=str(doc.get("category") or "General Announcement"),
        priority=str(doc.get("priority") or "Normal"),
        status=str(doc.get("status") or "Published"),
        is_pinned=bool(doc.get("is_pinned", False)),
        acknowledgement_required=bool(doc.get("acknowledgement_required", False)),
        is_read=True,
        read_at=_iso_str(eng.get("read_at")),
        is_acknowledged=bool(eng.get("is_acknowledged", False)),
        acknowledged_at=_iso_str(eng.get("acknowledged_at")),
        publish_at=_iso_str(doc.get("publish_at")),
        expiry_at=_iso_str(doc.get("expiry_at")),
        attachments=_format_attachments(atts, for_student=True),
        created_by_name=str(doc.get("created_by_name") or "Placement Office"),
    )


async def record_student_acknowledgement(
    db: AsyncIOMotorDatabase,
    announcement_id: str,
    current_user: dict,
) -> StudentAnnouncementItem:
    doc, stu, college_id, college_name = await get_student_announcement_authorized(db, announcement_id, current_user)
    aid = str(doc["_id"])
    uid = stu["student_id"]
    now = datetime.now(timezone.utc)

    existing = await db.announcement_engagements.find_one({"announcement_id": aid, "student_id": uid})
    read_at = existing.get("read_at") if existing and existing.get("read_at") else now
    ack_at = existing.get("acknowledged_at") if existing and existing.get("acknowledged_at") else now
    vcnt = int(existing.get("view_count") or 0) if existing else 0
    if vcnt == 0:
        vcnt = 1

    await db.announcement_engagements.update_one(
        {"announcement_id": aid, "student_id": uid},
        {
            "$set": {
                "announcement_id": aid,
                "college_id": str(doc.get("college_id") or college_id),
                "student_id": uid,
                "student_name": stu["full_name"],
                "usn": stu["usn"],
                "department": stu["department"],
                "is_read": True,
                "read_at": read_at,
                "view_count": vcnt,
                "is_acknowledged": True,
                "acknowledged_at": ack_at,
                "updated_at": now,
            },
            "$setOnInsert": {"created_at": now},
        },
        upsert=True,
    )

    await db.notifications.update_many(
        {"user_id": uid, "announcement_id": aid},
        {"$set": {"is_read": True}},
    )

    eng = await db.announcement_engagements.find_one({"announcement_id": aid, "student_id": uid}) or {}
    atts = [{**a, "announcement_id": aid} for a in (doc.get("attachments") or [])]
    return StudentAnnouncementItem(
        id=aid,
        college_name=str(doc.get("college_name") or college_name),
        title=str(doc.get("title") or ""),
        short_description=str(doc.get("short_description") or ""),
        content_html=str(doc.get("content_html") or ""),
        category=str(doc.get("category") or "General Announcement"),
        priority=str(doc.get("priority") or "Normal"),
        status=str(doc.get("status") or "Published"),
        is_pinned=bool(doc.get("is_pinned", False)),
        acknowledgement_required=bool(doc.get("acknowledgement_required", False)),
        is_read=True,
        read_at=_iso_str(eng.get("read_at")),
        is_acknowledged=True,
        acknowledged_at=_iso_str(eng.get("acknowledged_at")),
        publish_at=_iso_str(doc.get("publish_at")),
        expiry_at=_iso_str(doc.get("expiry_at")),
        attachments=_format_attachments(atts, for_student=True),
        created_by_name=str(doc.get("created_by_name") or "Placement Office"),
    )
