"""
app/schemas/placement_settings.py
---------------------------------
Pydantic v2 schemas for the Placement Settings, Dynamic RBAC Permissions,
User & Role Administration, Department Management, Academic Years,
Security, Notifications, Data Management, and Immutable Audit Logs.
"""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, EmailStr, Field


ADMIN_ROLES = [
    "Super Admin",
    "Placement Head",
    "Placement Officer",
    "Department Coordinator",
    "Viewer",
]

RBAC_MODULES = [
    "dashboard",
    "student_management",
    "company_management",
    "job_internship_management",
    "placement_drives",
    "interview_management",
    "application_tracking",
    "placement_analytics",
    "announcements",
    "reports_export",
    "settings",
]

RBAC_ACTIONS = ["view", "create", "edit", "delete", "export", "manage"]


class GeneralSettingsPayload(BaseModel):
    college_name: str = Field(..., min_length=2, max_length=220)
    college_logo: str = ""
    college_address: str = ""
    contact_email: str = ""
    contact_number: str = ""
    institution_website: str = ""
    placement_department_info: str = ""
    current_academic_year: str = Field(..., min_length=4, max_length=25)
    graduation_batch: str = ""


class NotificationSettingsPayload(BaseModel):
    in_app_notifications: bool = True
    email_notifications: bool = True
    placement_drive_notifications: bool = True
    interview_reminders: bool = True
    announcement_notifications: bool = True
    application_status_notifications: bool = True


class SecuritySettingsPayload(BaseModel):
    min_password_length: int = Field(8, ge=6, le=64)
    require_uppercase: bool = True
    require_number: bool = True
    require_special_char: bool = False
    session_timeout_minutes: int = Field(120, ge=15, le=10080)
    max_failed_login_attempts: int = Field(5, ge=3, le=20)
    lockout_minutes: int = Field(15, ge=1, le=1440)
    optional_two_factor_auth: bool = False
    track_login_activity: bool = True


class DataRetentionSettingsPayload(BaseModel):
    audit_retention_days: int = Field(365, ge=30, le=3650)
    student_archive_retention_years: int = Field(5, ge=1, le=25)
    backup_schedule_label: str = "Automated Daily Atlas Snapshot"


class CombinedSettingsUpdatePayload(BaseModel):
    # Backwards-compatible legacy fields
    default_academic_year: Optional[str] = None
    min_eligible_cgpa: Optional[float] = Field(default=None, ge=0.0, le=10.0)
    max_backlogs: Optional[int] = Field(default=None, ge=0, le=50)
    email_notifications: Optional[bool] = None

    # Rich structured sections
    general: Optional[GeneralSettingsPayload] = None
    notifications: Optional[NotificationSettingsPayload] = None
    security: Optional[SecuritySettingsPayload] = None
    data_management: Optional[DataRetentionSettingsPayload] = None


class SettingsDashboardSummary(BaseModel):
    total_admin_users: int = 0
    active_placement_officers: int = 0
    department_coordinators: int = 0
    active_departments: int = 0
    current_academic_year: str = ""
    security_status: str = "Protected"
    failed_logins_24h: int = 0
    total_audit_events: int = 0


class SettingsPortalOverviewResponse(BaseModel):
    # Backwards-compatible top-level keys (PlacementSettingsResponse parity)
    college_id: str
    college_name: str
    default_academic_year: str
    min_eligible_cgpa: float = 6.0
    max_backlogs: Optional[int] = None
    email_notifications: bool = True
    updated_at: str = ""

    # Extended sections
    summary: SettingsDashboardSummary
    general: GeneralSettingsPayload
    notifications: NotificationSettingsPayload
    security: SecuritySettingsPayload
    data_management: DataRetentionSettingsPayload
    my_role: str = "Super Admin"
    my_permissions: Dict[str, Dict[str, bool]] = Field(default_factory=dict)
    my_assigned_departments: List[str] = Field(default_factory=list)


# ── Users & Roles ─────────────────────────────────────────────────────────────


class OfficerAccountCreatePayload(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=160)
    email: EmailStr
    username: Optional[str] = Field(default=None, min_length=3, max_length=80)
    password: str = Field(..., min_length=6, max_length=128)
    admin_role: str = "Placement Officer"
    designation: str = ""
    phone: str = ""
    assigned_departments: List[str] = Field(default_factory=list)
    is_active: bool = True
    two_factor_enabled: bool = False


