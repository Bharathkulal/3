"""
app/api/v1/endpoints/placement_interviews.py
--------------------------------------------
Placement Officer Interview Management API endpoints mounted at:
  - `/api/placement/interviews`
  - `/api/v1/placement/interviews`

Strictly protected by `get_current_placement_officer` and college-level isolation.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.v1.endpoints.auth import get_current_placement_officer
from app.api.v1.endpoints.placement import _default_academic_year, _resolve_officer_college
from app.db.mongodb import get_database
from app.schemas.placement_interviews import (
    InterviewAnalyticsOverviewResponse,
    InterviewAttendanceBulkPayload,
    InterviewAttendanceSinglePayload,
    InterviewCompleteDetailResponse,
    InterviewCreatePayload,
    InterviewEvaluationCreatePayload,
    InterviewEvaluationItem,
    InterviewEvaluationUpdatePayload,
    InterviewListResponse,
    InterviewPanelMemberItem,
    InterviewPanelMemberPayload,
    InterviewParticipantItem,
    InterviewParticipantsAddPayload,
    InterviewParticipantUpdatePayload,
    InterviewReschedulePayload,
    InterviewResultsBatchPayload,
    InterviewResultsPublishPayload,
    InterviewSingleResultPayload,
    InterviewStatusPayload,
    InterviewUpdatePayload,
)
from app.services.placement_interviews_service import (
    _send_interview_notification_dedup,
    add_interview_participants,
    add_panel_member,
    build_complete_interview_detail,
    compute_interview_reports,
    create_placement_interview,
    delete_placement_interview,
    export_interview_table_bytes,
    get_college_interview_doc,
    list_all_student_interview_records,
    load_college_interviews_dataset,
    mark_attendance_single_or_bulk,
    override_interview_status,
    publish_interview_results,
    remove_panel_member,
    reschedule_placement_interview,
    save_interview_results_batch,
    submit_interview_evaluation,
    update_interview_evaluation,
    update_placement_interview,
    update_single_interview_result,
)

router = APIRouter(prefix="/placement/interviews", tags=["Placement Interviews"])


# ── Static Analytics & Directory Routes (declared before /{interview_id}) ─────


@router.get("/analytics/overview", response_model=InterviewAnalyticsOverviewResponse)
async def get_interviews_analytics_overview(
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    dataset = await load_college_interviews_dataset(db, college_id, college_name, page_size=100)
    return dataset.analytics


@router.get("/analytics/company-wise")
async def get_interviews_company_wise(
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    dataset = await load_college_interviews_dataset(db, college_id, college_name, page_size=100)
    return {"items": dataset.analytics.company_wise_stats}


@router.get("/analytics/attendance")
async def get_interviews_attendance_analytics(
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, _ = _resolve_officer_college(current_officer)
    rep = await compute_interview_reports(db, college_id)
    return {
        "total_participants": rep["total_participants"],
        "attendance_percentage": rep["attendance_percentage"],
        "attendance_breakdown": rep["attendance_breakdown"],
        "department_participation": rep["department_participation"],
    }


@router.get("/analytics/performance")
async def get_interviews_performance_analytics(
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, _ = _resolve_officer_college(current_officer)
    return await compute_interview_reports(db, college_id)


@router.get("/participants/directory")
async def get_student_interviews_directory(
    search: str = Query(""),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return {"items": await list_all_student_interview_records(db, college_id, college_name, search=search)}


@router.get("/reports/export")
async def export_college_interview_reports(
    format: str = Query("csv"),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    records = await list_all_student_interview_records(db, college_id, college_name)
    headers = [
        "Student Name",
        "USN",
        "Department",
        "Email",
        "Company",
        "Job Role",
        "Interview Round",
        "Interview Date",
        "Interview Time",
        "Attendance",
        "Avg Evaluation Score",
        "Result Status",
    ]
    rows = [
        [
            r["full_name"],
            r["usn"],
            r["department"],
            r["email"],
            r["company_name"],
            r["job_role"],
            r["interview_round"],
            r["interview_date"],
            r["interview_time"],
            r["attendance_status"],
            r["average_score"] if r["average_score"] is not None else "",
            r["result_status"],
        ]
        for r in records
    ]
    raw_bytes, media_type, fname = export_interview_table_bytes("Campus_Interview_Report", headers, rows, format)
    return Response(
        content=raw_bytes,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


# ── Interview CRUD & Lifecycle ────────────────────────────────────────────────


@router.get("", response_model=InterviewListResponse)
@router.get("/", response_model=InterviewListResponse, include_in_schema=False)
async def list_interviews(
    search: str = Query("", max_length=150),
    status_filter: str = Query("all", alias="status"),
    company_id: str = Query("all"),
    interview_type: str = Query("all"),
    date_filter: str = Query(""),
    sort_by: str = Query("interview_date"),
    sort_order: str = Query("asc"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await load_college_interviews_dataset(
        db=db,
        college_id=college_id,
        college_name=college_name,
        search=search,
        status_filter=status_filter,
        company_id=company_id,
        interview_type=interview_type,
        date_filter=date_filter,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=InterviewCompleteDetailResponse, status_code=status.HTTP_201_CREATED)
@router.post("/", response_model=InterviewCompleteDetailResponse, status_code=status.HTTP_201_CREATED, include_in_schema=False)
async def create_interview(
    payload: InterviewCreatePayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    default_year = str(settings_doc.get("default_academic_year") or _default_academic_year()).strip()
    actor = str(current_officer.get("full_name") or "Placement Officer")
    return await create_placement_interview(db, college_id, college_name, default_year, actor, payload)


@router.get("/{interview_id}", response_model=InterviewCompleteDetailResponse)
async def get_interview_detail(
    interview_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    iv_doc = await get_college_interview_doc(db, interview_id, college_id)
    return await build_complete_interview_detail(db, iv_doc, college_id, college_name)


@router.put("/{interview_id}", response_model=InterviewCompleteDetailResponse)
async def update_interview(
    interview_id: str,
    payload: InterviewUpdatePayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    iv_doc = await get_college_interview_doc(db, interview_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    return await update_placement_interview(db, iv_doc, college_id, college_name, actor, payload)


@router.delete("/{interview_id}")
async def remove_interview(
    interview_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, _ = _resolve_officer_college(current_officer)
    iv_doc = await get_college_interview_doc(db, interview_id, college_id)
    return await delete_placement_interview(db, iv_doc, college_id)


@router.patch("/{interview_id}/status", response_model=InterviewCompleteDetailResponse)
async def patch_interview_status(
    interview_id: str,
    payload: InterviewStatusPayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    iv_doc = await get_college_interview_doc(db, interview_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    return await override_interview_status(db, iv_doc, college_id, college_name, actor, payload)


@router.patch("/{interview_id}/reschedule", response_model=InterviewCompleteDetailResponse)
async def reschedule_interview(
    interview_id: str,
    payload: InterviewReschedulePayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    iv_doc = await get_college_interview_doc(db, interview_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    return await reschedule_placement_interview(db, iv_doc, college_id, college_name, actor, payload)


@router.post("/{interview_id}/notify")
async def send_interview_reminders(
    interview_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, _ = _resolve_officer_college(current_officer)
    iv_doc = await get_college_interview_doc(db, interview_id, college_id)
    parts = [p async for p in db.placement_interview_participants.find({"interview_id": str(iv_doc["_id"])})]
    sent = 0
    tag = datetime.now(timezone.utc).strftime("%Y%m%d%H")
    for p in parts:
        ok = await _send_interview_notification_dedup(
            db,
            student_id=str(p["student_id"]),
            college_id=college_id,
            interview_id=str(iv_doc["_id"]),
            drive_id=str(iv_doc.get("drive_id") or ""),
            category="interview_reminder",
            title=f"Upcoming Interview Reminder: {iv_doc.get('company_name')}",
            message=f"{iv_doc.get('interview_title')} on {iv_doc.get('interview_date')} ({iv_doc.get('start_time')}-{iv_doc.get('end_time')}).",
            dedup_key=f"rem:{iv_doc['_id']}:{tag}",
        )
        if ok:
            sent += 1
    return {"notified_count": sent}


# ── Participants ──────────────────────────────────────────────────────────────


@router.get("/{interview_id}/participants", response_model=List[InterviewParticipantItem])
async def get_participants(
    interview_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    iv_doc = await get_college_interview_doc(db, interview_id, college_id)
    detail = await build_complete_interview_detail(db, iv_doc, college_id, college_name)
    return detail.participants


@router.post("/{interview_id}/participants", response_model=InterviewCompleteDetailResponse, status_code=status.HTTP_201_CREATED)
async def add_participants(
    interview_id: str,
    payload: InterviewParticipantsAddPayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    iv_doc = await get_college_interview_doc(db, interview_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    return await add_interview_participants(db, iv_doc, college_id, college_name, actor, payload)


@router.patch("/{interview_id}/participants/{student_id}", response_model=InterviewCompleteDetailResponse)
async def patch_participant(
    interview_id: str,
    student_id: str,
    payload: InterviewParticipantUpdatePayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    iv_doc = await get_college_interview_doc(db, interview_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    if payload.attendance_status is not None:
        await mark_attendance_single_or_bulk(
            db, iv_doc, college_id, college_name, actor, [student_id], payload.attendance_status, payload.attendance_remarks or ""
        )
    if payload.result_status is not None:
        await update_single_interview_result(
            db,
            iv_doc,
            college_id,
            college_name,
            student_id,
            actor,
            InterviewSingleResultPayload(result_status=payload.result_status, remarks=payload.result_remarks or ""),
        )
    fresh = await get_college_interview_doc(db, interview_id, college_id)
    return await build_complete_interview_detail(db, fresh, college_id, college_name)


@router.delete("/{interview_id}/participants/{student_id}", response_model=InterviewCompleteDetailResponse)
async def delete_participant(
    interview_id: str,
    student_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    iv_doc = await get_college_interview_doc(db, interview_id, college_id)
    await db.placement_interview_participants.delete_one({"interview_id": str(iv_doc["_id"]), "student_id": student_id})
    fresh = await get_college_interview_doc(db, interview_id, college_id)
    return await build_complete_interview_detail(db, fresh, college_id, college_name)


# ── Interview Panel ───────────────────────────────────────────────────────────


@router.get("/{interview_id}/panel", response_model=List[InterviewPanelMemberItem])
async def get_panel(
    interview_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    iv_doc = await get_college_interview_doc(db, interview_id, college_id)
    detail = await build_complete_interview_detail(db, iv_doc, college_id, college_name)
    return detail.panel_members


@router.post("/{interview_id}/panel", response_model=InterviewCompleteDetailResponse, status_code=status.HTTP_201_CREATED)
async def post_panel_member(
    interview_id: str,
    payload: InterviewPanelMemberPayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    iv_doc = await get_college_interview_doc(db, interview_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    return await add_panel_member(db, iv_doc, college_id, college_name, actor, payload)


@router.delete("/{interview_id}/panel/{interviewer_id}", response_model=InterviewCompleteDetailResponse)
async def delete_panel_member(
    interview_id: str,
    interviewer_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    iv_doc = await get_college_interview_doc(db, interview_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    return await remove_panel_member(db, iv_doc, college_id, college_name, interviewer_id, actor)


# ── Attendance ────────────────────────────────────────────────────────────────


@router.get("/{interview_id}/attendance")
async def get_attendance(
    interview_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    iv_doc = await get_college_interview_doc(db, interview_id, college_id)
    detail = await build_complete_interview_detail(db, iv_doc, college_id, college_name)
    return {
        "interview_id": detail.id,
        "attendance_percentage": detail.attendance_percentage,
        "present_count": detail.present_count,
        "students_count": detail.students_count,
        "participants": detail.participants,
        "attendance_history": detail.attendance_history,
    }


@router.post("/{interview_id}/attendance", response_model=InterviewCompleteDetailResponse)
async def mark_single_attendance(
    interview_id: str,
    payload: InterviewAttendanceSinglePayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    iv_doc = await get_college_interview_doc(db, interview_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    return await mark_attendance_single_or_bulk(
        db, iv_doc, college_id, college_name, actor, [payload.student_id], payload.attendance_status, payload.remarks
    )


@router.patch("/{interview_id}/attendance/bulk", response_model=InterviewCompleteDetailResponse)
async def mark_bulk_attendance(
    interview_id: str,
    payload: InterviewAttendanceBulkPayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    iv_doc = await get_college_interview_doc(db, interview_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    return await mark_attendance_single_or_bulk(
        db, iv_doc, college_id, college_name, actor, payload.student_ids, payload.attendance_status, payload.remarks
    )


@router.get("/{interview_id}/attendance/export")
async def export_interview_attendance(
    interview_id: str,
    format: str = Query("csv"),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    iv_doc = await get_college_interview_doc(db, interview_id, college_id)
    detail = await build_complete_interview_detail(db, iv_doc, college_id, college_name)
    headers = ["Student Name", "USN", "Department", "Email", "Attendance Status", "Remarks", "Updated At"]
    rows = [
        [p.full_name, p.usn, p.department, p.email, p.attendance_status, p.attendance_remarks, p.attendance_updated_at]
        for p in detail.participants
    ]
    raw_bytes, media_type, fname = export_interview_table_bytes(
        f"{detail.interview_title}_Attendance", headers, rows, format
    )
    return Response(
        content=raw_bytes,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


# ── Evaluations ───────────────────────────────────────────────────────────────


@router.post("/{interview_id}/evaluations", response_model=InterviewCompleteDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_evaluation(
    interview_id: str,
    payload: InterviewEvaluationCreatePayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    iv_doc = await get_college_interview_doc(db, interview_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    return await submit_interview_evaluation(db, iv_doc, college_id, college_name, actor, payload)


@router.get("/{interview_id}/evaluations", response_model=List[InterviewEvaluationItem])
async def list_evaluations(
    interview_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    iv_doc = await get_college_interview_doc(db, interview_id, college_id)
    detail = await build_complete_interview_detail(db, iv_doc, college_id, college_name)
    return detail.evaluations


@router.get("/{interview_id}/evaluations/{student_id}", response_model=List[InterviewEvaluationItem])
async def get_student_evaluations(
    interview_id: str,
    student_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    iv_doc = await get_college_interview_doc(db, interview_id, college_id)
    detail = await build_complete_interview_detail(db, iv_doc, college_id, college_name)
    return [e for e in detail.evaluations if e.student_id == student_id]


@router.put("/{interview_id}/evaluations/{evaluation_id}", response_model=InterviewCompleteDetailResponse)
async def put_evaluation(
    interview_id: str,
    evaluation_id: str,
    payload: InterviewEvaluationUpdatePayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    iv_doc = await get_college_interview_doc(db, interview_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    return await update_interview_evaluation(db, iv_doc, college_id, college_name, evaluation_id, actor, payload)


# ── Results ───────────────────────────────────────────────────────────────────


@router.get("/{interview_id}/results")
async def get_results(
    interview_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    iv_doc = await get_college_interview_doc(db, interview_id, college_id)
    detail = await build_complete_interview_detail(db, iv_doc, college_id, college_name)
    return {
        "interview_id": detail.id,
        "results_published": detail.results_published,
        "feedback_published_to_students": detail.feedback_published_to_students,
        "participants": detail.participants,
    }


@router.post("/{interview_id}/results", response_model=InterviewCompleteDetailResponse)
async def post_results_batch(
    interview_id: str,
    payload: InterviewResultsBatchPayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    iv_doc = await get_college_interview_doc(db, interview_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    return await save_interview_results_batch(db, iv_doc, college_id, college_name, actor, payload)


@router.patch("/{interview_id}/results/{student_id}", response_model=InterviewCompleteDetailResponse)
async def patch_single_result(
    interview_id: str,
    student_id: str,
    payload: InterviewSingleResultPayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    iv_doc = await get_college_interview_doc(db, interview_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    return await update_single_interview_result(db, iv_doc, college_id, college_name, student_id, actor, payload)


@router.post("/{interview_id}/results/publish", response_model=InterviewCompleteDetailResponse)
async def post_publish_results(
    interview_id: str,
    payload: Optional[InterviewResultsPublishPayload] = None,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    iv_doc = await get_college_interview_doc(db, interview_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    body = payload or InterviewResultsPublishPayload()
    return await publish_interview_results(db, iv_doc, college_id, college_name, actor, body)


@router.get("/{interview_id}/results/export")
async def export_interview_results(
    interview_id: str,
    format: str = Query("csv"),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    iv_doc = await get_college_interview_doc(db, interview_id, college_id)
    detail = await build_complete_interview_detail(db, iv_doc, college_id, college_name)
    headers = [
        "Student Name",
        "USN",
        "Department",
        "Company",
        "Job Role",
        "Interview Round",
        "Interview Date",
        "Attendance",
        "Average Score",
        "Recommendation",
        "Result Status",
        "Remarks",
    ]
    rows = [
        [
            p.full_name,
            p.usn,
            p.department,
            detail.company_name,
            detail.job_role,
            detail.interview_round,
            detail.interview_date,
            p.attendance_status,
            p.average_score if p.average_score is not None else "",
            p.final_recommendation,
            p.result_status,
            p.result_remarks,
        ]
        for p in detail.participants
    ]
    raw_bytes, media_type, fname = export_interview_table_bytes(
        f"{detail.interview_title}_Results", headers, rows, format
    )
    return Response(
        content=raw_bytes,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )
