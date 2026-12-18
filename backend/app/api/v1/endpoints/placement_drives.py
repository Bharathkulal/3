"""
app/api/v1/endpoints/placement_drives.py
----------------------------------------
Placement Officer Drive Management endpoints mounted at:
  - `/api/placement/drives`
  - `/api/v1/placement/drives`

Strictly protected by `get_current_placement_officer` and college-level isolation.
"""
from __future__ import annotations

import csv
import io
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.v1.endpoints.auth import get_current_placement_officer
from app.api.v1.endpoints.placement import _default_academic_year, _resolve_officer_college
from app.db.mongodb import get_database
from app.services.placement_settings_service import require_placement_permission, write_audit_log
from app.schemas.placement_drives import (
    DriveAnalyticsOverviewResponse,
    DriveApplicantBulkPayload,
    DriveApplicantItem,
    DriveApplicantStatusPayload,
    DriveCompleteDetailResponse,
    DriveCreatePayload,
    DriveListResponse,
    DrivePublishPayload,
    DriveRegisterStudentPayload,
    DriveResultsBatchPayload,
    DriveRoundCreatePayload,
    DriveRoundResultsPayload,
    DriveRoundUpdatePayload,
    DriveSingleResultUpdatePayload,
    DriveStatusOverridePayload,
    DriveUpdatePayload,
    RecruitmentRoundItem,
)
from app.services.placement_drives_service import (
    _notify_students_for_drive,
    build_complete_drive_detail,
    bulk_update_drive_applicants,
    compute_company_wise_drive_stats,
    compute_drive_selection_statistics,
    create_placement_drive,
    delete_placement_drive,
    duplicate_placement_drive,
    export_drive_applicants_csv_bytes,
    export_drive_results_bytes,
    get_college_drive_doc,
    load_college_drives_dataset,
    manage_drive_round_create,
    manage_drive_round_delete,
    manage_drive_round_update,
    override_placement_drive_status,
    publish_drive_final_results,
    publish_placement_drive,
    record_drive_results_batch,
    register_student_in_drive,
    update_drive_applicant_status,
    update_placement_drive,
    update_round_student_results,
    update_single_drive_result,
)

router = APIRouter(prefix="/placement/drives", tags=["Placement Drives"])


# ── Analytics Routes (declared before /{drive_id}) ────────────────────────────


