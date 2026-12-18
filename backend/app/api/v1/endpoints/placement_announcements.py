"""
app/api/v1/endpoints/placement_announcements.py
-----------------------------------------------
Dedicated FastAPI routers for the Announcements Management Module:
  - Officer router: `/placement/announcements` (mounted at `/api/placement/announcements` & `/api/v1/placement/announcements`)
  - Student router: `/announcements` (mounted at `/api/announcements` & `/api/v1/announcements`)
"""
from __future__ import annotations

import base64
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import RedirectResponse
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.v1.endpoints.auth import get_current_placement_officer, get_current_user
from app.api.v1.endpoints.placement import _resolve_officer_college
from app.db.mongodb import get_database
from app.services.placement_settings_service import require_placement_permission, write_audit_log
from app.schemas.placement_announcements import (
    AnnouncementAudienceEstimateResponse,
    AnnouncementAudiencePayload,
    AnnouncementCategoriesPayload,
    AnnouncementCreatePayload,
    AnnouncementEngagementAnalyticsResponse,
    AnnouncementOfficerDetailResponse,
    AnnouncementOfficerListResponse,
    AnnouncementPinPayload,
    AnnouncementPublishActionPayload,
    AnnouncementRecipientRow,
    AnnouncementUpdatePayload,
    StudentAnnouncementItem,
    StudentAnnouncementsListResponse,
)
from app.services.placement_announcements_service import (
    _make_history,
    add_validated_attachment,
    apply_publish_action,
    build_engagement_analytics,
    build_officer_detail,
    create_placement_announcement,
    get_college_announcement_categories,
    get_college_announcement_doc,
    get_student_announcement_authorized,
    list_student_announcements,
    load_officer_announcements_dataset,
    record_student_acknowledgement,
    record_student_read,
    resolve_target_students,
    update_placement_announcement,
)

officer_router = APIRouter(prefix="/placement/announcements", tags=["Placement Announcements"])
student_router = APIRouter(prefix="/announcements", tags=["Student Announcements"])


# ── Placement Officer Routes ──────────────────────────────────────────────────


@officer_router.get("", response_model=AnnouncementOfficerListResponse)
@officer_router.get("/", response_model=AnnouncementOfficerListResponse, include_in_schema=False)
async def list_officer_announcements(
    search: str = Query("", max_length=150),
    category: str = Query("all", max_length=100),
    priority: str = Query("all", max_length=30),
    status_filter: str = Query("all", alias="status", max_length=30),
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=100),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await load_officer_announcements_dataset(
        db=db,
        college_id=college_id,
        college_name=college_name,
        search=search,
        category=category,
        priority=priority,
        status_filter=status_filter,
        page=page,
        page_size=page_size,
    )


