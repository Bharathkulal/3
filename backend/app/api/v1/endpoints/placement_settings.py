"""
app/api/v1/endpoints/placement_settings.py
-------------------------------------------
Dedicated FastAPI routers for the Placement Officer Settings & RBAC Module:
  - `/placement/settings`
  - `/placement/settings/users`
  - `/placement/settings/roles`
  - `/placement/settings/permissions`
  - `/placement/settings/departments`
  - `/placement/settings/academic-years`
  - `/placement/settings/audit-logs`

Mounted under both `/api` and `/api/v1`.
"""
from __future__ import annotations

import base64
import csv
import io
from datetime import datetime, timezone
from typing import List, Optional

from bson import Binary, ObjectId
from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.v1.endpoints.auth import get_current_placement_officer
from app.api.v1.endpoints.placement import _resolve_officer_college
from app.db.mongodb import get_database
from app.schemas.placement_settings import (
    ADMIN_ROLES,
    RBAC_ACTIONS,
    RBAC_MODULES,
    AcademicYearConfigItem,
    AcademicYearConfigPayload,
    AuditLogsListResponse,
    CombinedSettingsUpdatePayload,
    DataManagementStatusResponse,
    DataRetentionSettingsPayload,
    DepartmentCreatePayload,
    DepartmentItemResponse,
    DepartmentUpdatePayload,
    GeneralSettingsPayload,
    LoginActivityItem,
    NotificationSettingsPayload,
    OfficerAccountCreatePayload,
    OfficerAccountItem,
    OfficerAccountUpdatePayload,
    OfficerPasswordResetPayload,
    PermissionMatrixUpdatePayload,
    RoleCreatePayload,
    RoleDefinitionItem,
    SecuritySettingsPayload,
    SettingsPortalOverviewResponse,
)
from app.services.placement_companies_service import normalize_logo_src, validate_company_logo_image
from app.services.placement_settings_service import (
    build_settings_overview,
    create_college_department,
    create_college_officer_account,
    create_custom_role,
    default_academic_year,
    get_data_management_status,
    get_permissions_for_officer,
    list_college_academic_years,
    list_college_audit_logs,
    list_college_departments,
    list_college_officer_accounts,
    list_college_roles,
    list_login_activities,
    require_placement_permission,
    reset_college_officer_password,
    resolve_officer_admin_role,
    update_college_department,
    update_college_officer_account,
    update_portal_settings_combined,
    update_role_permissions,
    upsert_academic_year_config,
    write_audit_log,
)
from app.services.placement_students_service import export_students_bytes, load_college_students_dataset
from app.services.storage_service import upload_company_logo_asset

settings_router = APIRouter(prefix="/placement/settings", tags=["Placement Settings"])
users_router = APIRouter(prefix="/placement/settings/users", tags=["Placement Settings - Users"])
roles_router = APIRouter(prefix="/placement/settings/roles", tags=["Placement Settings - Roles"])
permissions_router = APIRouter(prefix="/placement/settings/permissions", tags=["Placement Settings - Permissions"])
departments_router = APIRouter(prefix="/placement/settings/departments", tags=["Placement Settings - Departments"])
academic_years_router = APIRouter(prefix="/placement/settings/academic-years", tags=["Placement Settings - Academic Years"])
audit_logs_router = APIRouter(prefix="/placement/settings/audit-logs", tags=["Placement Settings - Audit Logs"])


# ── Current Officer Permissions Introspection ─────────────────────────────────


