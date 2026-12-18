"""
app/services/placement_settings_service.py
------------------------------------------
Service layer for Placement Officer Settings, Dynamic RBAC Permissions,
User & Role Administration, Department Management, Academic Years,
Security Settings, Data Management, and Immutable Audit Logs.
"""
from __future__ import annotations

import logging
import math
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from bson import ObjectId
from fastapi import Depends, HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.v1.endpoints.auth import get_current_placement_officer
from app.core.security import hash_password
from app.db.mongodb import get_database
from app.schemas.placement_settings import (
    ADMIN_ROLES,
    RBAC_ACTIONS,
    RBAC_MODULES,
    AcademicYearConfigItem,
    AcademicYearConfigPayload,
    AuditLogItem,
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
    RoleCreatePayload,
    RoleDefinitionItem,
    SecuritySettingsPayload,
    SettingsDashboardSummary,
    SettingsPortalOverviewResponse,
)
from app.services.placement_students_service import (
    belongs_to_college,
    extract_student_department,
)

logger = logging.getLogger(__name__)


def _iso_str(val: Any) -> str:
    if isinstance(val, datetime):
        return val.astimezone(timezone.utc).isoformat() if val.tzinfo else val.replace(tzinfo=timezone.utc).isoformat()
    if val is not None and hasattr(val, "isoformat"):
        return str(val.isoformat())
    return str(val or "")


def default_academic_year() -> str:
    now = datetime.now(timezone.utc)
    start_yr = now.year if now.month >= 6 else now.year - 1
    return f"{start_yr}-{str(start_yr + 1)[-2:]}"


def _empty_matrix(default_val: bool = False) -> Dict[str, Dict[str, bool]]:
    return {m: {a: default_val for a in RBAC_ACTIONS} for m in RBAC_MODULES}


def build_default_role_permissions(role_name: str) -> Dict[str, Dict[str, bool]]:
    r = role_name.strip()
    if r == "Super Admin":
        return _empty_matrix(True)

    if r == "Placement Head":
        m = _empty_matrix(False)
        for mod in RBAC_MODULES:
            if mod == "settings":
                m[mod] = {"view": True, "create": False, "edit": True, "delete": False, "export": True, "manage": False}
            else:
                m[mod] = {a: True for a in RBAC_ACTIONS}
        return m

    if r == "Placement Officer":
        m = _empty_matrix(False)
        for mod in RBAC_MODULES:
            if mod == "settings":
                m[mod] = {"view": True, "create": False, "edit": False, "delete": False, "export": False, "manage": False}
            else:
                m[mod] = {"view": True, "create": True, "edit": True, "delete": False, "export": True, "manage": False}
        return m

    if r == "Department Coordinator":
        m = _empty_matrix(False)
        for mod in ("dashboard", "company_management", "job_internship_management", "placement_analytics", "reports_export"):
            m[mod] = {"view": True, "create": False, "edit": False, "delete": False, "export": mod == "reports_export", "manage": False}
        for mod in ("student_management", "placement_drives", "interview_management", "application_tracking", "announcements"):
            m[mod] = {"view": True, "create": True, "edit": True, "delete": False, "export": True, "manage": False}
        return m

    # Viewer
    m = _empty_matrix(False)
    for mod in RBAC_MODULES:
        if mod != "settings":
            m[mod]["view"] = True
    return m


SYSTEM_ROLE_DESCRIPTIONS = {
    "Super Admin": "Full administrative authority across all placement modules, RBAC permissions, users, and audit logs.",
    "Placement Head": "Full operational control over drives, companies, students, interviews, analytics, and announcements.",
    "Placement Officer": "Manage students, companies, drives, interviews, announcements, and reports.",
    "Department Coordinator": "Coordinate department student records, eligibility, drive participation, and communications.",
    "Viewer": "Read-only portal access for faculty observers and management.",
}


def _role_key(role_name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", role_name.strip().lower()).strip("_")


def resolve_officer_admin_role(user_doc: dict) -> str:
    raw = str(user_doc.get("admin_role") or "").strip()
    if raw:
        return raw
    # Legacy / seeded placement_officer accounts without explicit admin_role act as Super Admin
    return "Super Admin"


async def ensure_default_roles_for_college(db: AsyncIOMotorDatabase, college_id: str) -> List[dict]:
    roles_col = getattr(db, "placement_roles", None)
    now = datetime.now(timezone.utc)
    if roles_col is None:
        return [
            {
                "college_id": college_id,
                "role_key": _role_key(rname),
                "role_name": rname,
                "description": SYSTEM_ROLE_DESCRIPTIONS[rname],
                "is_system_role": True,
                "permissions": build_default_role_permissions(rname),
                "created_at": now,
                "updated_at": now,
            }
            for rname in ADMIN_ROLES
        ]

    existing = [r async for r in roles_col.find({"college_id": college_id})]
    by_key = {str(r.get("role_key") or ""): r for r in existing}
    for rname in ADMIN_ROLES:
        rk = _role_key(rname)
        if rk not in by_key:
            doc = {
                "college_id": college_id,
                "role_key": rk,
                "role_name": rname,
                "description": SYSTEM_ROLE_DESCRIPTIONS[rname],
                "is_system_role": True,
                "permissions": build_default_role_permissions(rname),
                "created_at": now,
                "updated_at": now,
            }
            await roles_col.insert_one(doc)
            existing.append(doc)
    return existing


async def get_permissions_for_officer(
    db: AsyncIOMotorDatabase,
    officer: dict,
) -> Tuple[str, Dict[str, Dict[str, bool]]]:
    college_id = str(officer.get("college_id") or "").strip()
    admin_role = resolve_officer_admin_role(officer)
    rk = _role_key(admin_role)
    roles = await ensure_default_roles_for_college(db, college_id)
    matched = next((r for r in roles if r.get("role_key") == rk or str(r.get("role_name") or "").lower() == admin_role.lower()), None)
    if matched and isinstance(matched.get("permissions"), dict):
        return admin_role, matched["permissions"]
    return admin_role, build_default_role_permissions(admin_role)


def require_placement_permission(module: str, action: str = "view") -> Callable[..., Any]:
    """Backend RBAC dependency enforcing dynamic permissions for placement officers."""

    async def _dependency(
        current_officer: dict = Depends(get_current_placement_officer),
        db: AsyncIOMotorDatabase = Depends(get_database),
    ) -> dict:
        admin_role, perms = await get_permissions_for_officer(db, current_officer)
        if admin_role == "Super Admin":
            allowed = True
        else:
            allowed = bool((perms.get(module) or {}).get(action, False))

        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: role '{admin_role}' lacks '{action}' permission on '{module}'.",
            )
        current_officer["_resolved_admin_role"] = admin_role
        current_officer["_resolved_permissions"] = perms
        return current_officer

    return _dependency