class OfficerAccountUpdatePayload(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    email: Optional[EmailStr] = None
    admin_role: Optional[str] = None
    designation: Optional[str] = None
    phone: Optional[str] = None
    assigned_departments: Optional[List[str]] = None
    is_active: Optional[bool] = None
    two_factor_enabled: Optional[bool] = None


class OfficerPasswordResetPayload(BaseModel):
    new_password: str = Field(..., min_length=6, max_length=128)


class OfficerAccountItem(BaseModel):
    id: str
    full_name: str
    email: str
    username: str = ""
    admin_role: str = "Placement Officer"
    designation: str = ""
    phone: str = ""
    assigned_departments: List[str] = Field(default_factory=list)
    is_active: bool = True
    two_factor_enabled: bool = False
    last_login_at: str = ""
    recent_actions_count: int = 0
    created_at: str = ""


class RoleDefinitionItem(BaseModel):
    role_key: str
    role_name: str
    description: str = ""
    is_system_role: bool = True
    users_count: int = 0
    permissions: Dict[str, Dict[str, bool]] = Field(default_factory=dict)


class RoleCreatePayload(BaseModel):
    role_name: str = Field(..., min_length=2, max_length=80)
    description: str = ""
    permissions: Dict[str, Dict[str, bool]] = Field(default_factory=dict)


class PermissionMatrixUpdatePayload(BaseModel):
    role_name: str
    permissions: Dict[str, Dict[str, bool]]


# ── Departments ───────────────────────────────────────────────────────────────


class DepartmentCreatePayload(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    code: str = Field(..., min_length=1, max_length=30)
    description: str = ""
    coordinator_user_id: Optional[str] = None
    coordinator_name: str = ""
    access_scope: Literal["full", "department_only"] = "department_only"
    is_active: bool = True


class DepartmentUpdatePayload(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    code: Optional[str] = Field(default=None, min_length=1, max_length=30)
    description: Optional[str] = None
    coordinator_user_id: Optional[str] = None
    coordinator_name: Optional[str] = None
    access_scope: Optional[Literal["full", "department_only"]] = None
    is_active: Optional[bool] = None


class DepartmentItemResponse(BaseModel):
    id: str
    name: str
    code: str
    description: str = ""
    coordinator_user_id: str = ""
    coordinator_name: str = ""
    access_scope: str = "department_only"
    is_active: bool = True
    students_count: int = 0
    eligible_students_count: int = 0
    placed_students_count: int = 0
    created_at: str = ""


# ── Academic Years & Eligibility ──────────────────────────────────────────────


class DepartmentEligibilityRule(BaseModel):
    department: str
    min_cgpa: float = Field(6.0, ge=0.0, le=10.0)
    max_backlogs: Optional[int] = Field(default=None, ge=0, le=50)


class AcademicYearConfigPayload(BaseModel):
    year_label: str = Field(..., min_length=4, max_length=25)
    admission_year: str = ""
    graduation_batches: List[str] = Field(default_factory=list)
    is_current: bool = False
    is_active: bool = True
    min_eligible_cgpa: float = Field(6.0, ge=0.0, le=10.0)
    max_backlogs: Optional[int] = Field(default=None, ge=0, le=50)
    department_eligibility: List[DepartmentEligibilityRule] = Field(default_factory=list)


class AcademicYearConfigItem(BaseModel):
    id: str
    year_label: str
    admission_year: str = ""
    graduation_batches: List[str] = Field(default_factory=list)
    is_current: bool = False
    is_active: bool = True
    min_eligible_cgpa: float = 6.0
    max_backlogs: Optional[int] = None
    department_eligibility: List[DepartmentEligibilityRule] = Field(default_factory=list)
    students_count: int = 0
    created_at: str = ""


# ── Audit Logs, Login Activity & Data Management ──────────────────────────────


class AuditLogItem(BaseModel):
    id: str
    user_id: str = ""
    user_name: str = "System"
    user_role: str = ""
    action: str
    module: str
    description: str = ""
    timestamp: str = ""


class AuditLogsListResponse(BaseModel):
    total: int = 0
    page: int = 1
    page_size: int = 25
    total_pages: int = 1
    modules: List[str] = Field(default_factory=list)
    items: List[AuditLogItem] = Field(default_factory=list)


class LoginActivityItem(BaseModel):
    id: str
    identifier: str
    user_name: str = ""
    status: str = "success"
    reason: str = ""
    ip_address: str = ""
    timestamp: str = ""


class DataManagementStatusResponse(BaseModel):
    college_name: str
    database_status: str = "connected"
    backup_status: str = "Active (MongoDB Atlas Continuous Snapshot)"
    audit_retention_days: int = 365
    student_archive_retention_years: int = 5
    collection_counts: Dict[str, int] = Field(default_factory=dict)
    recent_exports: List[AuditLogItem] = Field(default_factory=list)
