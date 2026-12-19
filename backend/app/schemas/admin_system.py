"""
app/schemas/admin_system.py
---------------------------
Pydantic v2 schemas for Stage 4 – System Control:
  1. Activity Logs (`/admin/activity-logs`)
  2. Settings & Configuration (`/admin/settings`)
  3. Authentication & Security (`/admin/security`)
"""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


# ── 1. ACTIVITY LOGS ─────────────────────────────────────────────────────────

class ActivityLogStatsResponse(BaseModel):
    total_activities: int = 0
    todays_activities: int = 0
    user_activities: int = 0
    admin_activities: int = 0
    security_events: int = 0


class ActivityLogItem(BaseModel):
    id: str
    user_id: str = ""
    user_name: str = "System"
    user_email: str = ""
    user_role: str = "system"
    action: str
    module: str
    description: str
    target_type: str = ""
    target_id: str = ""
    ip_address: str = ""
    status: Literal["success", "failed"] = "success"
    source: str = "admin_activity_logs"
    metadata: Dict[str, Any] = Field(default_factory=dict)
    timestamp: str = ""


class ActivityLogsListResponse(BaseModel):
    items: List[ActivityLogItem] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 15
    total_pages: int = 1
    modules: List[str] = Field(default_factory=list)
    actions: List[str] = Field(default_factory=list)


# ── 2. SETTINGS & CONFIGURATION ──────────────────────────────────────────────

class GeneralConfigSection(BaseModel):
    app_name: str = Field("BIMBA AI", min_length=2, max_length=100)
    app_logo_url: str = Field("", max_length=500)
    app_description: str = Field(
        "AI-Powered Career Architecture, Resume Engineering & Placement Platform",
        max_length=400,
    )
    support_email: str = Field("support@bimba.ai", max_length=160)
    contact_info: str = Field("", max_length=240)
    default_timezone: str = Field("Asia/Kolkata", max_length=64)
    maintenance_mode: bool = False


class PlatformConfigSection(BaseModel):
    student_registration_enabled: bool = True
    placement_portal_enabled: bool = True
    resume_upload_enabled: bool = True
    jobs_module_enabled: bool = True
    max_resume_upload_mb: int = Field(10, ge=1, le=50)
    allowed_resume_formats: List[str] = Field(default_factory=lambda: ["pdf", "docx"])
    default_pagination_size: int = Field(10, ge=5, le=100)


class AIConfigSection(BaseModel):
    ai_features_enabled: bool = True
    resume_parsing_enabled: bool = True
    provider_order: List[str] = Field(default_factory=lambda: ["gemini", "groq", "openrouter"])
    enabled_providers: Dict[str, bool] = Field(
        default_factory=lambda: {"gemini": True, "groq": True, "openrouter": True}
    )
    timeout_seconds: float = Field(30.0, ge=5.0, le=120.0)
    rate_limit_per_min: int = Field(60, ge=5, le=300)
    # Read-only safe status info (never keys)
    current_provider: Optional[str] = None
    gateway_status: str = "unknown"
    provider_availability: Dict[str, bool] = Field(default_factory=dict)


class NotificationConfigSection(BaseModel):
    in_app_registration_alerts: bool = True
    resume_processing_notifications: bool = True
    placement_notifications: bool = True
    system_alert_notifications: bool = True
    email_notifications_enabled: bool = False


class StorageInfoSection(BaseModel):
    cloudinary_status: str = "unknown"
    cloudinary_configured: bool = False
    resume_records_count: int = 0
    generated_documents_count: int = 0
    max_upload_mb: int = 10
    allowed_formats: List[str] = Field(default_factory=lambda: ["pdf", "docx"])


class SecurityPolicySection(BaseModel):
    min_password_length: int = Field(8, ge=6, le=64)
    require_uppercase: bool = False
    require_number: bool = False
    max_failed_login_attempts: int = Field(5, ge=3, le=20)
    lockout_minutes: int = Field(15, ge=1, le=1440)
    token_expire_minutes: int = Field(1440, ge=15, le=10080)
    email_verification_required: bool = False
    password_reset_enabled: bool = False


class AdminSettingsResponse(BaseModel):
    general: GeneralConfigSection
    platform: PlatformConfigSection
    ai: AIConfigSection
    notifications: NotificationConfigSection
    storage: StorageInfoSection
    security: SecurityPolicySection
    updated_at: Optional[str] = None
    updated_by: Optional[str] = None


class AdminSettingsUpdatePayload(BaseModel):
    general: Optional[GeneralConfigSection] = None
    platform: Optional[PlatformConfigSection] = None
    ai: Optional[Dict[str, Any]] = None
    notifications: Optional[NotificationConfigSection] = None
    security: Optional[SecurityPolicySection] = None
    change_note: str = Field("", max_length=240)


class SettingsHistoryItem(BaseModel):
    id: str
    updated_by: str
    updated_by_email: str = ""
    sections_changed: List[str] = Field(default_factory=list)
    change_note: str = ""
    timestamp: str


class SettingsHistoryResponse(BaseModel):
    items: List[SettingsHistoryItem] = Field(default_factory=list)
    total: int = 0


# ── 3. AUTHENTICATION & SECURITY ─────────────────────────────────────────────

class SecurityOverviewResponse(BaseModel):
    total_accounts: int = 0
    active_accounts: int = 0
    inactive_accounts: int = 0
    suspended_accounts: int = 0
    recent_login_failures_24h: int = 0
    active_sessions: int = 0
    session_tracking_enabled: bool = True
    security_events_count: int = 0


class LoginActivityRecord(BaseModel):
    id: str
    user_id: str = ""
    identifier: str = ""
    user_name: str = ""
    user_role: str = ""
    status: str = "success"
    reason: str = ""
    ip_address: str = ""
    timestamp: str = ""


class LoginActivityListResponse(BaseModel):
    items: List[LoginActivityRecord] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 15
    total_pages: int = 1
    repeated_failure_accounts: List[Dict[str, Any]] = Field(default_factory=list)


class SecurityAccountItem(BaseModel):
    id: str
    full_name: str
    email: str
    role: str
    account_status: str
    is_active: bool
    is_verified: bool
    failed_attempts_24h: int = 0
    last_login: str = ""
    created_at: str = ""


class SecurityAccountsListResponse(BaseModel):
    items: List[SecurityAccountItem] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 15
    total_pages: int = 1


class UserSessionItem(BaseModel):
    id: str
    user_id: str
    user_name: str = ""
    user_email: str = ""
    user_role: str = ""
    ip_address: str = ""
    user_agent: str = ""
    created_at: str = ""
    expires_at: str = ""
    revoked: bool = False


class UserSessionsListResponse(BaseModel):
    items: List[UserSessionItem] = Field(default_factory=list)
    total: int = 0
    session_tracking_enabled: bool = True
