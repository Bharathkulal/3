"""
app/schemas/admin_management.py
-------------------------------
Pydantic v2 schemas for Stage 2 Admin Management modules:
  1. User Management (`/admin/users`)
  2. Placement Management (`/admin/placement`)
  3. Resume Management (`/admin/resumes`)

Security notes:
  - Never expose password hashes, JWT tokens, or raw API secrets.
  - Missing values stay `None` or empty strings — never fabricated.
"""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


AccountStatusLiteral = Literal["active", "inactive", "suspended"]


# ── MODULE 1: USER MANAGEMENT ────────────────────────────────────────────────

class AdminUserStatsSummary(BaseModel):
    total_users: int = 0
    active_users: int = 0
    inactive_users: int = 0
    suspended_users: int = 0
    verified_users: int = 0
    new_registrations_30d: int = 0


class AdminUserFilterOptions(BaseModel):
    departments: List[str] = Field(default_factory=list)
    colleges: List[str] = Field(default_factory=list)
    academic_years: List[str] = Field(default_factory=list)
    roles: List[str] = Field(default_factory=list)


class AdminUserListItem(BaseModel):
    id: str
    full_name: str
    avatar_url: str = ""
    email: str
    student_id: str = ""
    username: str = ""
    role: str = "student"
    department: str = ""
    college_name: str = ""
    academic_year: str = ""
    account_status: AccountStatusLiteral = "active"
    is_active: bool = True
    is_verified: bool = False
    created_at: str = ""


class AdminUsersListResponse(BaseModel):
    items: List[AdminUserListItem] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 10
    total_pages: int = 1
    filter_options: AdminUserFilterOptions = Field(default_factory=AdminUserFilterOptions)


class UserResumeActivityItem(BaseModel):
    id: str
    title: str
    source_type: str = ""
    processing_status: str = ""
    ats_score: Optional[float] = None
    created_at: str = ""


class UserApplicationActivityItem(BaseModel):
    id: str
    company_name: str = ""
    job_title: str = ""
    status: str = ""
    applied_at: str = ""


class UserActivityTimelineItem(BaseModel):
    id: str
    action: str
    detail: str
    timestamp: str = ""


class AdminUserDetailResponse(BaseModel):
    id: str
    full_name: str
    avatar_url: str = ""
    email: str
    student_id: str = ""
    username: str = ""
    role: str = "student"
    is_platform_admin: bool = False
    phone: str = ""
    location: str = ""
    headline: str = ""
    bio: str = ""
    department: str = ""
    college_name: str = ""
    college_id: str = ""
    academic_year: str = ""
    graduation_year: str = ""
    skills: List[str] = Field(default_factory=list)
    account_status: AccountStatusLiteral = "active"
    is_active: bool = True
    is_verified: bool = False
    status_reason: str = ""
    created_at: str = ""
    updated_at: str = ""
    resumes_count: int = 0
    applications_count: int = 0
    resumes: List[UserResumeActivityItem] = Field(default_factory=list)
    applications: List[UserApplicationActivityItem] = Field(default_factory=list)
    activity_history: List[UserActivityTimelineItem] = Field(default_factory=list)


class AdminUserUpdatePayload(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=120)
    student_id: Optional[str] = Field(None, max_length=60)
    department: Optional[str] = Field(None, max_length=120)
    college_name: Optional[str] = Field(None, max_length=220)
    academic_year: Optional[str] = Field(None, max_length=40)
    phone: Optional[str] = Field(None, max_length=32)
    location: Optional[str] = Field(None, max_length=160)
    is_verified: Optional[bool] = None


class AdminUserStatusPayload(BaseModel):
    action: Literal["activate", "deactivate", "suspend", "restore"]
    reason: str = Field("", max_length=300)


# ── MODULE 2: PLACEMENT MANAGEMENT ───────────────────────────────────────────

class AdminPlacementOverviewResponse(BaseModel):
    total_colleges: int = 0
    total_placement_officers: int = 0
    total_placement_drives: int = 0
    total_companies: int = 0
    total_student_registrations: int = 0
    total_placement_offers: int = 0


class AdminCollegeItem(BaseModel):
    college_id: str
    college_name: str
    college_logo: str = ""
    location: str = ""
    registered_students: int = 0
    placement_officers: int = 0
    total_drives: int = 0
    total_offers: int = 0
    registration_date: str = ""
    verification_status: Literal["verified", "pending", "rejected"] = "pending"
    is_active: bool = True
    contact_email: str = ""
    website: str = ""


class AdminCollegesListResponse(BaseModel):
    items: List[AdminCollegeItem] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 10
    total_pages: int = 1


class AdminCollegeStatusPayload(BaseModel):
    verification_status: Optional[Literal["verified", "pending", "rejected"]] = None
    is_active: Optional[bool] = None
    note: str = Field("", max_length=300)


class AdminOfficerItem(BaseModel):
    id: str
    full_name: str
    email: str
    college_id: str = ""
    college_name: str = ""
    department: str = ""
    admin_role: str = "Placement Officer"
    is_active: bool = True
    account_status: AccountStatusLiteral = "active"
    is_platform_admin: bool = False
    last_login: str = ""
    created_at: str = ""


