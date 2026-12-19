"""
app/api/v1/endpoints/admin_system.py
------------------------------------
Stage 4 System Control endpoints:
  - Activity Logs (`/admin/activity-logs/*`)
  - Settings & Configuration (`/admin/settings/*`)
  - Authentication & Security (`/admin/security/*`)

Also provides a minimal non-secret `GET /platform/status` endpoint for
public maintenance mode / registration flags.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.v1.endpoints.auth import get_current_admin
from app.db.mongodb import get_database
from app.schemas.admin_system import (
    ActivityLogItem,
    ActivityLogsListResponse,
    ActivityLogStatsResponse,
    AdminSettingsResponse,
    AdminSettingsUpdatePayload,
    LoginActivityListResponse,
    SecurityAccountsListResponse,
    SecurityOverviewResponse,
    SettingsHistoryResponse,
    UserSessionsListResponse,
)
from app.services.admin_settings_service import (
    get_admin_settings_history,
    get_admin_settings_view,
    load_effective_settings_dict,
    update_admin_settings,
)
from app.services.admin_system_service import (
    get_activity_log_detail,
    get_activity_log_statistics,
    get_security_overview,
    list_active_sessions,
    list_activity_logs,
    list_login_activity,
    list_security_accounts,
    list_security_events,
    revoke_all_user_sessions,
    revoke_session_by_id,
)

router = APIRouter(prefix="/admin", tags=["Admin System Control"])
public_router = APIRouter(prefix="/platform", tags=["Platform Status"])


@public_router.get("/status")
async def get_public_platform_status(db: AsyncIOMotorDatabase = Depends(get_database)):
    """Return safe, non-secret public platform flags."""
    cfg = await load_effective_settings_dict(db)
    return {
        "app_name": cfg["general"].get("app_name", "BIMBA AI"),
        "maintenance_mode": bool(cfg["general"].get("maintenance_mode", False)),
        "student_registration_enabled": bool(cfg["platform"].get("student_registration_enabled", True)),
        "placement_portal_enabled": bool(cfg["platform"].get("placement_portal_enabled", True)),
        "resume_upload_enabled": bool(cfg["platform"].get("resume_upload_enabled", True)),
        "jobs_module_enabled": bool(cfg["platform"].get("jobs_module_enabled", True)),
        "ai_features_enabled": bool(cfg["ai_flags"].get("ai_features_enabled", True)),
    }


# ── 1. ACTIVITY LOGS ─────────────────────────────────────────────────────────

@router.get("/activity-logs/statistics", response_model=ActivityLogStatsResponse)
async def admin_activity_logs_stats(
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_activity_log_statistics(db)


@router.get("/activity-logs", response_model=ActivityLogsListResponse)
async def admin_activity_logs_list(
    search: str = Query("", max_length=150),
    role: str = Query("all", max_length=40),
    module: str = Query("all", max_length=60),
    action: str = Query("all", max_length=80),
    status_filter: str = Query("all", alias="status", pattern="^(all|success|failed)$"),
    date_from: str = Query("", max_length=32),
    date_to: str = Query("", max_length=32),
    page: int = Query(1, ge=1),
    page_size: int = Query(15, ge=1, le=100),
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await list_activity_logs(
        db,
        search=search,
        role=role,
        module=module,
        action=action,
        status_filter=status_filter,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )


@router.get("/activity-logs/{activity_id}", response_model=ActivityLogItem)
async def admin_activity_log_detail(
    activity_id: str,
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_activity_log_detail(db, activity_id)


# ── 2. SETTINGS & CONFIGURATION ──────────────────────────────────────────────

@router.get("/settings", response_model=AdminSettingsResponse)
async def admin_get_settings(
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_admin_settings_view(db)


@router.patch("/settings", response_model=AdminSettingsResponse)
async def admin_update_settings(
    payload: AdminSettingsUpdatePayload,
    admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await update_admin_settings(db, payload, admin)


@router.get("/settings/history", response_model=SettingsHistoryResponse)
async def admin_settings_history(
    limit: int = Query(30, ge=1, le=100),
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_admin_settings_history(db, limit=limit)


# ── 3. AUTHENTICATION & SECURITY ─────────────────────────────────────────────

@router.get("/security/overview", response_model=SecurityOverviewResponse)
async def admin_security_overview(
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_security_overview(db)


@router.get("/security/login-activity", response_model=LoginActivityListResponse)
async def admin_security_login_activity(
    search: str = Query("", max_length=150),
    status_filter: str = Query("all", alias="status", pattern="^(all|success|failed)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(15, ge=1, le=100),
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await list_login_activity(db, search=search, status_filter=status_filter, page=page, page_size=page_size)


@router.get("/security/events", response_model=ActivityLogsListResponse)
async def admin_security_events(
    limit: int = Query(40, ge=1, le=100),
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await list_security_events(db, limit=limit)


@router.get("/security/accounts", response_model=SecurityAccountsListResponse)
async def admin_security_accounts(
    search: str = Query("", max_length=150),
    status_filter: str = Query("all", alias="status", pattern="^(all|active|inactive|suspended)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(15, ge=1, le=100),
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await list_security_accounts(db, search=search, status_filter=status_filter, page=page, page_size=page_size)


@router.get("/security/sessions", response_model=UserSessionsListResponse)
async def admin_security_sessions(
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await list_active_sessions(db)


@router.delete("/security/sessions/{session_id}")
async def admin_security_revoke_session(
    session_id: str,
    admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await revoke_session_by_id(db, session_id, admin)


@router.delete("/security/accounts/{user_id}/sessions")
async def admin_security_revoke_all_user_sessions(
    user_id: str,
    admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await revoke_all_user_sessions(db, user_id, admin)