@settings_router.get("/me/permissions")
async def get_my_permissions(
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    admin_role, perms = await get_permissions_for_officer(db, current_officer)
    return {
        "user_id": str(current_officer["_id"]),
        "full_name": str(current_officer.get("full_name") or "Placement Officer"),
        "admin_role": admin_role,
        "assigned_departments": list(current_officer.get("assigned_departments") or []),
        "permissions": perms,
    }


# ── Overview, General, Notifications, Security & Data Management ──────────────


@settings_router.get("", response_model=SettingsPortalOverviewResponse)
@settings_router.get("/", response_model=SettingsPortalOverviewResponse, include_in_schema=False)
async def get_settings_overview(
    current_officer: dict = Depends(require_placement_permission("settings", "view")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await build_settings_overview(db, college_id, college_name, current_officer)


@settings_router.put("", response_model=SettingsPortalOverviewResponse)
@settings_router.put("/", response_model=SettingsPortalOverviewResponse, include_in_schema=False)
async def put_settings_combined(
    payload: CombinedSettingsUpdatePayload,
    current_officer: dict = Depends(require_placement_permission("settings", "edit")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await update_portal_settings_combined(db, college_id, college_name, current_officer, payload)


@settings_router.post("/general/reset", response_model=SettingsPortalOverviewResponse)
async def reset_general_settings(
    current_officer: dict = Depends(require_placement_permission("settings", "edit")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    defaults = GeneralSettingsPayload(
        college_name=college_name,
        college_logo="",
        college_address="",
        contact_email="",
        contact_number="",
        institution_website="",
        placement_department_info="",
        current_academic_year=default_academic_year(),
        graduation_batch="",
    )
    res = await update_portal_settings_combined(
        db,
        college_id,
        college_name,
        current_officer,
        CombinedSettingsUpdatePayload(general=defaults),
    )
    await write_audit_log(
        db,
        college_id=college_id,
        user=current_officer,
        action="General Settings Reset",
        module="Settings",
        description="Reset general college settings to defaults",
    )
    return res


@settings_router.post("/logo", response_model=SettingsPortalOverviewResponse)
async def upload_college_logo(
    file: UploadFile = File(...),
    current_officer: dict = Depends(require_placement_permission("settings", "edit")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    raw = await file.read()
    clean_name = file.filename or "college-logo.png"
    try:
        mime = validate_company_logo_image(clean_name, raw)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    cloud = upload_company_logo_asset(file_bytes=raw, filename=clean_name, college_id=college_id)
    if cloud and cloud.get("url"):
        logo_val = normalize_logo_src(cloud["url"]) or cloud["url"]
    elif getattr(db, "company_logos", None) is not None:
        logo_res = await db.company_logos.insert_one({
            "college_id": college_id,
            "filename": clean_name,
            "content_type": mime,
            "data": Binary(raw),
            "created_at": datetime.now(timezone.utc),
        })
        logo_val = f"/api/placement/companies/logos/{str(logo_res.inserted_id)}"
    else:
        logo_val = f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"

    doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    gen = dict(doc.get("general") or {})
    gen.setdefault("college_name", doc.get("college_name") or college_name)
    gen.setdefault("current_academic_year", doc.get("default_academic_year") or default_academic_year())
    gen["college_logo"] = logo_val

    await db.placement_settings.update_one(
        {"college_id": college_id},
        {"$set": {"general": gen, "updated_at": datetime.now(timezone.utc)}},
        upsert=True,
    )
    await write_audit_log(
        db,
        college_id=college_id,
        user=current_officer,
        action="College Logo Uploaded",
        module="Settings",
        description=clean_name,
    )
    return await build_settings_overview(db, college_id, college_name, current_officer)


@settings_router.put("/notifications", response_model=SettingsPortalOverviewResponse)
async def update_notification_settings(
    payload: NotificationSettingsPayload,
    current_officer: dict = Depends(require_placement_permission("settings", "edit")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await update_portal_settings_combined(
        db,
        college_id,
        college_name,
        current_officer,
        CombinedSettingsUpdatePayload(notifications=payload),
    )


@settings_router.put("/security", response_model=SettingsPortalOverviewResponse)
async def update_security_settings(
    payload: SecuritySettingsPayload,
    current_officer: dict = Depends(require_placement_permission("settings", "manage")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await update_portal_settings_combined(
        db,
        college_id,
        college_name,
        current_officer,
        CombinedSettingsUpdatePayload(security=payload),
    )


@settings_router.get("/security/login-activity", response_model=List[LoginActivityItem])
async def get_security_login_activity(
    limit: int = Query(30, ge=1, le=100),
    current_officer: dict = Depends(require_placement_permission("settings", "view")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, _ = _resolve_officer_college(current_officer)
    return await list_login_activities(db, college_id, limit=limit)


@settings_router.get("/data-management", response_model=DataManagementStatusResponse)
async def get_data_management(
    current_officer: dict = Depends(require_placement_permission("settings", "view")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await get_data_management_status(db, college_id, college_name)


@settings_router.put("/data-management", response_model=SettingsPortalOverviewResponse)
async def update_data_management(
    payload: DataRetentionSettingsPayload,
    current_officer: dict = Depends(require_placement_permission("settings", "manage")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await update_portal_settings_combined(
        db,
        college_id,
        college_name,
        current_officer,
        CombinedSettingsUpdatePayload(data_management=payload),
    )


@settings_router.get("/data-management/export-students")
async def data_mgmt_export_students(
    format: str = Query("csv"),
    current_officer: dict = Depends(require_placement_permission("reports_export", "export")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    def_ay = str(doc.get("default_academic_year") or default_academic_year()).strip()
    min_cgpa = float(doc.get("min_eligible_cgpa") or 6.0)
    max_bl = int(doc["max_backlogs"]) if doc.get("max_backlogs") is not None else None
    dataset = await load_college_students_dataset(
        db=db,
        college_id=college_id,
        college_name=college_name,
        default_academic_year=def_ay,
        min_cgpa=min_cgpa,
        max_backlogs=max_bl,
    )
    students = dataset["items"]
    raw_bytes, media_type, fname = export_students_bytes(students, format)
    await write_audit_log(
        db,
        college_id=college_id,
        user=current_officer,
        action="Data Export",
        module="Data Management",
        description=f"Exported {len(students)} student record(s) as {format.upper()}",
    )
    return Response(
        content=raw_bytes,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


# ── Users Router (/placement/settings/users) ──────────────────────────────────


@users_router.get("", response_model=List[OfficerAccountItem])
@users_router.get("/", response_model=List[OfficerAccountItem], include_in_schema=False)
async def list_officer_users(
    current_officer: dict = Depends(require_placement_permission("settings", "view")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await list_college_officer_accounts(db, college_id, college_name)


@users_router.post("", response_model=OfficerAccountItem, status_code=status.HTTP_201_CREATED)
@users_router.post("/", response_model=OfficerAccountItem, status_code=status.HTTP_201_CREATED, include_in_schema=False)
async def create_officer_user(
    payload: OfficerAccountCreatePayload,
    current_officer: dict = Depends(require_placement_permission("settings", "manage")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await create_college_officer_account(db, college_id, college_name, current_officer, payload)


@users_router.put("/{user_id}", response_model=OfficerAccountItem)
async def update_officer_user(
    user_id: str,
    payload: OfficerAccountUpdatePayload,
    current_officer: dict = Depends(require_placement_permission("settings", "manage")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await update_college_officer_account(db, college_id, college_name, user_id, current_officer, payload)


@users_router.patch("/{user_id}/toggle-active", response_model=OfficerAccountItem)
async def toggle_officer_user_active(
    user_id: str,
    is_active: bool = Query(...),
    current_officer: dict = Depends(require_placement_permission("settings", "manage")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await update_college_officer_account(
        db,
        college_id,
        college_name,
        user_id,
        current_officer,
        OfficerAccountUpdatePayload(is_active=is_active),
    )


@users_router.post("/{user_id}/reset-password")
async def reset_officer_password(
    user_id: str,
    payload: OfficerPasswordResetPayload,
    current_officer: dict = Depends(require_placement_permission("settings", "manage")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await reset_college_officer_password(db, college_id, college_name, user_id, current_officer, payload.new_password)


# ── Roles Router (/placement/settings/roles) ──────────────────────────────────


@roles_router.get("", response_model=List[RoleDefinitionItem])
@roles_router.get("/", response_model=List[RoleDefinitionItem], include_in_schema=False)
async def list_roles(
    current_officer: dict = Depends(require_placement_permission("settings", "view")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await list_college_roles(db, college_id, college_name)


@roles_router.post("", response_model=RoleDefinitionItem, status_code=status.HTTP_201_CREATED)
@roles_router.post("/", response_model=RoleDefinitionItem, status_code=status.HTTP_201_CREATED, include_in_schema=False)
async def create_role(
    payload: RoleCreatePayload,
    current_officer: dict = Depends(require_placement_permission("settings", "manage")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    if resolve_officer_admin_role(current_officer) != "Super Admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only Super Admin can create roles.")
    college_id, college_name = _resolve_officer_college(current_officer)
    return await create_custom_role(db, college_id, college_name, current_officer, payload)


# ── Permissions Matrix Router (/placement/settings/permissions) ───────────────


@permissions_router.get("")
@permissions_router.get("/", include_in_schema=False)
async def get_permissions_matrix(
    current_officer: dict = Depends(require_placement_permission("settings", "view")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    roles = await list_college_roles(db, college_id, college_name)
    return {
        "modules": RBAC_MODULES,
        "actions": RBAC_ACTIONS,
        "roles": roles,
    }


@permissions_router.put("", response_model=RoleDefinitionItem)
@permissions_router.put("/", response_model=RoleDefinitionItem, include_in_schema=False)
async def put_role_permissions(
    payload: PermissionMatrixUpdatePayload,
    current_officer: dict = Depends(require_placement_permission("settings", "manage")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await update_role_permissions(
        db, college_id, college_name, current_officer, payload.role_name, payload.permissions
    )


# ── Departments Router (/placement/settings/departments) ──────────────────────


@departments_router.get("", response_model=List[DepartmentItemResponse])
@departments_router.get("/", response_model=List[DepartmentItemResponse], include_in_schema=False)
async def get_departments(
    current_officer: dict = Depends(require_placement_permission("settings", "view")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await list_college_departments(db, college_id, college_name, auto_seed=True)


@departments_router.post("", response_model=DepartmentItemResponse, status_code=status.HTTP_201_CREATED)
@departments_router.post("/", response_model=DepartmentItemResponse, status_code=status.HTTP_201_CREATED, include_in_schema=False)
async def post_department(
    payload: DepartmentCreatePayload,
    current_officer: dict = Depends(require_placement_permission("settings", "manage")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await create_college_department(db, college_id, college_name, current_officer, payload)


@departments_router.put("/{dept_id}", response_model=DepartmentItemResponse)
async def put_department(
    dept_id: str,
    payload: DepartmentUpdatePayload,
    current_officer: dict = Depends(require_placement_permission("settings", "manage")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await update_college_department(db, college_id, college_name, dept_id, current_officer, payload)


@departments_router.patch("/{dept_id}/toggle-active", response_model=DepartmentItemResponse)
async def toggle_department_active(
    dept_id: str,
    is_active: bool = Query(...),
    current_officer: dict = Depends(require_placement_permission("settings", "manage")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await update_college_department(
        db, college_id, college_name, dept_id, current_officer, DepartmentUpdatePayload(is_active=is_active)
    )


# ── Academic Years Router (/placement/settings/academic-years) ────────────────


@academic_years_router.get("", response_model=List[AcademicYearConfigItem])
@academic_years_router.get("/", response_model=List[AcademicYearConfigItem], include_in_schema=False)
async def get_academic_years(
    current_officer: dict = Depends(require_placement_permission("settings", "view")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await list_college_academic_years(db, college_id, college_name)


@academic_years_router.post("", response_model=AcademicYearConfigItem, status_code=status.HTTP_201_CREATED)
@academic_years_router.post("/", response_model=AcademicYearConfigItem, status_code=status.HTTP_201_CREATED, include_in_schema=False)
async def create_academic_year(
    payload: AcademicYearConfigPayload,
    current_officer: dict = Depends(require_placement_permission("settings", "manage")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await upsert_academic_year_config(db, college_id, college_name, current_officer, payload)


@academic_years_router.put("/{year_id}", response_model=AcademicYearConfigItem)
async def update_academic_year(
    year_id: str,
    payload: AcademicYearConfigPayload,
    current_officer: dict = Depends(require_placement_permission("settings", "manage")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await upsert_academic_year_config(db, college_id, college_name, current_officer, payload, year_id=year_id)


@academic_years_router.delete("/{year_id}")
async def delete_academic_year(
    year_id: str,
    current_officer: dict = Depends(require_placement_permission("settings", "manage")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, _ = _resolve_officer_college(current_officer)
    col = getattr(db, "placement_academic_years", None)
    try:
        oid = ObjectId(year_id)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid academic year ID.")
    existing = await col.find_one({"_id": oid, "college_id": college_id}) if col is not None else None
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Academic year not found.")
    if existing.get("is_current"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot delete the active current academic year.")
    await col.delete_one({"_id": oid, "college_id": college_id})
    await write_audit_log(
        db,
        college_id=college_id,
        user=current_officer,
        action="Academic Year Deleted",
        module="Academic Years",
        description=str(existing.get("year_label") or year_id),
    )
    return {"deleted": True, "id": year_id}


# ── Audit Logs Router (/placement/settings/audit-logs — Read-Only!) ───────────


@audit_logs_router.get("", response_model=AuditLogsListResponse)
@audit_logs_router.get("/", response_model=AuditLogsListResponse, include_in_schema=False)
async def get_audit_logs(
    module: str = Query("all", max_length=60),
    search: str = Query("", max_length=120),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    current_officer: dict = Depends(require_placement_permission("settings", "view")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, _ = _resolve_officer_college(current_officer)
    return await list_college_audit_logs(db, college_id, module_filter=module, search=search, page=page, page_size=page_size)


@audit_logs_router.get("/export")
async def export_audit_logs_csv(
    module: str = Query("all"),
    search: str = Query(""),
    current_officer: dict = Depends(require_placement_permission("reports_export", "export")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, _ = _resolve_officer_college(current_officer)
    data = await list_college_audit_logs(db, college_id, module_filter=module, search=search, page=1, page_size=5000)
    sbuf = io.StringIO()
    w = csv.writer(sbuf)
    w.writerow(["Timestamp", "User", "Role", "Module", "Action", "Description"])
    for item in data.items:
        w.writerow([item.timestamp, item.user_name, item.user_role, item.module, item.action, item.description])
    await write_audit_log(
        db,
        college_id=college_id,
        user=current_officer,
        action="Audit Logs Exported",
        module="Audit Logs",
        description=f"Exported {len(data.items)} audit log rows",
    )
    return Response(
        content=sbuf.getvalue().encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="Placement_Audit_Logs.csv"'},
    )