async def write_audit_log(
    db: AsyncIOMotorDatabase,
    *,
    college_id: str,
    user: Optional[dict],
    action: str,
    module: str,
    description: str = "",
) -> None:
    col = getattr(db, "placement_audit_logs", None)
    if col is None:
        return
    now = datetime.now(timezone.utc)
    uid = str(user.get("_id") or "") if user else ""
    uname = str(user.get("full_name") or user.get("username") or "System") if user else "System"
    urole = resolve_officer_admin_role(user) if user and user.get("role") == "placement_officer" else (str(user.get("role") or "") if user else "System")
    await col.insert_one({
        "college_id": college_id,
        "user_id": uid,
        "user_name": uname,
        "user_role": urole,
        "action": action,
        "module": module,
        "description": description,
        "created_at": now,
    })


async def record_login_activity(
    db: AsyncIOMotorDatabase,
    *,
    college_id: str,
    identifier: str,
    user: Optional[dict],
    status_str: str,
    reason: str = "",
    ip_address: str = "",
) -> None:
    now = datetime.now(timezone.utc)
    act_col = getattr(db, "placement_login_activity", None)
    if act_col is not None:
        await act_col.insert_one({
            "college_id": college_id or str((user or {}).get("college_id") or ""),
            "user_id": str((user or {}).get("_id") or ""),
            "identifier": identifier,
            "user_name": str((user or {}).get("full_name") or identifier),
            "status": status_str,
            "reason": reason,
            "ip_address": ip_address,
            "created_at": now,
        })
    if user and user.get("role") == "placement_officer":
        cid = str(user.get("college_id") or college_id or "")
        if status_str == "success":
            await db.users.update_one({"_id": user["_id"]}, {"$set": {"last_login_at": now}})
            await write_audit_log(
                db,
                college_id=cid,
                user=user,
                action="User Login",
                module="Security",
                description=f"Authenticated login from {ip_address or 'client'}",
            )
        else:
            await write_audit_log(
                db,
                college_id=cid,
                user=user,
                action="Failed Login Attempt",
                module="Security",
                description=reason or f"Invalid credentials from {ip_address or 'client'}",
            )


def _extract_security_settings(doc: dict) -> SecuritySettingsPayload:
    sec = doc.get("security") if isinstance(doc.get("security"), dict) else {}
    return SecuritySettingsPayload(**{k: sec[k] for k in sec if k in SecuritySettingsPayload.model_fields})


def validate_password_against_policy(password: str, policy: SecuritySettingsPayload) -> None:
    if len(password or "") < policy.min_password_length:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Password must be at least {policy.min_password_length} characters long.",
        )
    if policy.require_uppercase and not re.search(r"[A-Z]", password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must contain at least one uppercase letter.",
        )
    if policy.require_number and not re.search(r"\d", password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must contain at least one numeric digit.",
        )
    if policy.require_special_char and not re.search(r"[^A-Za-z0-9]", password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must contain at least one special character.",
        )


def _extract_general_settings(doc: dict, college_name: str) -> GeneralSettingsPayload:
    gen = doc.get("general") if isinstance(doc.get("general"), dict) else {}
    def_ay = str(doc.get("default_academic_year") or default_academic_year()).strip()
    return GeneralSettingsPayload(
        college_name=str(gen.get("college_name") or doc.get("college_name") or college_name),
        college_logo=str(gen.get("college_logo") or ""),
        college_address=str(gen.get("college_address") or ""),
        contact_email=str(gen.get("contact_email") or ""),
        contact_number=str(gen.get("contact_number") or ""),
        institution_website=str(gen.get("institution_website") or ""),
        placement_department_info=str(gen.get("placement_department_info") or ""),
        current_academic_year=str(gen.get("current_academic_year") or def_ay),
        graduation_batch=str(gen.get("graduation_batch") or ""),
    )


