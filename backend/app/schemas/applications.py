"""
app/schemas/applications.py
---------------------------
Pydantic models for the Student Application Tracking Module:
- 9-stage status pipeline
- Full application metadata & timeline history
- Interview rounds & follow-up reminders
- Analytics summary (KPI cards, status distribution, monthly trend, Job vs Internship)
"""
from __future__ import annotations

from typing import List, Literal, Optional
from pydantic import BaseModel, Field


APPLICATION_PIPELINE_STAGES = [
    "Interested",
    "Applied",
    "Under Review",
    "Shortlisted",
    "Assessment",
    "Interview Scheduled",
    "Selected",
    "Rejected",
    "Withdrawn",
]

ApplicationPipelineStatus = Literal[
    "Interested",
    "Applied",
    "Under Review",
    "Shortlisted",
    "Assessment",
    "Interview Scheduled",
    "Selected",
    "Rejected",
    "Withdrawn",
]

ApplicationTypeLiteral = Literal["Job", "Internship"]


class ApplicationTimelineEntry(BaseModel):
    id: str
    status: str
    previous_status: Optional[str] = None
    note: str = ""
    changed_by: str = "Student"
    changed_at: str = ""


class ApplicationInterviewItem(BaseModel):
    id: str
    round_name: str = "Interview Round"
    interview_date: str  # YYYY-MM-DD
    interview_time: str = ""  # HH:MM or readable time
    meeting_link: str = ""
    location_or_mode: str = "Online"
    prep_notes: str = ""
    status: Literal["scheduled", "completed", "cancelled"] = "scheduled"
    reminder_enabled: bool = True
    notification_sent: bool = False
    created_at: str = ""


class ApplicationReminderItem(BaseModel):
    id: str
    title: str
    remind_date: str  # YYYY-MM-DD
    remind_time: str = ""
    reminder_type: Literal["follow_up", "interview", "deadline", "custom"] = "follow_up"
    note: str = ""
    is_completed: bool = False
    notification_sent: bool = False
    created_at: str = ""


class ApplicationCreate(BaseModel):
    company_name: str = Field(..., min_length=1, max_length=200)
    job_title: str = Field(..., min_length=1, max_length=200)
    job_description: str = Field(default="", max_length=12000)
    application_type: ApplicationTypeLiteral = "Job"
    company_website: str = Field(default="", max_length=500)
    application_url: str = Field(default="", max_length=1000)
    applied_date: Optional[str] = Field(default=None, max_length=32)
    status: ApplicationPipelineStatus = "Applied"
    location: str = Field(default="", max_length=200)
    salary: str = Field(default="", max_length=150)
    resume_id: Optional[str] = Field(default=None, max_length=100)
    resume_used: str = Field(default="", max_length=200)
    notes: str = Field(default="", max_length=4000)
    job_id: Optional[str] = Field(default=None, max_length=100)


class ApplicationUpdate(BaseModel):
    company_name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    job_title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    job_description: Optional[str] = Field(default=None, max_length=12000)
    application_type: Optional[ApplicationTypeLiteral] = None
    company_website: Optional[str] = Field(default=None, max_length=500)
    application_url: Optional[str] = Field(default=None, max_length=1000)
    applied_date: Optional[str] = Field(default=None, max_length=32)
    status: Optional[ApplicationPipelineStatus] = None
    location: Optional[str] = Field(default=None, max_length=200)
    salary: Optional[str] = Field(default=None, max_length=150)
    resume_id: Optional[str] = Field(default=None, max_length=100)
    resume_used: Optional[str] = Field(default=None, max_length=200)
    notes: Optional[str] = Field(default=None, max_length=4000)


class ApplicationStatusUpdatePayload(BaseModel):
    status: ApplicationPipelineStatus
    note: str = Field(default="", max_length=1000)


class ApplicationInterviewCreate(BaseModel):
    round_name: str = Field(default="Interview Round", min_length=1, max_length=150)
    interview_date: str = Field(..., min_length=8, max_length=32)
    interview_time: str = Field(default="", max_length=32)
    meeting_link: str = Field(default="", max_length=1000)
    location_or_mode: str = Field(default="Online", max_length=150)
    prep_notes: str = Field(default="", max_length=4000)
    reminder_enabled: bool = True


