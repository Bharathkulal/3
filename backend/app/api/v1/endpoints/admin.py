"""
app/api/v1/endpoints/admin.py
-----------------------------
Admin Portal Dashboard endpoints (Stage 1).
All endpoints require authorized platform admin access via `get_current_admin`.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.v1.endpoints.auth import get_current_admin
from app.db.mongodb import get_database
from app.schemas.admin import (
    AdminAIStatsResponse,
    AdminApplicationStatsResponse,
    AdminOverviewResponse,
    AdminPlatformActivityResponse,
    AdminRecentActivitiesResponse,
    AdminRecentUsersResponse,
    AdminResumeStatsResponse,
    AdminSystemHealthResponse,
    AdminUserStatsResponse,
)
from app.services.admin_dashboard_service import (
    get_admin_ai_statistics,
    get_admin_application_statistics,
    get_admin_overview,
    get_admin_platform_activity,
    get_admin_recent_activities,
    get_admin_recent_users,
    get_admin_resume_statistics,
    get_admin_system_health,
    get_admin_user_statistics,
)

router = APIRouter(prefix="/admin/dashboard", tags=["Admin Dashboard"])


@router.get("/overview", response_model=AdminOverviewResponse)
async def admin_dashboard_overview(
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_admin_overview(db)


@router.get("/user-statistics", response_model=AdminUserStatsResponse)
async def admin_user_statistics(
    range: str = Query("6m", pattern="^(30d|6m|12m)$"),
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_admin_user_statistics(db, range_str=range)


@router.get("/resume-statistics", response_model=AdminResumeStatsResponse)
async def admin_resume_statistics(
    range: str = Query("6m", pattern="^(30d|6m|12m)$"),
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_admin_resume_statistics(db, range_str=range)


@router.get("/application-statistics", response_model=AdminApplicationStatsResponse)
async def admin_application_statistics(
    range: str = Query("6m", pattern="^(30d|6m|12m)$"),
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_admin_application_statistics(db, range_str=range)


@router.get("/platform-activity", response_model=AdminPlatformActivityResponse)
async def admin_platform_activity(
    range: str = Query("30d", pattern="^(30d|90d|12m)$"),
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_admin_platform_activity(db, range_str=range)


@router.get("/recent-users", response_model=AdminRecentUsersResponse)
async def admin_recent_users(
    search: str = Query("", max_length=120),
    role: str = Query("student", pattern="^(student|placement_officer|admin|all)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(5, ge=1, le=50),
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_admin_recent_users(db, search=search, role=role, page=page, page_size=page_size)


@router.get("/recent-activities", response_model=AdminRecentActivitiesResponse)
async def admin_recent_activities(
    limit: int = Query(12, ge=1, le=50),
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_admin_recent_activities(db, limit=limit)


@router.get("/system-health", response_model=AdminSystemHealthResponse)
async def admin_system_health(
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_admin_system_health(db)


@router.get("/ai-statistics", response_model=AdminAIStatsResponse)
async def admin_ai_statistics(
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_admin_ai_statistics(db)