def _extract_notification_settings(doc: dict) -> NotificationSettingsPayload:
    notif = doc.get("notifications") if isinstance(doc.get("notifications"), dict) else {}
    legacy_email = bool(doc.get("email_notifications", True))
    return NotificationSettingsPayload(
        in_app_notifications=bool(notif.get("in_app_notifications", True)),
        email_notifications=bool(notif.get("email_notifications", legacy_email)),
        placement_drive_notifications=bool(notif.get("placement_drive_notifications", True)),
        interview_reminders=bool(notif.get("interview_reminders", True)),
        announcement_notifications=bool(notif.get("announcement_notifications", True)),
        application_status_notifications=bool(notif.get("application_status_notifications", True)),
    )


def _extract_data_settings(doc: dict) -> DataRetentionSettingsPayload:
    dm = doc.get("data_management") if isinstance(doc.get("data_management"), dict) else {}
    return DataRetentionSettingsPayload(**{k: dm[k] for k in dm if k in DataRetentionSettingsPayload.model_fields})


async def _load_college_officers(db: AsyncIOMotorDatabase, college_id: str, college_name: str) -> List[dict]:
    out: List[dict] = []
    async for u in db.users.find({"role": "placement_officer"}):
        if belongs_to_college(u.get("college_id"), u.get("college_name"), college_id, college_name):
            out.append(u)
    return out


async def build_settings_overview(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    current_officer: dict,
) -> SettingsPortalOverviewResponse:
    doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    general = _extract_general_settings(doc, college_name)
    notif = _extract_notification_settings(doc)
    security = _extract_security_settings(doc)
    data_mgmt = _extract_data_settings(doc)
    admin_role, perms = await get_permissions_for_officer(db, current_officer)

    officers = await _load_college_officers(db, college_id, college_name)
    active_officers = sum(1 for o in officers if o.get("is_active", True))
    coord_cnt = sum(1 for o in officers if o.get("is_active", True) and resolve_officer_admin_role(o) == "Department Coordinator")

    depts = await list_college_departments(db, college_id, college_name, auto_seed=True)
    active_depts = sum(1 for d in depts if d.is_active)

    now = datetime.now(timezone.utc)
    cutoff_24h = now - timedelta(hours=24)
    login_col = getattr(db, "placement_login_activity", None)
    failed_24h = 0
    if login_col is not None:
        async for row in login_col.find({"college_id": college_id, "status": "failed"}):
            ts = row.get("created_at")
            if isinstance(ts, datetime):
                ts_utc = ts.astimezone(timezone.utc) if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
                if ts_utc >= cutoff_24h:
                    failed_24h += 1

    audit_col = getattr(db, "placement_audit_logs", None)
    audit_cnt = await audit_col.count_documents({"college_id": college_id}) if audit_col is not None else 0

    sec_status = "2FA + Strict Policy Active" if security.optional_two_factor_auth and security.min_password_length >= 8 else "Standard Policy Active"
    if failed_24h >= security.max_failed_login_attempts:
        sec_status = f"Alert: {failed_24h} Failed Login(s) (24h)"

    min_cgpa = float(doc.get("min_eligible_cgpa") if doc.get("min_eligible_cgpa") is not None else 6.0)
    max_bl = int(doc["max_backlogs"]) if doc.get("max_backlogs") is not None else None

    return SettingsPortalOverviewResponse(
        college_id=college_id,
        college_name=general.college_name,
        default_academic_year=str(doc.get("default_academic_year") or general.current_academic_year),
        min_eligible_cgpa=min_cgpa,
        max_backlogs=max_bl,
        email_notifications=notif.email_notifications,
        updated_at=_iso_str(doc.get("updated_at")),
        summary=SettingsDashboardSummary(
            total_admin_users=len(officers),
            active_placement_officers=active_officers,
            department_coordinators=coord_cnt,
            active_departments=active_depts,
            current_academic_year=general.current_academic_year,
            security_status=sec_status,
            failed_logins_24h=failed_24h,
            total_audit_events=audit_cnt,
        ),
        general=general,
        notifications=notif,
        security=security,
        data_management=data_mgmt,
        my_role=admin_role,
        my_permissions=perms,
        my_assigned_departments=list(current_officer.get("assigned_departments") or []),
    )


async def update_portal_settings_combined(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    current_officer: dict,
    payload: CombinedSettingsUpdatePayload,
) -> SettingsPortalOverviewResponse:
    now = datetime.now(timezone.utc)
    existing = await db.placement_settings.find_one({"college_id": college_id}) or {}
    updates: Dict[str, Any] = {"college_id": college_id, "updated_at": now}

    if payload.default_academic_year is not None:
        updates["default_academic_year"] = payload.default_academic_year.strip()
    if payload.min_eligible_cgpa is not None:
        updates["min_eligible_cgpa"] = payload.min_eligible_cgpa
    if "max_backlogs" in payload.model_fields_set:
        updates["max_backlogs"] = payload.max_backlogs
    if payload.email_notifications is not None:
        updates["email_notifications"] = payload.email_notifications

    if payload.general is not None:
        gen_dict = payload.general.model_dump()
        updates["general"] = gen_dict
        updates["college_name"] = payload.general.college_name.strip()
        updates["default_academic_year"] = payload.general.current_academic_year.strip()
    else:
        updates.setdefault("college_name", existing.get("college_name") or college_name)

    if payload.notifications is not None:
        updates["notifications"] = payload.notifications.model_dump()
        updates["email_notifications"] = payload.notifications.email_notifications

    if payload.security is not None:
        updates["security"] = payload.security.model_dump()

    if payload.data_management is not None:
        updates["data_management"] = payload.data_management.model_dump()

    await db.placement_settings.update_one(
        {"college_id": college_id},
        {"$set": updates, "$setOnInsert": {"created_at": now}},
        upsert=True,
    )

    await write_audit_log(
        db,
        college_id=college_id,
        user=current_officer,
        action="Settings Updated",
        module="Settings",
        description="Updated college placement portal configuration",
    )
    return await build_settings_overview(db, college_id, college_name, current_officer)


# ── User & Role Management ────────────────────────────────────────────────────


async def list_college_officer_accounts(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
) -> List[OfficerAccountItem]:
    officers = await _load_college_officers(db, college_id, college_name)
    audit_col = getattr(db, "placement_audit_logs", None)
    counts_by_uid: Dict[str, int] = {}
    if audit_col is not None:
        async for row in audit_col.find({"college_id": college_id}):
            uid = str(row.get("user_id") or "")
            if uid:
                counts_by_uid[uid] = counts_by_uid.get(uid, 0) + 1

    out: List[OfficerAccountItem] = []
    for u in officers:
        uid = str(u["_id"])
        out.append(
            OfficerAccountItem(
                id=uid,
                full_name=str(u.get("full_name") or "Officer"),
                email=str(u.get("email") or ""),
                username=str(u.get("username") or ""),
                admin_role=resolve_officer_admin_role(u),
                designation=str(u.get("designation") or ""),
                phone=str(u.get("phone") or ""),
                assigned_departments=list(u.get("assigned_departments") or []),
                is_active=bool(u.get("is_active", True)),
                two_factor_enabled=bool(u.get("two_factor_enabled", False)),
                last_login_at=_iso_str(u.get("last_login_at")),
                recent_actions_count=counts_by_uid.get(uid, 0),
                created_at=_iso_str(u.get("created_at")),
            )
        )
    out.sort(key=lambda x: (0 if x.admin_role == "Super Admin" else 1, x.full_name.lower()))
    return out


async def _assert_not_removing_last_super_admin(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    target_uid: str,
) -> None:
    officers = await _load_college_officers(db, college_id, college_name)
    remaining_super = [
        o for o in officers
        if str(o["_id"]) != target_uid
        and bool(o.get("is_active", True))
        and resolve_officer_admin_role(o) == "Super Admin"
    ]
    if not remaining_super:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot remove, deactivate, or demote the last active Super Admin account.",
        )


async def create_college_officer_account(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    actor: dict,
    payload: OfficerAccountCreatePayload,
) -> OfficerAccountItem:
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    validate_password_against_policy(payload.password, _extract_security_settings(settings_doc))

    email_low = payload.email.strip().lower()
    if await db.users.find_one({"email": email_low}):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    uname = (payload.username or "").strip().lower()
    if uname and await db.users.find_one({"username": uname}):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This username is already taken.")

    roles = await ensure_default_roles_for_college(db, college_id)
    valid_role_names = {r["role_name"].lower(): r["role_name"] for r in roles}
    role_clean = valid_role_names.get(payload.admin_role.strip().lower())
    if not role_clean:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown role: '{payload.admin_role}'.")

    now = datetime.now(timezone.utc)
    doc: Dict[str, Any] = {
        "full_name": payload.full_name.strip(),
        "email": email_low,
        "hashed_password": hash_password(payload.password),
        "role": "placement_officer",
        "admin_role": role_clean,
        "college_id": college_id,
        "college_name": college_name,
        "designation": payload.designation.strip(),
        "phone": payload.phone.strip(),
        "assigned_departments": [d.strip() for d in payload.assigned_departments if d.strip()],
        "is_active": payload.is_active,
        "two_factor_enabled": payload.two_factor_enabled,
        "created_at": now,
        "updated_at": now,
    }
    if uname:
        doc["username"] = uname

    ins = await db.users.insert_one(doc)
    uid = str(ins.inserted_id)
    await db.user_profiles.insert_one({
        "user_id": uid,
        "designation": payload.designation.strip() or role_clean,
        "college": college_name,
        "college_id": college_id,
        "bio": "",
        "skills": [],
        "created_at": now,
        "updated_at": now,
    })

    await write_audit_log(
        db,
        college_id=college_id,
        user=actor,
        action="Admin Account Created",
        module="Settings",
        description=f"Created {role_clean} account for {doc['full_name']} ({email_low})",
    )
    return (await list_college_officer_accounts(db, college_id, college_name) and next(
        a for a in await list_college_officer_accounts(db, college_id, college_name) if a.id == uid
    ))


async def update_college_officer_account(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    target_uid: str,
    actor: dict,
    payload: OfficerAccountUpdatePayload,
) -> OfficerAccountItem:
    try:
        oid = ObjectId(target_uid)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid user ID.")

    target = await db.users.find_one({"_id": oid, "role": "placement_officer"})
    if not target or not belongs_to_college(target.get("college_id"), target.get("college_name"), college_id, college_name):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Officer account not found.")

    was_super = resolve_officer_admin_role(target) == "Super Admin" and bool(target.get("is_active", True))
    data = payload.model_dump(exclude_unset=True)
    if "admin_role" in data and data["admin_role"] is not None:
        roles = await ensure_default_roles_for_college(db, college_id)
        valid_role_names = {r["role_name"].lower(): r["role_name"] for r in roles}
        matched = valid_role_names.get(data["admin_role"].strip().lower())
        if not matched:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown role '{data['admin_role']}'.")
        data["admin_role"] = matched

    new_role = data.get("admin_role", resolve_officer_admin_role(target))
    new_active = data.get("is_active", bool(target.get("is_active", True)))
    if was_super and (new_role != "Super Admin" or not new_active):
        await _assert_not_removing_last_super_admin(db, college_id, college_name, target_uid)

    if "email" in data and data["email"]:
        data["email"] = data["email"].strip().lower()
    data["updated_at"] = datetime.now(timezone.utc)

    await db.users.update_one({"_id": oid}, {"$set": data})
    await write_audit_log(
        db,
        college_id=college_id,
        user=actor,
        action="Admin Account Updated",
        module="Settings",
        description=f"Updated {target.get('full_name')} ({', '.join(sorted(k for k in data if k != 'updated_at'))})",
    )
    items = await list_college_officer_accounts(db, college_id, college_name)
    return next(a for a in items if a.id == target_uid)


async def reset_college_officer_password(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    target_uid: str,
    actor: dict,
    new_password: str,
) -> Dict[str, Any]:
    try:
        oid = ObjectId(target_uid)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid user ID.")

    target = await db.users.find_one({"_id": oid, "role": "placement_officer"})
    if not target or not belongs_to_college(target.get("college_id"), target.get("college_name"), college_id, college_name):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Officer account not found.")

    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    validate_password_against_policy(new_password, _extract_security_settings(settings_doc))

    await db.users.update_one(
        {"_id": oid},
        {"$set": {"hashed_password": hash_password(new_password), "updated_at": datetime.now(timezone.utc)}},
    )
    await write_audit_log(
        db,
        college_id=college_id,
        user=actor,
        action="Password Reset",
        module="Security",
        description=f"Reset password for {target.get('full_name')} ({target.get('email')})",
    )
    return {"reset": True, "user_id": target_uid}


# ── Roles & Permissions Matrix ────────────────────────────────────────────────


async def list_college_roles(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
) -> List[RoleDefinitionItem]:
    roles = await ensure_default_roles_for_college(db, college_id)
    officers = await _load_college_officers(db, college_id, college_name)
    cnt_by_role: Dict[str, int] = {}
    for o in officers:
        rn = resolve_officer_admin_role(o)
        cnt_by_role[rn] = cnt_by_role.get(rn, 0) + 1

    out: List[RoleDefinitionItem] = []
    for r in roles:
        rname = str(r.get("role_name") or "")
        out.append(
            RoleDefinitionItem(
                role_key=str(r.get("role_key") or _role_key(rname)),
                role_name=rname,
                description=str(r.get("description") or ""),
                is_system_role=bool(r.get("is_system_role", True)),
                users_count=cnt_by_role.get(rname, 0),
                permissions=r.get("permissions") or build_default_role_permissions(rname),
            )
        )
    return out


async def create_custom_role(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    actor: dict,
    payload: RoleCreatePayload,
) -> RoleDefinitionItem:
    roles_col = getattr(db, "placement_roles", None)
    await ensure_default_roles_for_college(db, college_id)
    rk = _role_key(payload.role_name)
    if roles_col is not None and await roles_col.find_one({"college_id": college_id, "role_key": rk}):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A role with this name already exists.")

    norm_perms = _normalize_permission_matrix(payload.permissions)
    now = datetime.now(timezone.utc)
    doc = {
        "college_id": college_id,
        "role_key": rk,
        "role_name": payload.role_name.strip(),
        "description": payload.description.strip(),
        "is_system_role": False,
        "permissions": norm_perms,
        "created_at": now,
        "updated_at": now,
    }
    if roles_col is not None:
        await roles_col.insert_one(doc)
    await write_audit_log(
        db,
        college_id=college_id,
        user=actor,
        action="Role Created",
        module="Permissions",
        description=f"Created custom role '{doc['role_name']}'",
    )
    return RoleDefinitionItem(
        role_key=rk,
        role_name=doc["role_name"],
        description=doc["description"],
        is_system_role=False,
        users_count=0,
        permissions=norm_perms,
    )


def _normalize_permission_matrix(raw: Dict[str, Dict[str, bool]], is_super_admin: bool = False) -> Dict[str, Dict[str, bool]]:
    out = _empty_matrix(is_super_admin)
    if is_super_admin:
        # Super Admin retains full portal & settings control so administration cannot lock itself out
        return _empty_matrix(True)
    for mod in RBAC_MODULES:
        src = raw.get(mod) or {}
        for act in RBAC_ACTIONS:
            out[mod][act] = bool(src.get(act, False))
    return out


async def update_role_permissions(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    actor: dict,
    role_name: str,
    permissions: Dict[str, Dict[str, bool]],
) -> RoleDefinitionItem:
    actor_role = resolve_officer_admin_role(actor)
    if actor_role != "Super Admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only a Super Admin can modify role permission matrices.",
        )

    await ensure_default_roles_for_college(db, college_id)
    rk = _role_key(role_name)
    is_super = rk == "super_admin"
    if is_super:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Super Admin permissions are protected and cannot be restricted.",
        )

    norm_perms = _normalize_permission_matrix(permissions, is_super_admin=False)
    roles_col = getattr(db, "placement_roles", None)
    now = datetime.now(timezone.utc)
    if roles_col is not None:
        existing = await roles_col.find_one({"college_id": college_id, "role_key": rk})
        if not existing:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Role '{role_name}' not found.")
        await roles_col.update_one(
            {"college_id": college_id, "role_key": rk},
            {"$set": {"permissions": norm_perms, "updated_at": now}},
        )

    await write_audit_log(
        db,
        college_id=college_id,
        user=actor,
        action="Permissions Updated",
        module="Permissions",
        description=f"Updated permission matrix for role '{role_name}'",
    )
    all_roles = await list_college_roles(db, college_id, college_name)
    return next(r for r in all_roles if r.role_key == rk)


