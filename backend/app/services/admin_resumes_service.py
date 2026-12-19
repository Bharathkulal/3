"""
app/services/admin_resumes_service.py
-------------------------------------
Centralized Resume Monitoring service for the Bimba AI Admin Portal (`/admin/resumes`).

Data integrity rules:
  - Strictly read-only on student resume contents and original uploaded files.
  - Never fabricates ATS scores (`None` when unavailable).
  - Retry action is restricted ONLY to genuinely failed processing records and
    never overwrites `original_resume` or `original_text`.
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
    AdminResumeAccessResponse,
    AdminResumeAnalyticsResponse,
    AdminResumeDetailResponse,
    AdminResumeHistoryResponse,
    AdminResumeListItem,
    AdminResumeRetryResponse,
    AdminResumesListResponse,
    AdminResumeStatsSummary,
    NamedCountPoint,
    ResumeAnalyticsPoint,
    ResumeGenerationHistoryItem,
    ResumeProcessingStepItem,
)
from app.services.admin_dashboard_service import _find_all, _iso_str, _month_buckets, _to_utc_dt, _utc_now
from app.services.admin_users_service import _write_admin_audit
from app.services.ai_service import sanitize_ai_error


def _resolve_oid(resume_id: str) -> ObjectId:
    try:
        return ObjectId(resume_id)
    except (InvalidId, Exception):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid resume ID format.")


def _extract_file_meta(doc: dict) -> Dict[str, Any]:
    orig = doc.get("original_resume") if isinstance(doc.get("original_resume"), dict) else {}
    filename = str(
        orig.get("original_filename")
        or orig.get("filename")
        or doc.get("original_filename")
        or doc.get("filename")
        or doc.get("title")
        or "resume"
    ).strip()
    raw_fmt = str(
        orig.get("file_type")
        or orig.get("mime_type")
        or orig.get("format")
        or ""
    ).strip().lower()
    lower_fn = filename.lower()
    if "pdf" in raw_fmt or lower_fn.endswith(".pdf"):
        fmt = "PDF"
    elif "docx" in raw_fmt or "word" in raw_fmt or lower_fn.endswith(".docx"):
        fmt = "DOCX"
    elif "doc" in raw_fmt or lower_fn.endswith(".doc"):
        fmt = "DOC"
    elif str(doc.get("source_type") or "").lower() == "created":
        fmt = "BUILDER"
    else:
        fmt = "UNKNOWN"

    raw_size = orig.get("file_size") or orig.get("file_size_bytes") or orig.get("bytes") or doc.get("file_size_bytes")
    size_bytes = int(raw_size) if isinstance(raw_size, (int, float)) and raw_size >= 0 else None

    raw_url = str(orig.get("storage_url") or orig.get("cloudinary_url") or orig.get("file_url") or orig.get("url") or "").strip()
    safe_url = raw_url if raw_url.startswith("https://") else None

    return {
        "filename": filename,
        "file_format": fmt,
        "file_size_bytes": size_bytes,
        "url": safe_url,
    }


def _extract_statuses(doc: dict) -> Dict[str, Any]:
    pstat = str(doc.get("processing_status") or "").strip().lower()
    p2stat = str(doc.get("phase2_status") or "").strip().lower()
    err = sanitize_ai_error(str(doc.get("phase2_error") or doc.get("processing_error") or ""))
    has_err = bool(err) or pstat == "failed" or p2stat == "failed"

    if has_err:
        norm = "failed"
    elif pstat in ("completed", "reviewed") or p2stat == "completed":
        norm = "completed"
    elif pstat in ("queued_for_retry", "parsing", "processing"):
        norm = "pending"
    elif pstat in ("extracted", "review_required"):
        norm = "pending"
    else:
        norm = "pending"

    steps = doc.get("processing_steps") if isinstance(doc.get("processing_steps"), dict) else {}
    ext_step = steps.get("text_extraction") or steps.get("extraction") or {}
    extraction_status = str(ext_step.get("status") or ("completed" if doc.get("original_text") else ("not_applicable" if doc.get("source_type") == "created" else "pending"))).lower()
    ai_status = p2stat if p2stat else ("not_applicable" if doc.get("source_type") == "created" else "pending")

    return {
        "processing_status": norm,
        "extraction_status": extraction_status,
        "ai_parsing_status": ai_status,
        "error_message": err,
        "has_error": has_err,
    }


async def _user_map(db: AsyncIOMotorDatabase) -> Dict[str, Dict[str, str]]:
    users = await _find_all(getattr(db, "users", None), {}, {"_id": 1, "full_name": 1, "email": 1})
    return {
        str(u.get("_id") or ""): {
            "name": str(u.get("full_name") or u.get("email") or "Student").strip(),
            "email": str(u.get("email") or "").strip(),
        }
        for u in users
    }


async def get_admin_resume_stats_and_analytics(db: AsyncIOMotorDatabase) -> AdminResumeAnalyticsResponse:
    resumes = await _find_all(getattr(db, "resumes", None))
    gen_docs = await _find_all(getattr(db, "generated_documents", None))

    uploaded = 0
    succeeded = 0
    failed = 0
    pending = 0
    created_count = 0

    format_counts: Dict[str, int] = defaultdict(int)
    status_counts: Dict[str, int] = defaultdict(int)

    buckets = _month_buckets(6)
    bucket_set = {k for k, _ in buckets}
    trend_map: Dict[str, Dict[str, int]] = defaultdict(lambda: {"uploads": 0, "generated": 0, "succeeded": 0, "failed": 0})

    for r in resumes:
        src = str(r.get("source_type") or (r.get("original_resume") or {}).get("source_type") or "").lower()
        fm = _extract_file_meta(r)
        st = _extract_statuses(r)

        if src == "uploaded":
            uploaded += 1
        elif src in ("created", "generated", "builder"):
            created_count += 1

        format_counts[fm["file_format"]] += 1
        status_counts[st["processing_status"]] += 1

        if st["processing_status"] == "failed":
            failed += 1
        elif st["processing_status"] == "completed":
            succeeded += 1
        else:
            pending += 1

        dt = _to_utc_dt(r.get("created_at"))
        if dt:
            mk = dt.strftime("%Y-%m")
            if mk in bucket_set:
                if src == "uploaded":
                    trend_map[mk]["uploads"] += 1
                if src in ("created", "generated", "builder"):
                    trend_map[mk]["generated"] += 1
                if st["processing_status"] == "failed":
                    trend_map[mk]["failed"] += 1
                elif st["processing_status"] == "completed":
                    trend_map[mk]["succeeded"] += 1

    for gd in gen_docs:
        dt = _to_utc_dt(gd.get("created_at"))
        if dt:
            mk = dt.strftime("%Y-%m")
            if mk in bucket_set:
                trend_map[mk]["generated"] += 1

    summary = AdminResumeStatsSummary(
        total_uploaded=uploaded,
        successfully_processed=succeeded,
        generated_resumes=len(gen_docs) + created_count,
        failed_processing=failed,
        pending_processing=pending,
    )

    return AdminResumeAnalyticsResponse(
        summary=summary,
        format_distribution=[NamedCountPoint(name=k, value=v) for k, v in sorted(format_counts.items(), key=lambda x: -x[1])],
        success_vs_failed=[
            NamedCountPoint(name="Successful", value=succeeded),
            NamedCountPoint(name="Failed", value=failed),
            NamedCountPoint(name="Pending", value=pending),
        ],
        status_distribution=[NamedCountPoint(name=k.title(), value=v) for k, v in sorted(status_counts.items(), key=lambda x: -x[1])],
        monthly_trends=[
            ResumeAnalyticsPoint(
                label=lbl,
                uploads=trend_map[k]["uploads"],
                generated=trend_map[k]["generated"],
                succeeded=trend_map[k]["succeeded"],
                failed=trend_map[k]["failed"],
            )
            for k, lbl in buckets
        ],
    )


async def list_admin_resumes(
    db: AsyncIOMotorDatabase,
    *,
    search: str = "",
    file_format: str = "all",
    processing_status: str = "all",
    date_from: str = "",
    date_to: str = "",
    page: int = 1,
    page_size: int = 10,
) -> AdminResumesListResponse:
    resumes = await _find_all(getattr(db, "resumes", None))
    umap = await _user_map(db)

    needle = (search or "").strip().lower()
    fmt_f = (file_format or "all").strip().upper()
    st_f = (processing_status or "all").strip().lower()
    dt_from = _to_utc_dt(date_from) if date_from else None
    dt_to = _to_utc_dt(date_to) if date_to else None

    rows: List[Tuple[datetime, AdminResumeListItem]] = []
    for r in resumes:
        rid = str(r.get("_id") or "")
        uid = str(r.get("user_id") or "")
        uinfo = umap.get(uid) or {"name": "Student", "email": ""}
        fm = _extract_file_meta(r)
        st = _extract_statuses(r)

        if fmt_f != "ALL" and fm["file_format"] != fmt_f:
            continue
        if st_f != "all" and st["processing_status"] != st_f:
            continue

        dt = _to_utc_dt(r.get("created_at"))
        if dt_from and (dt is None or dt < dt_from):
            continue
        if dt_to and (dt is None or dt > dt_to.replace(hour=23, minute=59, second=59)):
            continue

        title = str(r.get("title") or fm["filename"] or "Resume").strip()
        if needle:
            hay = f"{uinfo['name']} {uinfo['email']} {fm['filename']} {title}".lower()
            if needle not in hay:
                continue

        ats = r.get("latest_ats_score")
        ats_val = round(float(ats), 1) if isinstance(ats, (int, float)) else None

        sort_dt = dt or datetime.fromtimestamp(0, tz=timezone.utc)
        rows.append((
            sort_dt,
            AdminResumeListItem(
                id=rid,
                user_id=uid,
                student_name=uinfo["name"],
                student_email=uinfo["email"],
                title=title,
                filename=fm["filename"],
                file_format=fm["file_format"],
                file_size_bytes=fm["file_size_bytes"],
                source_type=str(r.get("source_type") or ""),
                processing_status=st["processing_status"],
                extraction_status=st["extraction_status"],
                ai_parsing_status=st["ai_parsing_status"],
                ats_score=ats_val,
                has_preview_url=bool(fm["url"]),
                has_error=st["has_error"],
                upload_date=_iso_str(r.get("created_at")),
            ),
        ))

    rows.sort(key=lambda x: x[0], reverse=True)
    total = len(rows)
    safe_size = max(1, min(page_size, 100))
    total_pages = max(1, (total + safe_size - 1) // safe_size)
    safe_page = max(1, min(page, total_pages))
    start = (safe_page - 1) * safe_size

    return AdminResumesListResponse(
        items=[i for _, i in rows[start : start + safe_size]],
        total=total,
        page=safe_page,
        page_size=safe_size,
        total_pages=total_pages,
    )


async def get_admin_resume_detail(db: AsyncIOMotorDatabase, resume_id: str) -> AdminResumeDetailResponse:
    oid = _resolve_oid(resume_id)
    doc = await db.resumes.find_one({"_id": oid})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")

    uid = str(doc.get("user_id") or "")
    umap = await _user_map(db)
    uinfo = umap.get(uid) or {"name": "Student", "email": ""}
    fm = _extract_file_meta(doc)
    st = _extract_statuses(doc)

    gen_raw = await _find_all(getattr(db, "generated_documents", None), {"resume_id": str(oid)})
    gen_history = [
        ResumeGenerationHistoryItem(
            id=str(g.get("_id") or ""),
            template_name=str(g.get("template_name") or "Standard"),
            file_format=str(g.get("file_format") or "PDF").upper(),
            status=str(g.get("status") or "completed"),
            created_at=_iso_str(g.get("created_at")),
        )
        for g in gen_raw
    ]
    gen_history.sort(key=lambda x: x.created_at, reverse=True)

    ats = doc.get("latest_ats_score")
    return AdminResumeDetailResponse(
        id=str(oid),
        user_id=uid,
        student_name=uinfo["name"],
        student_email=uinfo["email"],
        title=str(doc.get("title") or fm["filename"]),
        filename=fm["filename"],
        file_format=fm["file_format"],
        file_size_bytes=fm["file_size_bytes"],
        source_type=str(doc.get("source_type") or ""),
        page_count=int(doc["page_count"]) if isinstance(doc.get("page_count"), (int, float)) else None,
        total_words=int(doc["total_words"]) if isinstance(doc.get("total_words"), (int, float)) else None,
        extraction_method=str(doc.get("extraction_method") or ""),
        processing_status=st["processing_status"],
        extraction_status=st["extraction_status"],
        ai_parsing_status=st["ai_parsing_status"],
        ats_score=round(float(ats), 1) if isinstance(ats, (int, float)) else None,
        error_message=st["error_message"],
        has_preview_url=bool(fm["url"]),
        can_retry=bool(st["has_error"]),
        upload_date=_iso_str(doc.get("created_at")),
        updated_at=_iso_str(doc.get("updated_at")),
        generation_history=gen_history,
    )


async def get_admin_resume_history(db: AsyncIOMotorDatabase, resume_id: str) -> AdminResumeHistoryResponse:
    oid = _resolve_oid(resume_id)
    doc = await db.resumes.find_one({"_id": oid})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")

    steps_out: List[ResumeProcessingStepItem] = []
    raw_steps = doc.get("processing_steps")
    if isinstance(raw_steps, dict):
        for key, val in raw_steps.items():
            if isinstance(val, dict):
                steps_out.append(ResumeProcessingStepItem(
                    step=key.replace("_", " ").title(),
                    status=str(val.get("status") or "unknown"),
                    detail=sanitize_ai_error(str(val.get("detail") or "")),
                    timestamp=_iso_str(val.get("timestamp")),
                ))

    p2_out: List[ResumeProcessingStepItem] = []
    for st in doc.get("phase2_stages") or []:
        if isinstance(st, dict):
            p2_out.append(ResumeProcessingStepItem(
                step=str(st.get("label") or st.get("stage") or st.get("name") or "Stage"),
                status=str(st.get("status") or "pending"),
                detail=sanitize_ai_error(str(st.get("detail") or st.get("message") or "")),
                timestamp=_iso_str(st.get("timestamp") or st.get("completed_at")),
            ))

    gen_raw = await _find_all(getattr(db, "generated_documents", None), {"resume_id": str(oid)})
    gen_out = [
        ResumeGenerationHistoryItem(
            id=str(g.get("_id") or ""),
            template_name=str(g.get("template_name") or "Standard"),
            file_format=str(g.get("file_format") or "PDF").upper(),
            status=str(g.get("status") or "completed"),
            created_at=_iso_str(g.get("created_at")),
        )
        for g in gen_raw
    ]
    gen_out.sort(key=lambda x: x.created_at, reverse=True)

    retries_out: List[ResumeProcessingStepItem] = []
    for r in doc.get("admin_retry_history") or []:
        if isinstance(r, dict):
            retries_out.append(ResumeProcessingStepItem(
                step="Admin Retry",
                status=str(r.get("status") or "queued_for_retry"),
                detail=f"Triggered by {r.get('actor_name') or 'Admin'}",
                timestamp=_iso_str(r.get("timestamp")),
            ))

    return AdminResumeHistoryResponse(
        resume_id=str(oid),
        processing_steps=steps_out,
        phase2_stages=p2_out,
        generation_history=gen_out,
        retry_history=retries_out,
    )


async def get_admin_resume_access(db: AsyncIOMotorDatabase, resume_id: str) -> AdminResumeAccessResponse:
    oid = _resolve_oid(resume_id)
    doc = await db.resumes.find_one({"_id": oid})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
    fm = _extract_file_meta(doc)
    if not fm["url"]:
        return AdminResumeAccessResponse(
            resume_id=str(oid),
            filename=fm["filename"],
            file_format=fm["file_format"],
            available=False,
            url=None,
            message="No external original file URL is stored for this resume record.",
        )
    return AdminResumeAccessResponse(
        resume_id=str(oid),
        filename=fm["filename"],
        file_format=fm["file_format"],
        available=True,
        url=fm["url"],
        message="Verified HTTPS storage URL ready.",
    )


async def retry_failed_admin_resume(
    db: AsyncIOMotorDatabase,
    resume_id: str,
    actor: dict,
) -> AdminResumeRetryResponse:
    oid = _resolve_oid(resume_id)
    doc = await db.resumes.find_one({"_id": oid})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")

    st = _extract_statuses(doc)
    if not st["has_error"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only resumes in a failed processing state can be queued for retry.",
        )

    now = _utc_now()
    history = list(doc.get("admin_retry_history") or [])
    history.append({
        "status": "queued_for_retry",
        "actor_id": str(actor.get("_id") or ""),
        "actor_name": str(actor.get("full_name") or actor.get("email") or "Admin"),
        "previous_error": st["error_message"],
        "timestamp": now.isoformat(),
    })

    # Safely update processing status only — NEVER overwrite original_resume or original_text
    await db.resumes.update_one(
        {"_id": oid},
        {
            "$set": {
                "processing_status": "queued_for_retry",
                "phase2_status": "pending",
                "phase2_error": None,
                "admin_retry_history": history,
                "updated_at": now,
            }
        },
    )

    await _write_admin_audit(
        db,
        actor=actor,
        action="resume_retry_queued",
        target_type="resume",
        target_id=str(oid),
        summary="Queued failed resume processing for retry (original file preserved).",
        metadata={"previous_error": st["error_message"]},
    )

    return AdminResumeRetryResponse(
        resume_id=str(oid),
        processing_status="queued_for_retry",
        message="Resume queued for reprocessing. Original file and student edits remain untouched.",
        retried_at=now.isoformat(),
    )