class AdminOfficersListResponse(BaseModel):
    items: List[AdminOfficerItem] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 10
    total_pages: int = 1


class AdminOfficerStatusPayload(BaseModel):
    is_active: bool
    reason: str = Field("", max_length=300)


class AdminDriveMonitorItem(BaseModel):
    id: str
    title: str
    company_name: str = ""
    college_id: str = ""
    college_name: str = ""
    academic_year: str = ""
    drive_date: str = ""
    status: str = ""
    registrations_count: int = 0
    offers_count: int = 0
    created_at: str = ""


class AdminDrivesListResponse(BaseModel):
    items: List[AdminDriveMonitorItem] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 10
    total_pages: int = 1


class AdminPlacementActivityRecord(BaseModel):
    id: str
    category: Literal["drive", "company", "job", "internship", "interview", "announcement"]
    title: str
    subtitle: str = ""
    college_name: str = ""
    status: str = ""
    timestamp: str = ""
    meta: Dict[str, Any] = Field(default_factory=dict)


class AdminPlacementActivitiesResponse(BaseModel):
    items: List[AdminPlacementActivityRecord] = Field(default_factory=list)
    total: int = 0


class NamedCountPoint(BaseModel):
    name: str
    value: int
    secondary: int = 0


class AdminPlacementStatisticsResponse(BaseModel):
    college_activity: List[NamedCountPoint] = Field(default_factory=list)
    drives_by_year: List[NamedCountPoint] = Field(default_factory=list)
    company_participation: List[NamedCountPoint] = Field(default_factory=list)
    student_participation: List[NamedCountPoint] = Field(default_factory=list)
    offer_statistics: List[NamedCountPoint] = Field(default_factory=list)


# ── MODULE 3: RESUME MANAGEMENT ──────────────────────────────────────────────

class AdminResumeStatsSummary(BaseModel):
    total_uploaded: int = 0
    successfully_processed: int = 0
    generated_resumes: int = 0
    failed_processing: int = 0
    pending_processing: int = 0


class AdminResumeListItem(BaseModel):
    id: str
    user_id: str
    student_name: str = "Student"
    student_email: str = ""
    title: str = "Resume"
    filename: str = ""
    file_format: str = "UNKNOWN"
    file_size_bytes: Optional[int] = None
    source_type: str = ""
    processing_status: str = "pending"
    extraction_status: str = "unknown"
    ai_parsing_status: str = "unknown"
    ats_score: Optional[float] = None
    has_preview_url: bool = False
    has_error: bool = False
    upload_date: str = ""


class AdminResumesListResponse(BaseModel):
    items: List[AdminResumeListItem] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 10
    total_pages: int = 1


class ResumeGenerationHistoryItem(BaseModel):
    id: str
    template_name: str = ""
    file_format: str = "PDF"
    status: str = "completed"
    created_at: str = ""


class ResumeProcessingStepItem(BaseModel):
    step: str
    status: str
    detail: str = ""
    timestamp: str = ""


class AdminResumeDetailResponse(BaseModel):
    id: str
    user_id: str
    student_name: str = "Student"
    student_email: str = ""
    title: str = "Resume"
    filename: str = ""
    file_format: str = "UNKNOWN"
    file_size_bytes: Optional[int] = None
    source_type: str = ""
    page_count: Optional[int] = None
    total_words: Optional[int] = None
    extraction_method: str = ""
    processing_status: str = "pending"
    extraction_status: str = "unknown"
    ai_parsing_status: str = "unknown"
    ats_score: Optional[float] = None
    error_message: str = ""
    has_preview_url: bool = False
    can_retry: bool = False
    upload_date: str = ""
    updated_at: str = ""
    generation_history: List[ResumeGenerationHistoryItem] = Field(default_factory=list)


class AdminResumeHistoryResponse(BaseModel):
    resume_id: str
    processing_steps: List[ResumeProcessingStepItem] = Field(default_factory=list)
    phase2_stages: List[ResumeProcessingStepItem] = Field(default_factory=list)
    generation_history: List[ResumeGenerationHistoryItem] = Field(default_factory=list)
    retry_history: List[ResumeProcessingStepItem] = Field(default_factory=list)


class AdminResumeAccessResponse(BaseModel):
    resume_id: str
    filename: str
    file_format: str
    available: bool = False
    url: Optional[str] = None
    message: str = ""


class AdminResumeRetryResponse(BaseModel):
    resume_id: str
    processing_status: str
    message: str
    retried_at: str


class ResumeAnalyticsPoint(BaseModel):
    label: str
    uploads: int = 0
    generated: int = 0
    succeeded: int = 0
    failed: int = 0


class AdminResumeAnalyticsResponse(BaseModel):
    summary: AdminResumeStatsSummary
    format_distribution: List[NamedCountPoint] = Field(default_factory=list)
    success_vs_failed: List[NamedCountPoint] = Field(default_factory=list)
    status_distribution: List[NamedCountPoint] = Field(default_factory=list)
    monthly_trends: List[ResumeAnalyticsPoint] = Field(default_factory=list)