# ── Department Management ─────────────────────────────────────────────────────


async def _compute_student_counts_by_department(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    min_cgpa: float,
) -> Dict[str, Dict[str, int]]:
    profiles_by_uid: Dict[str, dict] = {}
    async for p in db.user_profiles.find({}):
        uid = str(p.get("user_id") or "")
        if uid:
            profiles_by_uid[uid] = p

    buckets: Dict[str, Dict[str, int]] = {}
    async for u in db.users.find({"role": "student"}):
        uid = str(u.get("_id") or "")
        prof = profiles_by_uid.get(uid) or {}
        if not belongs_to_college(u.get("college_id") or prof.get("college_id"), u.get("college_name") or prof.get("college"), college_id, college_name):
            continue
        dept = extract_student_department(u, prof) or "General"
        b = buckets.setdefault(dept, {"total": 0, "eligible": 0, "placed": 0})
        b["total"] += 1
        raw_cgpa = prof.get("cgpa") if prof.get("cgpa") is not None else u.get("cgpa")
        is_el = False
        if prof.get("eligible") is not None:
            is_el = bool(prof.get("eligible"))
        elif raw_cgpa is not None:
            try:
                is_el = float(raw_cgpa) >= min_cgpa
            except (TypeError, ValueError):
                is_el = False
        if is_el:
            b["eligible"] += 1
        pst = str(prof.get("placement_status") or u.get("placement_status") or "").strip().lower()
        if pst == "placed":
            b["placed"] += 1
    return buckets


async def list_college_departments(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    auto_seed: bool = False,
) -> List[DepartmentItemResponse]:
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    min_cgpa = float(settings_doc.get("min_eligible_cgpa") if settings_doc.get("min_eligible_cgpa") is not None else 6.0)
    counts = await _compute_student_counts_by_department(db, college_id, college_name, min_cgpa)

    col = getattr(db, "placement_departments", None)
    docs = [d async for d in col.find({"college_id": college_id})] if col is not None else []

    if auto_seed and col is not None and not docs and counts:
        now = datetime.now(timezone.utc)
        for dname in sorted(counts.keys()):
            code = re.sub(r"[^A-Z0-9]+", "", dname.upper())[:12] or "DEPT"
            doc = {
                "college_id": college_id,
                "name": dname,
                "code": code,
                "description": "",
                "coordinator_user_id": "",
                "coordinator_name": "",
                "access_scope": "department_only",
                "is_active": True,
                "created_at": now,
                "updated_at": now,
            }
            ins = await col.insert_one(doc)
            doc["_id"] = ins.inserted_id
            docs.append(doc)

    out: List[DepartmentItemResponse] = []
    for d in docs:
        dname = str(d.get("name") or "")
        st = counts.get(dname, {"total": 0, "eligible": 0, "placed": 0})
        out.append(
            DepartmentItemResponse(
                id=str(d.get("_id") or dname),
                name=dname,
                code=str(d.get("code") or dname.upper()[:8]),
                description=str(d.get("description") or ""),
                coordinator_user_id=str(d.get("coordinator_user_id") or ""),
                coordinator_name=str(d.get("coordinator_name") or ""),
                access_scope=str(d.get("access_scope") or "department_only"),
                is_active=bool(d.get("is_active", True)),
                students_count=st["total"],
                eligible_students_count=st["eligible"],
                placed_students_count=st["placed"],
                created_at=_iso_str(d.get("created_at")),
            )
        )
    out.sort(key=lambda x: x.name.lower())
    return out


async def _resolve_coordinator_name(
    db: AsyncIOMotorDatabase,
    coord_uid: Optional[str],
    fallback_name: str = "",
) -> str:
    clean_uid = str(coord_uid or "").strip()
    if clean_uid:
        try:
            u_doc = await db.users.find_one({"_id": ObjectId(clean_uid)})
            if u_doc and u_doc.get("full_name"):
                return str(u_doc["full_name"]).strip()
        except Exception:
            pass
    return (fallback_name or "").strip()


async def create_college_department(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    actor: dict,
    payload: DepartmentCreatePayload,
) -> DepartmentItemResponse:
    col = getattr(db, "placement_departments", None)
    code_up = payload.code.strip().upper()
    if col is not None and await col.find_one({"college_id": college_id, "code": code_up}):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Department code '{code_up}' already exists.")

    coord_uid = str(payload.coordinator_user_id or "").strip()
    coord_name = await _resolve_coordinator_name(db, coord_uid, payload.coordinator_name)

    now = datetime.now(timezone.utc)
    doc = {
        "college_id": college_id,
        "name": payload.name.strip(),
        "code": code_up,
        "description": payload.description.strip(),
        "coordinator_user_id": coord_uid,
        "coordinator_name": coord_name,
        "access_scope": payload.access_scope,
        "is_active": payload.is_active,
        "created_at": now,
        "updated_at": now,
    }
    ins = await col.insert_one(doc)
    await write_audit_log(
        db,
        college_id=college_id,
        user=actor,
        action="Department Created",
        module="Departments",
        description=f"Created department {doc['name']} ({code_up})",
    )
    items = await list_college_departments(db, college_id, college_name, auto_seed=False)
    return next(i for i in items if i.id == str(ins.inserted_id))