@router.get("/analytics/overview", response_model=DriveAnalyticsOverviewResponse)
async def get_drives_analytics_overview(
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    dataset = await load_college_drives_dataset(db, college_id, college_name, page_size=100)
    return dataset.analytics


@router.get("/analytics/company-wise")
async def get_drives_company_wise_analytics(
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, _ = _resolve_officer_college(current_officer)
    return {"items": await compute_company_wise_drive_stats(db, college_id)}


@router.get("/analytics/selection-statistics")
async def get_drives_selection_statistics(
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, _ = _resolve_officer_college(current_officer)
    return await compute_drive_selection_statistics(db, college_id)


@router.get("/company-wise-report/export")
async def export_company_wise_selection_report(
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, _ = _resolve_officer_college(current_officer)
    stats = await compute_company_wise_drive_stats(db, college_id)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Company Name", "Drives", "Vacancies", "Registered", "Shortlisted", "Selected", "Offers Generated"])
    for row in stats:
        w.writerow([
            row["company_name"],
            row["drives_count"],
            row["vacancies_total"],
            row["registered_count"],
            row["shortlisted_count"],
            row["selected_count"],
            row["offers_count"],
        ])
    return Response(
        content=buf.getvalue().encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="Company_Wise_Drive_Selection_Report.csv"'},
    )


# ── Drive CRUD & Lifecycle ────────────────────────────────────────────────────


@router.get("", response_model=DriveListResponse)
@router.get("/", response_model=DriveListResponse, include_in_schema=False)
async def list_placement_drives(
    search: str = Query("", max_length=150),
    status_filter: str = Query("all", alias="status"),
    company_id: str = Query("all"),
    department: str = Query("all"),
    sort_by: str = Query("created_at"),
    sort_order: str = Query("desc"),
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=100),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await load_college_drives_dataset(
        db=db,
        college_id=college_id,
        college_name=college_name,
        search=search,
        status_filter=status_filter,
        company_id=company_id,
        department=department,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=DriveCompleteDetailResponse, status_code=status.HTTP_201_CREATED)
@router.post("/", response_model=DriveCompleteDetailResponse, status_code=status.HTTP_201_CREATED, include_in_schema=False)
async def create_drive(
    payload: DriveCreatePayload,
    current_officer: dict = Depends(require_placement_permission("placement_drives", "create")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    default_year = str(settings_doc.get("default_academic_year") or _default_academic_year()).strip()
    actor = str(current_officer.get("full_name") or "Placement Officer")
    res = await create_placement_drive(db, college_id, college_name, default_year, actor, payload)
    await write_audit_log(
        db,
        college_id=college_id,
        user=current_officer,
        action="Placement Drive Created",
        module="Placement Drives",
        description=f"{res.drive_title} ({res.company_name})",
    )
    return res


@router.get("/{drive_id}", response_model=DriveCompleteDetailResponse)
async def get_drive_detail(
    drive_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    drive_doc = await get_college_drive_doc(db, drive_id, college_id)
    return await build_complete_drive_detail(db, drive_doc, college_id, college_name)


@router.put("/{drive_id}", response_model=DriveCompleteDetailResponse)
async def update_drive(
    drive_id: str,
    payload: DriveUpdatePayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    drive_doc = await get_college_drive_doc(db, drive_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    return await update_placement_drive(db, drive_doc, college_id, college_name, actor, payload)


@router.delete("/{drive_id}")
async def remove_drive(
    drive_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, _ = _resolve_officer_college(current_officer)
    drive_doc = await get_college_drive_doc(db, drive_id, college_id)
    return await delete_placement_drive(db, drive_doc, college_id)


@router.patch("/{drive_id}/publish", response_model=DriveCompleteDetailResponse)
async def publish_drive(
    drive_id: str,
    payload: Optional[DrivePublishPayload] = None,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    drive_doc = await get_college_drive_doc(db, drive_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    body = payload or DrivePublishPayload(publish=True, notify_eligible_students=True)
    return await publish_placement_drive(db, drive_doc, college_id, college_name, actor, body)


@router.patch("/{drive_id}/status", response_model=DriveCompleteDetailResponse)
async def override_drive_status(
    drive_id: str,
    payload: DriveStatusOverridePayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    drive_doc = await get_college_drive_doc(db, drive_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    return await override_placement_drive_status(db, drive_doc, college_id, college_name, actor, payload)


@router.post("/{drive_id}/duplicate", response_model=DriveCompleteDetailResponse, status_code=status.HTTP_201_CREATED)
async def duplicate_drive(
    drive_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    drive_doc = await get_college_drive_doc(db, drive_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    return await duplicate_placement_drive(db, drive_doc, college_id, college_name, actor)


@router.post("/{drive_id}/notify-closing-soon")
async def notify_drive_closing_soon(
    drive_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    drive_doc = await get_college_drive_doc(db, drive_id, college_id)
    notified = await _notify_students_for_drive(
        db,
        drive_doc,
        college_id,
        college_name,
        category="drive_closing_soon",
        title=f"Closing Soon: {drive_doc.get('company_name')} — {drive_doc.get('job_role')}",
        message_builder=lambda _s, est: (
            f"Registration closing soon ({est}). "
            + (
                f"Deadline: {drive_doc.get('registration_deadline')}."
                if drive_doc.get("registration_deadline")
                else "Apply soon."
            )
        ),
    )
    return {"notified_count": notified}


# ── Student Registration & Applicant Management ───────────────────────────────


@router.get("/{drive_id}/applicants", response_model=List[DriveApplicantItem])
async def list_drive_applicants(
    drive_id: str,
    search: str = Query(""),
    eligibility: str = Query("all"),
    app_status: str = Query("all"),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    drive_doc = await get_college_drive_doc(db, drive_id, college_id)
    detail = await build_complete_drive_detail(db, drive_doc, college_id, college_name)
    q = search.strip().lower()
    items = []
    for a in detail.applicants:
        if eligibility != "all" and a.eligibility_status.lower() != eligibility.lower():
            continue
        if app_status != "all" and a.application_status.lower() != app_status.lower():
            continue
        if q:
            hay = f"{a.full_name} {a.usn} {a.department} {a.email}".lower()
            if q not in hay:
                continue
        items.append(a)
    return items


@router.post("/{drive_id}/applicants", response_model=DriveApplicantItem, status_code=status.HTTP_201_CREATED)
async def officer_register_student_for_drive(
    drive_id: str,
    payload: DriveRegisterStudentPayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    drive_doc = await get_college_drive_doc(db, drive_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    sid = (payload.student_id or "").strip()
    return await register_student_in_drive(
        db,
        drive_doc,
        college_id,
        college_name,
        sid,
        payload,
        actor_name=actor,
        bypass_open_check=True,
    )


@router.get("/{drive_id}/applicants/export")
async def export_drive_applicants_csv(
    drive_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    drive_doc = await get_college_drive_doc(db, drive_id, college_id)
    detail = await build_complete_drive_detail(db, drive_doc, college_id, college_name)
    raw_bytes, fname = export_drive_applicants_csv_bytes(detail.drive_title, detail.applicants)
    return Response(
        content=raw_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.get("/{drive_id}/applicants/{student_id}", response_model=DriveApplicantItem)
async def get_drive_applicant_detail(
    drive_id: str,
    student_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    drive_doc = await get_college_drive_doc(db, drive_id, college_id)
    detail = await build_complete_drive_detail(db, drive_doc, college_id, college_name)
    match = next((a for a in detail.applicants if a.student_id == student_id), None)
    if not match:
        from fastapi import HTTPException
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Applicant not found in this drive.")
    return match


@router.patch("/{drive_id}/applicants/{student_id}/status", response_model=DriveApplicantItem)
async def patch_drive_applicant_status(
    drive_id: str,
    student_id: str,
    payload: DriveApplicantStatusPayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    drive_doc = await get_college_drive_doc(db, drive_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    return await update_drive_applicant_status(db, drive_doc, college_id, college_name, student_id, actor, payload)


@router.post("/{drive_id}/applicants/bulk-update")
async def bulk_update_applicants(
    drive_id: str,
    payload: DriveApplicantBulkPayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    drive_doc = await get_college_drive_doc(db, drive_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    return await bulk_update_drive_applicants(db, drive_doc, college_id, college_name, actor, payload)


# ── Recruitment Rounds Management ─────────────────────────────────────────────


@router.get("/{drive_id}/rounds", response_model=List[RecruitmentRoundItem])
async def list_drive_rounds(
    drive_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    drive_doc = await get_college_drive_doc(db, drive_id, college_id)
    detail = await build_complete_drive_detail(db, drive_doc, college_id, college_name)
    return detail.rounds


@router.post("/{drive_id}/rounds", response_model=DriveCompleteDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_drive_round(
    drive_id: str,
    payload: DriveRoundCreatePayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    drive_doc = await get_college_drive_doc(db, drive_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    return await manage_drive_round_create(db, drive_doc, college_id, college_name, actor, payload)


@router.put("/{drive_id}/rounds/{round_id}", response_model=DriveCompleteDetailResponse)
async def update_drive_round(
    drive_id: str,
    round_id: str,
    payload: DriveRoundUpdatePayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    drive_doc = await get_college_drive_doc(db, drive_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    return await manage_drive_round_update(db, drive_doc, college_id, college_name, round_id, actor, payload)


@router.delete("/{drive_id}/rounds/{round_id}", response_model=DriveCompleteDetailResponse)
async def delete_drive_round(
    drive_id: str,
    round_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    drive_doc = await get_college_drive_doc(db, drive_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    return await manage_drive_round_delete(db, drive_doc, college_id, college_name, round_id, actor)


@router.patch("/{drive_id}/rounds/{round_id}/results", response_model=DriveCompleteDetailResponse)
async def patch_round_results(
    drive_id: str,
    round_id: str,
    payload: DriveRoundResultsPayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    drive_doc = await get_college_drive_doc(db, drive_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    return await update_round_student_results(db, drive_doc, college_id, college_name, round_id, actor, payload)


# ── Final Selection & Results Management ──────────────────────────────────────


@router.get("/{drive_id}/results")
async def get_drive_results(
    drive_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    drive_doc = await get_college_drive_doc(db, drive_id, college_id)
    detail = await build_complete_drive_detail(db, drive_doc, college_id, college_name)
    return {
        "drive_id": detail.id,
        "results_published": detail.results_published,
        "results_published_at": detail.results_published_at,
        "results_summary": detail.results_summary,
        "items": detail.applicants,
    }


@router.post("/{drive_id}/results", response_model=DriveCompleteDetailResponse)
async def save_drive_results(
    drive_id: str,
    payload: DriveResultsBatchPayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    drive_doc = await get_college_drive_doc(db, drive_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    return await record_drive_results_batch(db, drive_doc, college_id, college_name, actor, payload)


@router.patch("/{drive_id}/results/{student_id}", response_model=DriveCompleteDetailResponse)
async def patch_single_drive_result(
    drive_id: str,
    student_id: str,
    payload: DriveSingleResultUpdatePayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    drive_doc = await get_college_drive_doc(db, drive_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    return await update_single_drive_result(db, drive_doc, college_id, college_name, student_id, actor, payload)


@router.post("/{drive_id}/results/publish", response_model=DriveCompleteDetailResponse)
async def publish_drive_results(
    drive_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    drive_doc = await get_college_drive_doc(db, drive_id, college_id)
    actor = str(current_officer.get("full_name") or "Placement Officer")
    return await publish_drive_final_results(db, drive_doc, college_id, college_name, actor)


@router.get("/{drive_id}/results/export")
async def export_drive_results(
    drive_id: str,
    format: str = Query("csv"),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    drive_doc = await get_college_drive_doc(db, drive_id, college_id)
    detail = await build_complete_drive_detail(db, drive_doc, college_id, college_name)
    raw_bytes, media_type, fname = export_drive_results_bytes(drive_doc, detail.applicants, format)
    return Response(
        content=raw_bytes,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )
