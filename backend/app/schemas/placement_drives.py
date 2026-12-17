"""
app/schemas/placement_drives.py
---------------------------------
Pydantic v2 schemas for the Placement Drives Management System
(`/placement/drives` and `/api/placement/drives`).
"""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


DRIVE_STATUS_VALUES = [
    "Draft",
    "Upcoming",
    "Registration Open",
    "Registration Closed",
    "Ongoing",
    "Completed",
    "Cancelled",
]

DriveStatusLiteral = Literal[
    "Draft",
    "Upcoming",
    "Registration Open",
    "Registration Closed",
    "Ongoing",
    "Completed",
    "Cancelled",
]

ELIGIBILITY_RESULT_VALUES = ["Eligible", "Not Eligible", "Pending Verification"]
EligibilityResultLiteral = Literal["Eligible", "Not Eligible", "Pending Verification"]

APPLICANT_STATUS_VALUES = [
    "Submitted",
    "Approved",
    "Shortlisted",
    "Rejected",
    "In Progress",
    "Selected",
    "Waitlisted",
]
ApplicantStatusLiteral = Literal[
    "Submitted",
    "Approved",
    "Shortlisted",
    "Rejected",
    "In Progress",
    "Selected",
    "Waitlisted",
]

RESULT_CATEGORY_VALUES = [
    "Pending Results",
    "Selected",
    "Rejected",
    "Waitlisted",
    "Offer Accepted",
    "Offer Declined",
]
ResultCategoryLiteral = Literal[
    "Pending Results",
    "Selected",
    "Rejected",
    "Waitlisted",
    "Offer Accepted",
    "Offer Declined",
]

DEFAULT_ROUND_BLUEPRINT = [
    ("Application Submitted", False),
    ("Application Shortlisted", False),
    ("Aptitude Test", False),
    ("Technical Interview", False),
    ("Group Discussion", True),
    ("HR Interview", False),
    ("Final Selection", False),
]


class DriveScheduleEvent(BaseModel):
    id: str = ""
    label: str
    date: str = ""
    time: str = ""
    notes: str = ""


class RecruitmentRoundItem(BaseModel):
    id: str
    name: str
    order: int = 1
    is_optional: bool = False
    round_date: str = ""
    round_time: str = ""
    venue_or_link: str = ""
    instructions: str = ""
    status: Literal["pending", "in_progress", "completed"] = "pending"
    passed_count: int = 0
    rejected_count: int = 0
    pending_count: int = 0
    created_at: str = ""


class DriveRoundCreatePayload(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    order: Optional[int] = Field(default=None, ge=1, le=50)
    is_optional: bool = False
    round_date: str = ""
    round_time: str = ""
    venue_or_link: str = ""
    instructions: str = ""


class DriveRoundUpdatePayload(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=150)
    order: Optional[int] = Field(default=None, ge=1, le=50)
    is_optional: Optional[bool] = None
    round_date: Optional[str] = None
    round_time: Optional[str] = None
    venue_or_link: Optional[str] = None
    instructions: Optional[str] = None
    status: Optional[Literal["pending", "in_progress", "completed"]] = None


class DriveRoundStudentUpdateEntry(BaseModel):
    student_id: str
    outcome: Literal["pending", "passed", "failed", "waitlisted", "skipped"]
    remarks: str = ""
    advance_to_next: bool = True


class DriveRoundResultsPayload(BaseModel):
    entries: List[DriveRoundStudentUpdateEntry] = Field(default_factory=list)


class DriveStudentRoundProgress(BaseModel):
    round_id: str
    round_name: str
    order: int = 1
    outcome: str = "pending"
    remarks: str = ""
    updated_at: str = ""
    updated_by: str = ""


class DriveApplicantItem(BaseModel):
    id: str
    drive_id: str
    student_id: str
    full_name: str
    usn: str = ""
    department: str = ""
    course: str = ""
    semester: str = ""
    graduation_year: str = ""
    email: str = ""
    phone: str = ""
    cgpa: Optional[float] = None
    tenth_percentage: Optional[float] = None
    twelve_percentage: Optional[float] = None
    backlogs: Optional[int] = None
    skills: List[str] = Field(default_factory=list)
    resume_id: Optional[str] = None
    resume_title: str = ""
    resume_url: str = ""
    eligibility_status: EligibilityResultLiteral = "Pending Verification"
    eligibility_reasons: List[str] = Field(default_factory=list)
    application_status: ApplicantStatusLiteral = "Submitted"
    current_round_id: Optional[str] = None
    current_round_name: str = "Application Submitted"
    result_category: ResultCategoryLiteral = "Pending Results"
    final_ctc: str = ""
    offer_date: str = ""
    offer_status: str = ""
    officer_remarks: str = ""
    round_timeline: List[DriveStudentRoundProgress] = Field(default_factory=list)
    registered_at: str = ""
    updated_at: str = ""


class DriveApplicantStatusPayload(BaseModel):
    application_status: ApplicantStatusLiteral
    remarks: str = ""


class DriveApplicantBulkPayload(BaseModel):
    student_ids: List[str] = Field(..., min_length=1)
    application_status: ApplicantStatusLiteral
    remarks: str = ""


class DriveRegisterStudentPayload(BaseModel):
    student_id: Optional[str] = None
    resume_id: Optional[str] = None
    notes: str = ""


class DriveResultCreateEntry(BaseModel):
    student_id: str
    result_category: ResultCategoryLiteral
    final_ctc: str = ""
    offer_date: str = ""
    offer_status: str = ""
    remarks: str = ""


class DriveResultsBatchPayload(BaseModel):
    results: List[DriveResultCreateEntry] = Field(default_factory=list)


class DriveSingleResultUpdatePayload(BaseModel):
    result_category: ResultCategoryLiteral
    final_ctc: Optional[str] = None
    offer_date: Optional[str] = None
    offer_status: Optional[str] = None
    remarks: Optional[str] = None


class DriveCreatePayload(BaseModel):
    # Step 1: Company Info
    company_id: Optional[str] = None
    company_name: str = Field(..., min_length=1, max_length=200)
    company_logo: str = ""
    company_website: str = ""
    hr_name: str = ""
    hr_email: str = ""
    hr_phone: str = ""

    # Step 2: Drive Info
    drive_title: str = Field(..., min_length=1, max_length=220)
    job_role: str = Field(..., min_length=1, max_length=180)
    job_description: str = ""
    job_type: str = "Full-Time"  # Full-Time | Internship
    employment_type: str = "Full-Time"
    work_location: str = ""
    work_mode: str = "On-site"  # On-site | Remote | Hybrid
    salary_package: str = ""
    min_salary: Optional[float] = None
    max_salary: Optional[float] = None
    vacancies: int = Field(default=1, ge=1, le=5000)
    bond_details: str = ""

    # Step 3: Eligibility Criteria
    eligible_departments: List[str] = Field(default_factory=list)
    eligible_courses: List[str] = Field(default_factory=list)
    min_cgpa: Optional[float] = Field(default=None, ge=0.0, le=10.0)
    min_10th_percentage: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    min_12th_percentage: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    max_backlogs: Optional[int] = Field(default=None, ge=0, le=50)
    backlog_policy: str = ""
    graduation_year: str = ""
    required_technical_skills: List[str] = Field(default_factory=list)
    required_soft_skills: List[str] = Field(default_factory=list)
    additional_eligibility_requirements: str = ""

    # Step 4: Drive Schedule
    registration_start_date: str = ""
    registration_deadline: str = ""
    pre_placement_talk_date: str = ""
    aptitude_test_date: str = ""
    technical_interview_date: str = ""
    hr_interview_date: str = ""
    final_result_date: str = ""
    drive_venue_or_link: str = ""
    custom_dates: List[DriveScheduleEvent] = Field(default_factory=list)

    # Step 5: Publish / Academic metadata
    publish_now: bool = False
    status: Optional[DriveStatusLiteral] = None
    academic_year: str = ""


class DriveUpdatePayload(BaseModel):
    company_id: Optional[str] = None
    company_name: Optional[str] = None
    company_logo: Optional[str] = None
    company_website: Optional[str] = None
    hr_name: Optional[str] = None
    hr_email: Optional[str] = None
    hr_phone: Optional[str] = None

    drive_title: Optional[str] = None
    job_role: Optional[str] = None
    job_description: Optional[str] = None
    job_type: Optional[str] = None
    employment_type: Optional[str] = None
    work_location: Optional[str] = None
    work_mode: Optional[str] = None
    salary_package: Optional[str] = None
    min_salary: Optional[float] = None
    max_salary: Optional[float] = None
    vacancies: Optional[int] = Field(default=None, ge=1, le=5000)
    bond_details: Optional[str] = None

    eligible_departments: Optional[List[str]] = None
    eligible_courses: Optional[List[str]] = None
    min_cgpa: Optional[float] = Field(default=None, ge=0.0, le=10.0)
    min_10th_percentage: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    min_12th_percentage: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    max_backlogs: Optional[int] = Field(default=None, ge=0, le=50)
    backlog_policy: Optional[str] = None
    graduation_year: Optional[str] = None
    required_technical_skills: Optional[List[str]] = None
    required_soft_skills: Optional[List[str]] = None
    additional_eligibility_requirements: Optional[str] = None

    registration_start_date: Optional[str] = None
    registration_deadline: Optional[str] = None
    pre_placement_talk_date: Optional[str] = None
    aptitude_test_date: Optional[str] = None
    technical_interview_date: Optional[str] = None
    hr_interview_date: Optional[str] = None
    final_result_date: Optional[str] = None
    drive_venue_or_link: Optional[str] = None
    custom_dates: Optional[List[DriveScheduleEvent]] = None
    academic_year: Optional[str] = None


class DrivePublishPayload(BaseModel):
    publish: bool = True
    notify_eligible_students: bool = True


class DriveStatusOverridePayload(BaseModel):
    status: DriveStatusLiteral
    manual_override: bool = True
    reason: str = ""


class DriveActivityEntry(BaseModel):
    id: str
    action: str
    actor: str = "Placement Officer"
    detail: str = ""
    timestamp: str = ""


class DriveEligibilityPreviewStudent(BaseModel):
    student_id: str
    full_name: str
    usn: str = ""
    department: str = ""
    course: str = ""
    cgpa: Optional[float] = None
    tenth_percentage: Optional[float] = None
    twelve_percentage: Optional[float] = None
    backlogs: Optional[int] = None
    graduation_year: str = ""
    email: str = ""
    has_resume: bool = False
    is_registered: bool = False
    eligibility_status: EligibilityResultLiteral
    eligibility_reasons: List[str] = Field(default_factory=list)


class DriveDirectoryItem(BaseModel):
    id: str
    college_id: str
    academic_year: str = ""
    company_id: str = ""
    company_name: str
    company_logo: str = ""
    company_website: str = ""
    hr_name: str = ""
    hr_email: str = ""
    hr_phone: str = ""

    drive_title: str
    job_role: str
    job_description: str = ""
    job_type: str = "Full-Time"
    employment_type: str = "Full-Time"
    work_location: str = ""
    work_mode: str = "On-site"
    salary_package: str = ""
    min_salary: Optional[float] = None
    max_salary: Optional[float] = None
    vacancies: int = 1
    bond_details: str = ""

    eligible_departments: List[str] = Field(default_factory=list)
    eligible_courses: List[str] = Field(default_factory=list)
    min_cgpa: Optional[float] = None
    min_10th_percentage: Optional[float] = None
    min_12th_percentage: Optional[float] = None
    max_backlogs: Optional[int] = None
    backlog_policy: str = ""
    graduation_year: str = ""
    required_technical_skills: List[str] = Field(default_factory=list)
    required_soft_skills: List[str] = Field(default_factory=list)
    additional_eligibility_requirements: str = ""

    registration_start_date: str = ""
    registration_deadline: str = ""
    pre_placement_talk_date: str = ""
    aptitude_test_date: str = ""
    technical_interview_date: str = ""
    hr_interview_date: str = ""
    final_result_date: str = ""
    drive_date: str = ""
    drive_venue_or_link: str = ""
    custom_dates: List[DriveScheduleEvent] = Field(default_factory=list)

    status: str = "Draft"
    manual_status_override: bool = False
    is_published: bool = False
    results_published: bool = False
    results_published_at: str = ""

    registered_count: int = 0
    eligible_students_count: int = 0
    shortlisted_count: int = 0
    selected_count: int = 0
    offers_count: int = 0
    rounds_count: int = 7
    created_at: str = ""
    updated_at: str = ""


class DriveAnalyticsOverviewResponse(BaseModel):
    total_drives: int = 0
    draft_drives: int = 0
    upcoming_drives: int = 0
    registration_open_drives: int = 0
    registration_closed_drives: int = 0
    ongoing_drives: int = 0
    completed_drives: int = 0
    cancelled_drives: int = 0
    total_registered_students: int = 0
    total_selected_students: int = 0
    total_offers_generated: int = 0
    status_distribution: List[Dict[str, Any]] = Field(default_factory=list)
    registration_activity: List[Dict[str, Any]] = Field(default_factory=list)
    upcoming_drives_list: List[DriveDirectoryItem] = Field(default_factory=list)
    recently_completed_drives: List[DriveDirectoryItem] = Field(default_factory=list)


class DriveListResponse(BaseModel):
    total: int = 0
    page: int = 1
    page_size: int = 12
    total_pages: int = 1
    items: List[DriveDirectoryItem] = Field(default_factory=list)
    analytics: DriveAnalyticsOverviewResponse
    companies: List[Dict[str, Any]] = Field(default_factory=list)
    departments: List[str] = Field(default_factory=list)


class DriveCompleteDetailResponse(DriveDirectoryItem):
    rounds: List[RecruitmentRoundItem] = Field(default_factory=list)
    applicants: List[DriveApplicantItem] = Field(default_factory=list)
    eligibility_students: List[DriveEligibilityPreviewStudent] = Field(default_factory=list)
    activity_history: List[DriveActivityEntry] = Field(default_factory=list)
    results_summary: Dict[str, int] = Field(default_factory=dict)
