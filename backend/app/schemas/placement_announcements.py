"""
app/schemas/placement_announcements.py
----------------------------------------
Pydantic v2 schemas for the Announcements Management Module
(`/placement/announcements` and `/announcements`).
"""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


PREDEFINED_ANNOUNCEMENT_CATEGORIES = [
    "Placement Drive",
    "Internship Opportunity",
    "Job Opportunity",
    "Company Visit",
    "Interview Schedule",
    "Aptitude Test",
    "Workshop & Training",
    "Important Notice",
    "General Announcement",
]

ANNOUNCEMENT_PRIORITIES = ["Normal", "Important", "Urgent"]
AnnouncementPriorityLiteral = Literal["Normal", "Important", "Urgent"]

ANNOUNCEMENT_STATUS_VALUES = ["Draft", "Scheduled", "Published", "Expired", "Archived"]
AnnouncementStatusLiteral = Literal["Draft", "Scheduled", "Published", "Expired", "Archived"]

TARGET_AUDIENCE_TYPES = [
    "all_students",
    "departments",
    "academic_years",
    "graduation_batches",
    "eligible_students",
    "drive_registered",
    "selected_students",
]
TargetAudienceLiteral = Literal[
    "all_students",
    "departments",
    "academic_years",
    "graduation_batches",
    "eligible_students",
    "drive_registered",
    "selected_students",
]


class AnnouncementAttachmentItem(BaseModel):
    id: str
    filename: str
    content_type: str = "application/octet-stream"
    size_bytes: int = 0
    file_ext: str = ""
    download_url: str = ""
    external_url: str = ""
    uploaded_at: str = ""


class AnnouncementHistoryItem(BaseModel):
    id: str
    action: str
    actor: str = "Placement Officer"
    detail: str = ""
    timestamp: str = ""


class AnnouncementAudiencePayload(BaseModel):
    target_audience_type: TargetAudienceLiteral = "all_students"
    target_departments: List[str] = Field(default_factory=list)
    target_academic_years: List[str] = Field(default_factory=list)
    target_graduation_batches: List[str] = Field(default_factory=list)
    target_drive_id: str = ""
    target_student_ids: List[str] = Field(default_factory=list)


class AnnouncementCreatePayload(AnnouncementAudiencePayload):
    title: str = Field(..., min_length=2, max_length=220)
    short_description: str = Field("", max_length=500)
    content_html: str = Field(..., min_length=1)
    category: str = Field("General Announcement", min_length=1, max_length=100)
    priority: AnnouncementPriorityLiteral = "Normal"
    publish_mode: Literal["draft", "publish_now", "schedule"] = "draft"
    publish_at: Optional[str] = None
    expiry_at: Optional[str] = None
    is_pinned: bool = False
    acknowledgement_required: bool = False
    allow_expired_view: bool = True
    send_email_notification: bool = False


class AnnouncementUpdatePayload(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=220)
    short_description: Optional[str] = Field(default=None, max_length=500)
    content_html: Optional[str] = None
    category: Optional[str] = None
    priority: Optional[AnnouncementPriorityLiteral] = None
    target_audience_type: Optional[TargetAudienceLiteral] = None
    target_departments: Optional[List[str]] = None
    target_academic_years: Optional[List[str]] = None
    target_graduation_batches: Optional[List[str]] = None
    target_drive_id: Optional[str] = None
    target_student_ids: Optional[List[str]] = None
    publish_at: Optional[str] = None
    expiry_at: Optional[str] = None
    is_pinned: Optional[bool] = None
    acknowledgement_required: Optional[bool] = None
    allow_expired_view: Optional[bool] = None
    send_email_notification: Optional[bool] = None


class AnnouncementPublishActionPayload(BaseModel):
    action: Literal["publish_now", "schedule", "cancel_schedule", "archive", "extend_expiry"]
    publish_at: Optional[str] = None
    expiry_at: Optional[str] = None


class AnnouncementPinPayload(BaseModel):
    is_pinned: bool = True


class AnnouncementCategoriesPayload(BaseModel):
    categories: List[str] = Field(default_factory=list)


class AnnouncementAudienceEstimateResponse(BaseModel):
    targeted_count: int = 0
    sample_students: List[Dict[str, str]] = Field(default_factory=list)