class ApplicationInterviewUpdate(BaseModel):
    round_name: Optional[str] = Field(default=None, min_length=1, max_length=150)
    interview_date: Optional[str] = Field(default=None, min_length=8, max_length=32)
    interview_time: Optional[str] = Field(default=None, max_length=32)
    meeting_link: Optional[str] = Field(default=None, max_length=1000)
    location_or_mode: Optional[str] = Field(default=None, max_length=150)
    prep_notes: Optional[str] = Field(default=None, max_length=4000)
    status: Optional[Literal["scheduled", "completed", "cancelled"]] = None
    reminder_enabled: Optional[bool] = None


class ApplicationReminderCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    remind_date: str = Field(..., min_length=8, max_length=32)
    remind_time: str = Field(default="", max_length=32)
    reminder_type: Literal["follow_up", "interview", "deadline", "custom"] = "follow_up"
    note: str = Field(default="", max_length=2000)


class ApplicationReminderUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    remind_date: Optional[str] = Field(default=None, min_length=8, max_length=32)
    remind_time: Optional[str] = Field(default=None, max_length=32)
    note: Optional[str] = Field(default=None, max_length=2000)
    is_completed: Optional[bool] = None


class SaveJobToTrackerPayload(BaseModel):
    status: ApplicationPipelineStatus = "Interested"
    resume_id: Optional[str] = None
    notes: str = Field(default="", max_length=2000)


class ApplicationOut(BaseModel):
    id: str
    user_id: str
    job_id: Optional[str] = None
    company_name: str
    job_title: str
    job_description: str = ""
    application_type: str = "Job"
    company_website: str = ""
    application_url: str = ""
    applied_date: str = ""
    status: str = "Applied"
    location: str = ""
    salary: str = ""
    resume_id: Optional[str] = None
    resume_used: str = ""
    notes: str = ""
    source: str = "manual"
    rejection_reason: str = ""
    status_history: List[ApplicationTimelineEntry] = Field(default_factory=list)
    interviews: List[ApplicationInterviewItem] = Field(default_factory=list)
    reminders: List[ApplicationReminderItem] = Field(default_factory=list)
    next_interview_date: Optional[str] = None
    pending_reminders_count: int = 0
    created_at: str = ""
    updated_at: str = ""


class ApplicationsListResponse(BaseModel):
    total: int = 0
    page: int = 1
    page_size: int = 20
    total_pages: int = 1
    items: List[ApplicationOut] = Field(default_factory=list)
    resumes: List[dict] = Field(default_factory=list)


class StatusCountItem(BaseModel):
    status: str
    count: int = 0


class MonthlyActivityItem(BaseModel):
    month: str
    label: str
    count: int = 0
    jobs: int = 0
    internships: int = 0


class UpcomingInterviewItem(BaseModel):
    application_id: str
    company_name: str
    job_title: str
    interview_id: str
    round_name: str
    interview_date: str
    interview_time: str = ""
    meeting_link: str = ""
    location_or_mode: str = "Online"
    prep_notes: str = ""


class UpcomingReminderItem(BaseModel):
    application_id: str
    company_name: str
    job_title: str
    reminder_id: str
    title: str
    remind_date: str
    remind_time: str = ""
    reminder_type: str = "follow_up"
    note: str = ""


class ApplicationsAnalyticsResponse(BaseModel):
    total_applications: int = 0
    interested: int = 0
    applied: int = 0
    under_review: int = 0
    shortlisted: int = 0
    assessment: int = 0
    interview_scheduled: int = 0
    selected: int = 0
    rejected: int = 0
    withdrawn: int = 0
    jobs_count: int = 0
    internships_count: int = 0
    status_distribution: List[StatusCountItem] = Field(default_factory=list)
    monthly_activity: List[MonthlyActivityItem] = Field(default_factory=list)
    upcoming_interviews: List[UpcomingInterviewItem] = Field(default_factory=list)
    upcoming_reminders: List[UpcomingReminderItem] = Field(default_factory=list)
    due_notifications_dispatched: int = 0