async def update_college_department(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    dept_id: str,
    actor: dict,
    payload: DepartmentUpdatePayload,
) -> DepartmentItemResponse:
    try:
        oid = ObjectId(dept_id)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid department ID.")

    col = getattr(db, "placement_departments", None)
    existing = await col.find_one({"_id": oid, "college_id": college_id}) if col is not None else None
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found.")

    data = payload.model_dump(exclude_unset=True)
    if "code" in data and data["code"]:
        data["code"] = data["code"].strip().upper()
    if "name" in data and data["name"]:
        data["name"] = data["name"].strip()
    if "coordinator_user_id" in data:
        data["coordinator_user_id"] = str(data["coordinator_user_id"] or "").strip()
        if not str(data.get("coordinator_name") or "").strip():
            data["coordinator_name"] = await _resolve_coordinator_name(db, data["coordinator_user_id"])
    data["updated_at"] = datetime.now(timezone.utc)

    await col.update_one({"_id": oid}, {"$set": data})
    await write_audit_log(
        db,
        college_id=college_id,
        user=actor,
        action="Department Updated",
        module="Departments",
        description=f"Updated department '{existing.get('name')}'",
    )
    items = await list_college_departments(db, college_id, college_name, auto_seed=False)
    return next(i for i in items if i.id == dept_id)


# ── Academic Years & Eligibility ──────────────────────────────────────────────


async def list_college_academic_years(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
) -> List[AcademicYearConfigItem]:
    col = getattr(db, "placement_academic_years", None)
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    def_ay = str(settings_doc.get("default_academic_year") or default_academic_year()).strip()
    docs = [d async for d in col.find({"college_id": college_id})] if col is not None else []

    if col is not None and not docs:
        now = datetime.now(timezone.utc)
        doc = {
            "college_id": college_id,
            "year_label": def_ay,
            "admission_year": def_ay[:4],
            "graduation_batches": [str(int(def_ay[:4]) + 1)] if def_ay[:4].isdigit() else [],
            "is_current": True,
            "is_active": True,
            "min_eligible_cgpa": float(settings_doc.get("min_eligible_cgpa") or 6.0),
            "max_backlogs": settings_doc.get("max_backlogs"),
            "department_eligibility": [],
            "created_at": now,
            "updated_at": now,
        }
        ins = await col.insert_one(doc)
        doc["_id"] = ins.inserted_id
        docs.append(doc)

    # Count students per academic year
    stu_counts: Dict[str, int] = {}
    profiles_by_uid: Dict[str, dict] = {}
    async for p in db.user_profiles.find({}):
        uid = str(p.get("user_id") or "")
        if uid:
            profiles_by_uid[uid] = p
    async for u in db.users.find({"role": "student"}):
        prof = profiles_by_uid.get(str(u["_id"])) or {}
        if belongs_to_college(u.get("college_id") or prof.get("college_id"), u.get("college_name") or prof.get("college"), college_id, college_name):
            ay = str(prof.get("academic_year") or u.get("academic_year") or def_ay).strip()
            stu_counts[ay] = stu_counts.get(ay, 0) + 1

    out: List[AcademicYearConfigItem] = []
    for d in docs:
        yl = str(d.get("year_label") or "")
        out.append(
            AcademicYearConfigItem(
                id=str(d["_id"]),
                year_label=yl,
                admission_year=str(d.get("admission_year") or ""),
                graduation_batches=list(d.get("graduation_batches") or []),
                is_current=bool(d.get("is_current", False)),
                is_active=bool(d.get("is_active", True)),
                min_eligible_cgpa=float(d.get("min_eligible_cgpa") if d.get("min_eligible_cgpa") is not None else 6.0),
                max_backlogs=d.get("max_backlogs"),
                department_eligibility=list(d.get("department_eligibility") or []),
                students_count=stu_counts.get(yl, 0),
                created_at=_iso_str(d.get("created_at")),
            )
        )
    out.sort(key=lambda x: x.year_label, reverse=True)
    return out


async def upsert_academic_year_config(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    actor: dict,
    payload: AcademicYearConfigPayload,
    year_id: Optional[str] = None,
) -> AcademicYearConfigItem:
    col = getattr(db, "placement_academic_years", None)
    now = datetime.now(timezone.utc)
    yl = payload.year_label.strip()

    if payload.is_current and col is not None:
        await col.update_many({"college_id": college_id}, {"$set": {"is_current": False}})
        await db.placement_settings.update_one(
            {"college_id": college_id},
            {
                "$set": {
                    "default_academic_year": yl,
                    "min_eligible_cgpa": payload.min_eligible_cgpa,
                    "max_backlogs": payload.max_backlogs,
                    "updated_at": now,
                }
            },
            upsert=True,
        )

    data = {
        "college_id": college_id,
        "year_label": yl,
        "admission_year": payload.admission_year.strip(),
        "graduation_batches": [b.strip() for b in payload.graduation_batches if b.strip()],
        "is_current": payload.is_current,
        "is_active": payload.is_active,
        "min_eligible_cgpa": payload.min_eligible_cgpa,
        "max_backlogs": payload.max_backlogs,
        "department_eligibility": [r.model_dump() for r in payload.department_eligibility],
        "updated_at": now,
    }

    target_id = year_id
    if year_id:
        oid = ObjectId(year_id)
        await col.update_one({"_id": oid, "college_id": college_id}, {"$set": data})
    else:
        existing = await col.find_one({"college_id": college_id, "year_label": yl})
        if existing:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Academic year '{yl}' already exists.")
        data["created_at"] = now
        ins = await col.insert_one(data)
        target_id = str(ins.inserted_id)

    await write_audit_log(
        db,
        college_id=college_id,
        user=actor,
        action="Academic Year Saved",
        module="Academic Years",
        description=f"Configured academic year {yl} (min CGPA {payload.min_eligible_cgpa})",
    )
    items = await list_college_academic_years(db, college_id, college_name)
    return next(i for i in items if i.id == target_id)