class AnnouncementRecipientRow(BaseModel):
    student_id: str
    full_name: str
    usn: str = ""
    department: str = ""
    academic_year: str = ""
    graduation_year: str = ""
    is_read: bool = False
    read_at: str = ""
    view_count: int = 0
    is_acknowledged: bool = False
    acknowledged_at: str = ""


class AnnouncementOfficerItem(BaseModel):
    id: str
    college_id: str
    college_name: str = ""
    title: str
    short_description: str = ""
    content_html: str = ""
    category: str = "General Announcement"
    priority: str = "Normal"
    status: str = "Draft"
    target_audience_type: str = "all_students"
    target_departments: List[str] = Field(default_factory=list)
    target_academic_years: List[str] = Field(default_factory=list)
    target_graduation_batches: List[str] = Field(default_factory=list)
    target_drive_id: str = ""
    target_student_ids: List[str] = Field(default_factory=list)
    publish_at: str = ""
    expiry_at: str = ""
    is_pinned: bool = False
    acknowledgement_required: bool = False
    allow_expired_view: bool = True
    send_email_notification: bool = False
    attachments: List[AnnouncementAttachmentItem] = Field(default_factory=list)
    targeted_count: int = 0
    viewed_count: int = 0
    total_views: int = 0
    read_percentage: float = 0.0
    acknowledged_count: int = 0
    pending_acknowledgement_count: int = 0
    created_by_name: str = "Placement Officer"
    created_at: str = ""
    updated_at: str = ""


class AnnouncementOfficerDetailResponse(AnnouncementOfficerItem):
    history: List[AnnouncementHistoryItem] = Field(default_factory=list)


class AnnouncementDashboardAnalytics(BaseModel):
    total_announcements: int = 0
    published_announcements: int = 0
    scheduled_announcements: int = 0
    draft_announcements: int = 0
    expired_announcements: int = 0
    archived_announcements: int = 0
    total_student_views: int = 0
    recent_announcements: List[AnnouncementOfficerItem] = Field(default_factory=list)
    urgent_announcements: List[AnnouncementOfficerItem] = Field(default_factory=list)
    upcoming_scheduled: List[AnnouncementOfficerItem] = Field(default_factory=list)
    most_viewed_announcements: List[AnnouncementOfficerItem] = Field(default_factory=list)
    acknowledgement_summary: List[Dict[str, Any]] = Field(default_factory=list)


class AnnouncementOfficerListResponse(BaseModel):
    total: int = 0
    page: int = 1
    page_size: int = 12
    total_pages: int = 1
    items: List[AnnouncementOfficerItem] = Field(default_factory=list)
    analytics: AnnouncementDashboardAnalytics
    categories: List[str] = Field(default_factory=list)
    departments: List[str] = Field(default_factory=list)
    academic_years: List[str] = Field(default_factory=list)
    graduation_batches: List[str] = Field(default_factory=list)
    drives: List[Dict[str, str]] = Field(default_factory=list)
    students_picker: List[Dict[str, str]] = Field(default_factory=list)


class AnnouncementEngagementAnalyticsResponse(BaseModel):
    announcement_id: str
    title: str
    status: str
    acknowledgement_required: bool
    total_targeted: int = 0
    viewed_count: int = 0
    unviewed_count: int = 0
    total_views: int = 0
    read_percentage: float = 0.0
    acknowledged_count: int = 0
    pending_acknowledgement_count: int = 0
    recipients: List[AnnouncementRecipientRow] = Field(default_factory=list)


# ── Student-facing Schemas ────────────────────────────────────────────────────


class StudentAnnouncementItem(BaseModel):
    id: str
    college_name: str = ""
    title: str
    short_description: str = ""
    content_html: str = ""
    category: str = "General Announcement"
    priority: str = "Normal"
    status: str = "Published"
    is_pinned: bool = False
    acknowledgement_required: bool = False
    is_read: bool = False
    read_at: str = ""
    is_acknowledged: bool = False
    acknowledged_at: str = ""
    publish_at: str = ""
    expiry_at: str = ""
    attachments: List[AnnouncementAttachmentItem] = Field(default_factory=list)
    created_by_name: str = "Placement Office"


class StudentAnnouncementsListResponse(BaseModel):
    total: int = 0
    unread_count: int = 0
    urgent_count: int = 0
    pending_ack_count: int = 0
    categories: List[str] = Field(default_factory=list)
    items: List[StudentAnnouncementItem] = Field(default_factory=list)