@officer_router.get("/categories")
async def get_categories(
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, _ = _resolve_officer_college(current_officer)
    cats = await get_college_announcement_categories(db, college_id)
    return {"categories": cats}


@officer_router.put("/categories")
async def update_categories(
    payload: AnnouncementCategoriesPayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, _ = _resolve_officer_college(current_officer)
    cleaned = list(dict.fromkeys([str(c).strip() for c in payload.categories if str(c).strip()]))
    if not cleaned:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="At least one category must remain.")
    await db.placement_settings.update_one(
        {"college_id": college_id},
        {"$set": {"college_id": college_id, "announcement_categories": cleaned, "updated_at": datetime.now(timezone.utc)}},
        upsert=True,
    )
    return {"categories": cleaned}


@officer_router.post("/estimate-audience", response_model=AnnouncementAudienceEstimateResponse)
async def estimate_target_audience(
    payload: AnnouncementAudiencePayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    targets = await resolve_target_students(db, college_id, college_name, payload.model_dump())
    return AnnouncementAudienceEstimateResponse(
        targeted_count=len(targets),
        sample_students=[
            {"student_id": t["student_id"], "full_name": t["full_name"], "usn": t["usn"], "department": t["department"]}
            for t in targets[:10]
        ],
    )


@officer_router.post("", response_model=AnnouncementOfficerDetailResponse, status_code=status.HTTP_201_CREATED)
@officer_router.post("/", response_model=AnnouncementOfficerDetailResponse, status_code=status.HTTP_201_CREATED, include_in_schema=False)
async def create_announcement(
    payload: AnnouncementCreatePayload,
    current_officer: dict = Depends(require_placement_permission("announcements", "create")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    res = await create_placement_announcement(db, college_id, college_name, current_officer, payload)
    await write_audit_log(
        db,
        college_id=college_id,
        user=current_officer,
        action="Announcement Created",
        module="Announcements",
        description=f"{res.title} ({res.status})",
    )
    return res


@officer_router.get("/{announcement_id}", response_model=AnnouncementOfficerDetailResponse)
async def get_announcement_detail(
    announcement_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    doc = await get_college_announcement_doc(db, announcement_id, college_id)
    return await build_officer_detail(db, doc, college_id, college_name)


@officer_router.put("/{announcement_id}", response_model=AnnouncementOfficerDetailResponse)
async def edit_announcement(
    announcement_id: str,
    payload: AnnouncementUpdatePayload,
    current_officer: dict = Depends(require_placement_permission("announcements", "edit")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    doc = await get_college_announcement_doc(db, announcement_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    return await update_placement_announcement(db, doc, college_id, college_name, actor, payload)


@officer_router.delete("/{announcement_id}")
async def delete_announcement(
    announcement_id: str,
    current_officer: dict = Depends(require_placement_permission("announcements", "delete")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, _ = _resolve_officer_college(current_officer)
    doc = await get_college_announcement_doc(db, announcement_id, college_id)
    aid = str(doc["_id"])
    await db.placement_announcements.delete_one({"_id": doc["_id"], "college_id": college_id})
    await db.announcement_engagements.delete_many({"announcement_id": aid})
    await db.notifications.delete_many({"announcement_id": aid})
    return {"deleted": True, "id": aid}


@officer_router.patch("/{announcement_id}/publish", response_model=AnnouncementOfficerDetailResponse)
async def publish_or_schedule_announcement(
    announcement_id: str,
    payload: AnnouncementPublishActionPayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    doc = await get_college_announcement_doc(db, announcement_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    return await apply_publish_action(db, doc, college_id, college_name, actor, payload)


@officer_router.patch("/{announcement_id}/pin", response_model=AnnouncementOfficerDetailResponse)
async def pin_unpin_announcement(
    announcement_id: str,
    payload: AnnouncementPinPayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    doc = await get_college_announcement_doc(db, announcement_id, college_id)
    now = datetime.now(timezone.utc)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    hist = list(doc.get("history") or [])
    hist.append(_make_history("Pinned" if payload.is_pinned else "Unpinned", actor, "", now))
    await db.placement_announcements.update_one(
        {"_id": doc["_id"]},
        {"$set": {"is_pinned": bool(payload.is_pinned), "pinned_at": now if payload.is_pinned else None, "history": hist, "updated_at": now}},
    )
    fresh = await get_college_announcement_doc(db, announcement_id, college_id)
    return await build_officer_detail(db, fresh, college_id, college_name)


@officer_router.get("/{announcement_id}/analytics", response_model=AnnouncementEngagementAnalyticsResponse)
async def get_announcement_analytics(
    announcement_id: str,
    search: str = Query("", max_length=120),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    doc = await get_college_announcement_doc(db, announcement_id, college_id)
    return await build_engagement_analytics(db, doc, college_id, college_name, search=search)


@officer_router.get("/{announcement_id}/recipients", response_model=List[AnnouncementRecipientRow])
async def get_announcement_recipients(
    announcement_id: str,
    search: str = Query("", max_length=120),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    doc = await get_college_announcement_doc(db, announcement_id, college_id)
    eng = await build_engagement_analytics(db, doc, college_id, college_name, search=search)
    return eng.recipients


@officer_router.post("/{announcement_id}/attachments", response_model=AnnouncementOfficerDetailResponse, status_code=status.HTTP_201_CREATED)
async def upload_attachment(
    announcement_id: str,
    file: UploadFile = File(...),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    doc = await get_college_announcement_doc(db, announcement_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    raw_bytes = await file.read()
    return await add_validated_attachment(
        db, doc, college_id, college_name, actor, file.filename or "attachment", raw_bytes
    )


@officer_router.delete("/{announcement_id}/attachments/{attachment_id}", response_model=AnnouncementOfficerDetailResponse)
async def remove_attachment(
    announcement_id: str,
    attachment_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    doc = await get_college_announcement_doc(db, announcement_id, college_id)
    now = datetime.now(timezone.utc)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    atts = [a for a in (doc.get("attachments") or []) if str(a.get("id")) != attachment_id]
    hist = list(doc.get("history") or [])
    hist.append(_make_history("Attachment Removed", actor, attachment_id, now))
    await db.placement_announcements.update_one(
        {"_id": doc["_id"]},
        {"$set": {"attachments": atts, "history": hist, "updated_at": now}},
    )
    fresh = await get_college_announcement_doc(db, announcement_id, college_id)
    return await build_officer_detail(db, fresh, college_id, college_name)


@officer_router.get("/{announcement_id}/attachments/{attachment_id}")
async def officer_download_attachment(
    announcement_id: str,
    attachment_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, _ = _resolve_officer_college(current_officer)
    doc = await get_college_announcement_doc(db, announcement_id, college_id)
    return _serve_attachment_response(doc, attachment_id)


def _serve_attachment_response(doc: dict, attachment_id: str) -> Response:
    att = next((a for a in (doc.get("attachments") or []) if str(a.get("id")) == attachment_id), None)
    if not att:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attachment not found.")
    inline_b64 = att.get("inline_b64")
    if inline_b64:
        raw = base64.b64decode(inline_b64)
        return Response(
            content=raw,
            media_type=str(att.get("content_type") or "application/octet-stream"),
            headers={"Content-Disposition": f'attachment; filename="{att.get("filename") or "attachment"}"'},
        )
    ext_url = str(att.get("external_url") or "").strip()
    if ext_url.startswith("https://") or ext_url.startswith("http://"):
        return RedirectResponse(url=ext_url, status_code=status.HTTP_302_FOUND)
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attachment binary unavailable.")


# ── Student-Side Routes (/announcements) ──────────────────────────────────────


@student_router.get("", response_model=StudentAnnouncementsListResponse)
@student_router.get("/", response_model=StudentAnnouncementsListResponse, include_in_schema=False)
async def student_list_announcements(
    search: str = Query("", max_length=150),
    category: str = Query("all", max_length=100),
    priority: str = Query("all", max_length=30),
    unread_only: bool = Query(False),
    include_expired: bool = Query(False),
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await list_student_announcements(
        db=db,
        current_user=current_user,
        search=search,
        category=category,
        priority=priority,
        unread_only=unread_only,
        include_expired=include_expired,
    )


@student_router.get("/{announcement_id}", response_model=StudentAnnouncementItem)
async def student_get_announcement_detail(
    announcement_id: str,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    doc, stu, _, college_name = await get_student_announcement_authorized(db, announcement_id, current_user)
    aid = str(doc["_id"])
    eng = await db.announcement_engagements.find_one({"announcement_id": aid, "student_id": stu["student_id"]}) or {}
    from app.services.placement_announcements_service import _format_attachments, _iso_str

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
        is_read=bool(eng.get("is_read", False)),
        read_at=_iso_str(eng.get("read_at")),
        is_acknowledged=bool(eng.get("is_acknowledged", False)),
        acknowledged_at=_iso_str(eng.get("acknowledged_at")),
        publish_at=_iso_str(doc.get("publish_at")),
        expiry_at=_iso_str(doc.get("expiry_at")),
        attachments=_format_attachments(atts, for_student=True),
        created_by_name=str(doc.get("created_by_name") or "Placement Office"),
    )


@student_router.patch("/{announcement_id}/read", response_model=StudentAnnouncementItem)
async def student_mark_announcement_read(
    announcement_id: str,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await record_student_read(db, announcement_id, current_user)


@student_router.post("/{announcement_id}/acknowledge", response_model=StudentAnnouncementItem)
async def student_acknowledge_announcement(
    announcement_id: str,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await record_student_acknowledgement(db, announcement_id, current_user)


@student_router.get("/{announcement_id}/attachments/{attachment_id}")
async def student_download_attachment(
    announcement_id: str,
    attachment_id: str,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    doc, _, _, _ = await get_student_announcement_authorized(db, announcement_id, current_user)
    return _serve_attachment_response(doc, attachment_id)