# ── Audit Logs & Data Management ──────────────────────────────────────────────


async def list_college_audit_logs(
    db: AsyncIOMotorDatabase,
    college_id: str,
    module_filter: str = "all",
    search: str = "",
    page: int = 1,
    page_size: int = 25,
) -> AuditLogsListResponse:
    col = getattr(db, "placement_audit_logs", None)
    raw = [d async for d in col.find({"college_id": college_id})] if col is not None else []
    raw.sort(key=lambda d: _iso_str(d.get("created_at")), reverse=True)

    modules_seen = sorted({str(d.get("module") or "System") for d in raw})
    q = search.strip().lower()
    filtered = []
    for d in raw:
        mod = str(d.get("module") or "System")
        if module_filter != "all" and mod.lower() != module_filter.strip().lower():
            continue
        item = AuditLogItem(
            id=str(d.get("_id") or ""),
            user_id=str(d.get("user_id") or ""),
            user_name=str(d.get("user_name") or "System"),
            user_role=str(d.get("user_role") or ""),
            action=str(d.get("action") or ""),
            module=mod,
            description=str(d.get("description") or ""),
            timestamp=_iso_str(d.get("created_at")),
        )
        if q:
            hay = f"{item.user_name} {item.action} {item.module} {item.description}".lower()
            if q not in hay:
                continue
        filtered.append(item)

    total = len(filtered)
    total_pages = max(1, math.ceil(total / page_size))
    safe_page = min(max(1, page), total_pages)
    start = (safe_page - 1) * page_size

    return AuditLogsListResponse(
        total=total,
        page=safe_page,
        page_size=page_size,
        total_pages=total_pages,
        modules=modules_seen,
        items=filtered[start : start + page_size],
    )


async def list_login_activities(db: AsyncIOMotorDatabase, college_id: str, limit: int = 30) -> List[LoginActivityItem]:
    col = getattr(db, "placement_login_activity", None)
    if col is None:
        return []
    docs = [d async for d in col.find({"college_id": college_id})]
    docs.sort(key=lambda d: _iso_str(d.get("created_at")), reverse=True)
    return [
        LoginActivityItem(
            id=str(d.get("_id") or ""),
            identifier=str(d.get("identifier") or ""),
            user_name=str(d.get("user_name") or ""),
            status=str(d.get("status") or "success"),
            reason=str(d.get("reason") or ""),
            ip_address=str(d.get("ip_address") or ""),
            timestamp=_iso_str(d.get("created_at")),
        )
        for d in docs[:limit]
    ]


async def get_data_management_status(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
) -> DataManagementStatusResponse:
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    dm = _extract_data_settings(settings_doc)

    db_status = "connected"
    try:
        if hasattr(db, "command"):
            await db.command("ping")
    except Exception:
        db_status = "unreachable"

    counts = {
        "companies": await db.companies.count_documents({"college_id": college_id}),
        "placement_drives": await db.placement_drives.count_documents({"college_id": college_id}),
        "placement_offers": await db.placement_offers.count_documents({"college_id": college_id}),
        "announcements": await db.placement_announcements.count_documents({"college_id": college_id}) if getattr(db, "placement_announcements", None) is not None else 0,
        "interviews": await db.placement_interviews.count_documents({"college_id": college_id}) if getattr(db, "placement_interviews", None) is not None else 0,
    }

    audit_col = getattr(db, "placement_audit_logs", None)
    recent_exports: List[AuditLogItem] = []
    if audit_col is not None:
        raw = [d async for d in audit_col.find({"college_id": college_id})]
        raw.sort(key=lambda d: _iso_str(d.get("created_at")), reverse=True)
        for d in raw:
            if "export" in str(d.get("action") or "").lower():
                recent_exports.append(
                    AuditLogItem(
                        id=str(d.get("_id") or ""),
                        user_id=str(d.get("user_id") or ""),
                        user_name=str(d.get("user_name") or "Officer"),
                        user_role=str(d.get("user_role") or ""),
                        action=str(d.get("action") or ""),
                        module=str(d.get("module") or "Data Management"),
                        description=str(d.get("description") or ""),
                        timestamp=_iso_str(d.get("created_at")),
                    )
                )
            if len(recent_exports) >= 10:
                break

    return DataManagementStatusResponse(
        college_name=college_name,
        database_status=db_status,
        backup_status=dm.backup_schedule_label,
        audit_retention_days=dm.audit_retention_days,
        student_archive_retention_years=dm.student_archive_retention_years,
        collection_counts=counts,
        recent_exports=recent_exports,
    )
