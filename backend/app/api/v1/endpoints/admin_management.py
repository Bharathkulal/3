"""
app/api/v1/endpoints/admin_management.py
----------------------------------------
Stage 2 Admin Management endpoints:
  - User Management (`/admin/users/*`)
  - Placement Management (`/admin/placement/*`)
  - Resume Management (`/admin/resumes/*`)

All endpoints enforce administrator authorization via `get_current_admin`.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.v1.endpoints.auth import get_current_admin
from app.db.mongodb import get_database
from app.schemas.admin_management import (
    AdminCollegeItem,
    AdminCollegesListResponse,
    AdminCollegeStatusPayload,
    AdminDrivesListResponse,
    AdminOfficerItem,
    AdminOfficersListResponse,
    AdminOfficerStatusPayload,
    AdminPlacementActivitiesResponse,
    AdminPlacementOverviewResponse,
    AdminPlacementStatisticsResponse,
    AdminResumeAccessResponse,
    AdminResumeAnalyticsResponse,
    AdminResumeDetailResponse,
    AdminResumeHistoryResponse,
    AdminResumeRetryResponse,
    AdminResumesListResponse,
    AdminUserDetailResponse,
    AdminUsersListResponse,
    AdminUserStatsSummary,
    AdminUserStatusPayload,
    AdminUserUpdatePayload,
)
from app.services.admin_placement_service import (
    get_admin_college_detail,
    get_admin_placement_activities,
    get_admin_placement_overview,
    get_admin_placement_statistics,
    list_admin_colleges,
    list_admin_drives,
    list_admin_officers,
    update_admin_college_status,
    update_admin_officer_status,
)
from app.services.admin_resumes_service import (
    get_admin_resume_access,
    get_admin_resume_detail,
    get_admin_resume_history,
    get_admin_resume_stats_and_analytics,
    list_admin_resumes,
    retry_failed_admin_resume,
)
from app.services.admin_users_service import (
    get_admin_user_detail,
    get_admin_user_stats_summary,
    list_admin_users,
    update_admin_user,
    update_admin_user_status,
)

router = APIRouter(prefix="/admin", tags=["Admin Management"])


# ── MODULE 1: USER MANAGEMENT ────────────────────────────────────────────────

@router.get("/users/statistics", response_model=AdminUserStatsSummary)
async def admin_users_statistics(
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_admin_user_stats_summary(db)


@router.get("/users", response_model=AdminUsersListResponse)
async def admin_list_users(
    search: str = Query("", max_length=120),
    department: str = Query("", max_length=120),
    college: str = Query("", max_length=200),
    academic_year: str = Query("", max_length=40),
    account_status: str = Query("all", alias="status", pattern="^(all|active|inactive|suspended)$"),
    role: str = Query("all", max_length=40),
    sort_order: str = Query("desc", pattern="^(asc|desc)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await list_admin_users(
        db,
        search=search,
        department=department,
        college=college,
        academic_year=academic_year,
        account_status=account_status,
        role=role,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )


@router.get("/users/{user_id}", response_model=AdminUserDetailResponse)
async def admin_get_user_detail(
    user_id: str,
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_admin_user_detail(db, user_id)


@router.patch("/users/{user_id}", response_model=AdminUserDetailResponse)
async def admin_update_user(
    user_id: str,
    payload: AdminUserUpdatePayload,
    admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await update_admin_user(db, user_id, payload, admin)


@router.patch("/users/{user_id}/status", response_model=AdminUserDetailResponse)
async def admin_update_user_status(
    user_id: str,
    payload: AdminUserStatusPayload,
    admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await update_admin_user_status(db, user_id, payload, admin)


# ── MODULE 2: PLACEMENT MANAGEMENT ───────────────────────────────────────────

@router.get("/placement/overview", response_model=AdminPlacementOverviewResponse)
async def admin_placement_overview(
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_admin_placement_overview(db)


@router.get("/placement/colleges", response_model=AdminCollegesListResponse)
async def admin_placement_colleges(
    search: str = Query("", max_length=150),
    verification_status: str = Query("all", pattern="^(all|verified|pending|rejected)$"),
    account_status: str = Query("all", alias="status", pattern="^(all|active|inactive)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await list_admin_colleges(
        db,
        search=search,
        verification_status=verification_status,
        account_status=account_status,
        page=page,
        page_size=page_size,
    )


@router.get("/placement/colleges/{college_id}", response_model=AdminCollegeItem)
async def admin_placement_college_detail(
    college_id: str,
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_admin_college_detail(db, college_id)


@router.patch("/placement/colleges/{college_id}/status", response_model=AdminCollegeItem)
async def admin_placement_college_status(
    college_id: str,
    payload: AdminCollegeStatusPayload,
    admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await update_admin_college_status(db, college_id, payload, admin)


@router.get("/placement/officers", response_model=AdminOfficersListResponse)
async def admin_placement_officers(
    search: str = Query("", max_length=150),
    college_id: str = Query("", max_length=120),
    account_status: str = Query("all", alias="status", pattern="^(all|active|inactive|suspended)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await list_admin_officers(
        db,
        search=search,
        college_id=college_id,
        account_status=account_status,
        page=page,
        page_size=page_size,
    )


@router.patch("/placement/officers/{officer_id}/status", response_model=AdminOfficerItem)
async def admin_placement_officer_status(
    officer_id: str,
    payload: AdminOfficerStatusPayload,
    admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await update_admin_officer_status(db, officer_id, payload, admin)


@router.get("/placement/drives", response_model=AdminDrivesListResponse)
async def admin_placement_drives(
    search: str = Query("", max_length=150),
    college_id: str = Query("", max_length=120),
    status_filter: str = Query("all", alias="status", max_length=40),
    academic_year: str = Query("", max_length=40),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await list_admin_drives(
        db,
        search=search,
        college_id=college_id,
        status_filter=status_filter,
        academic_year=academic_year,
        page=page,
        page_size=page_size,
    )


@router.get("/placement/activities", response_model=AdminPlacementActivitiesResponse)
async def admin_placement_activities(
    category: str = Query("all", pattern="^(all|drive|company|job|internship|interview|announcement)$"),
    college_id: str = Query("", max_length=120),
    limit: int = Query(30, ge=1, le=100),
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_admin_placement_activities(db, category=category, college_id=college_id, limit=limit)


@router.get("/placement/statistics", response_model=AdminPlacementStatisticsResponse)
async def admin_placement_statistics(
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_admin_placement_statistics(db)


# ── MODULE 3: RESUME MANAGEMENT ──────────────────────────────────────────────

@router.get("/resumes/statistics", response_model=AdminResumeAnalyticsResponse)
async def admin_resumes_statistics(
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_admin_resume_stats_and_analytics(db)


@router.get("/resumes", response_model=AdminResumesListResponse)
async def admin_list_resumes(
    search: str = Query("", max_length=150),
    file_format: str = Query("all", pattern="^(all|ALL|pdf|PDF|docx|DOCX|doc|DOC|builder|BUILDER|unknown|UNKNOWN)$"),
    processing_status: str = Query("all", alias="status", pattern="^(all|completed|pending|failed)$"),
    date_from: str = Query("", max_length=32),
    date_to: str = Query("", max_length=32),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await list_admin_resumes(
        db,
        search=search,
        file_format=file_format,
        processing_status=processing_status,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )


@router.get("/resumes/{resume_id}", response_model=AdminResumeDetailResponse)
async def admin_get_resume_detail(
    resume_id: str,
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_admin_resume_detail(db, resume_id)


@router.get("/resumes/{resume_id}/history", response_model=AdminResumeHistoryResponse)
async def admin_get_resume_history(
    resume_id: str,
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_admin_resume_history(db, resume_id)


@router.get("/resumes/{resume_id}/access", response_model=AdminResumeAccessResponse)
async def admin_get_resume_access(
    resume_id: str,
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_admin_resume_access(db, resume_id)


@router.post("/resumes/{resume_id}/retry", response_model=AdminResumeRetryResponse)
async def admin_retry_resume(
    resume_id: str,
    admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await retry_failed_admin_resume(db, resume_id, admin)
