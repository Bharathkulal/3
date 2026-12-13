"""
app/schemas/placement.py
------------------------
Pydantic schemas for the Placement Officer Portal (`/api/placement/*`).
"""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional, Tuple
from pydantic import BaseModel, EmailStr, Field, field_validator

PLACEMENT_STATUS_VALUES: Tuple[str, ...] = (
    "Not Registered",
    "Registered",
    "Eligible",
    "Applied",
    "Shortlisted",
    "Interview Scheduled",
    "Selected",
    "Rejected",
    "Placed",
)

PlacementStatusLiteral = Literal[
    "Not Registered",
    "Registered",
    "Eligible",
    "Applied",
    "Shortlisted",
    "Interview Scheduled",
    "Selected",
    "Rejected",
    "Placed",
]

COMPANY_COLLABORATION_STATUSES: Tuple[str, ...] = (
    "Prospect",
    "Contacted",
    "Interested",
    "Partnership Active",
    "Recruitment Ongoing",
    "Inactive",
)

CompanyCollaborationStatusLiteral = Literal[
    "Prospect",
    "Contacted",
    "Interested",
    "Partnership Active",
    "Recruitment Ongoing",
    "Inactive",
]

OPPORTUNITY_STATUS_VALUES: Tuple[str, ...] = (
    "Draft",
    "Published",
    "Applications Open",
    "Applications Paused",
    "Deadline Passed",
    "Closed",
    "Archived",
)

OpportunityStatusLiteral = Literal[
    "Draft",
    "Published",
    "Applications Open",
    "Applications Paused",
    "Deadline Passed",
    "Closed",
    "Archived",
]

APPLICATION_STATUS_VALUES: Tuple[str, ...] = (
    "Applied",
    "Under Review",
    "Shortlisted",
    "Interview Scheduled",
    "Selected",
    "Rejected",
    "Withdrawn",
)

OpportunityApplicationStatusLiteral = Literal[
    "Applied",
    "Under Review",
    "Shortlisted",
    "Interview Scheduled",
    "Selected",
    "Rejected",
    "Withdrawn",
]


class PreviousYearComparison(BaseModel):
    previous_academic_year: str
    previous_placed_students: int = 0
    previous_eligible_students: int = 0
    previous_placement_percentage: float = 0.0
    percentage_delta: float = 0.0


class DepartmentStatistic(BaseModel):
    department: str
    total_students: int = 0
    eligible_students: int = 0
    placed_students: int = 0
    placement_percentage: float = 0.0


class PlacementOverviewStats(BaseModel):
    placed: int = 0
    unplaced: int = 0
    participating_in_recruitment: int = 0
    not_yet_placed: int = 0


class PlacementActivityItem(BaseModel):
    id: str
    activity_type: str  # drive_created | student_registered | shortlisted | interview_updated | offer_recorded
    title: str
    description: str = ""
    created_at: str = ""


class UpcomingDriveItem(BaseModel):
    id: str
    company_name: str
    job_role: str
    drive_date: str
    registration_deadline: str = ""
    registered_students_count: int = 0
    status: str = "upcoming"


class PlacementDashboardResponse(BaseModel):
    officer_name: str
    officer_email: str
    college_id: str
    college_name: str
    academic_year: str
    available_academic_years: List[str] = Field(default_factory=list)
    total_students: int = 0
    eligible_students: int = 0
    placed_students: int = 0
    unplaced_students: int = 0
    total_companies: int = 0
    active_drives: int = 0
    total_offers: int = 0
    placement_percentage: float = 0.0
    previous_year_comparison: Optional[PreviousYearComparison] = None
    placement_overview: PlacementOverviewStats = Field(default_factory=PlacementOverviewStats)
    department_statistics: List[DepartmentStatistic] = Field(default_factory=list)
    recent_activities: List[PlacementActivityItem] = Field(default_factory=list)
    upcoming_drives: List[UpcomingDriveItem] = Field(default_factory=list)


class PlacementOfficerProfileResponse(BaseModel):
    user_id: str
    full_name: str
    email: str
    username: Optional[str] = None
    role: str
    college_id: str
    college_name: str
    designation: str = "Placement Officer"
    phone: str = ""
    default_academic_year: str = ""


class PlacementSettingsPayload(BaseModel):
    default_academic_year: str = Field(..., min_length=4, max_length=20)
    min_eligible_cgpa: float = Field(default=6.0, ge=0.0, le=10.0)
    max_backlogs: Optional[int] = Field(default=None, ge=0, le=50)
    email_notifications: bool = True


class PlacementSettingsResponse(PlacementSettingsPayload):
    college_id: str
    college_name: str
    updated_at: str = ""


# ── Placement Student Management Schemas ─────────────────────────────────────


class StudentAnalyticsSummary(BaseModel):
    total_students: int = 0
    department_counts: List[Dict[str, Any]] = Field(default_factory=list)
    eligible_students: int = 0
    ineligible_students: int = 0
    completed_profiles: int = 0
    without_resumes: int = 0
    placed_students: int = 0
    not_yet_placed: int = 0
    active_students: int = 0
    inactive_students: int = 0


class CompanyDriveCriteriaOption(BaseModel):
    id: str
    company_name: str
    job_role: str
    min_cgpa: Optional[float] = None
    max_backlogs: Optional[int] = None
    allowed_departments: List[str] = Field(default_factory=list)


class StudentDirectoryItem(BaseModel):
    id: str
    user_id: str
    full_name: str
    email: str
    username: Optional[str] = None
    usn: str = ""
    avatar_url: str = ""
    department: str = ""
    program: str = ""
    semester: str = ""
    cgpa: Optional[float] = None
    backlogs: int = 0
    placement_status: str = "Registered"
    is_active: bool = True
    eligible: bool = False
    eligibility_reasons: List[str] = Field(default_factory=list)
    has_resume: bool = False
    resume_count: int = 0
    latest_ats_score: Optional[int] = None
    profile_completion: int = 0
    applications_count: int = 0
    offers_count: int = 0
    phone: str = ""
    graduation_year: str = ""
    academic_year: str = ""
    created_at: str = ""


class StudentDirectoryResponse(BaseModel):
    items: List[StudentDirectoryItem] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 15
    total_pages: int = 1
    analytics: StudentAnalyticsSummary = Field(default_factory=StudentAnalyticsSummary)
    departments: List[str] = Field(default_factory=list)
    semesters: List[str] = Field(default_factory=list)
    min_eligible_cgpa: float = 6.0
    max_allowed_backlogs: Optional[int] = None
    company_drives: List[CompanyDriveCriteriaOption] = Field(default_factory=list)


class StudentResumeSummary(BaseModel):
    id: str
    title: str
    source_type: str = "uploaded"
    filename: Optional[str] = None
    cloudinary_url: Optional[str] = None
    page_count: int = 1
    total_words: int = 0
    is_default: bool = False
    phase2_approved: bool = False
    latest_ats_score: Optional[int] = None
    updated_at: str = ""


class StudentATSSummary(BaseModel):
    id: str
    resume_id: str
    overall_score: int = 0
    breakdown: Dict[str, Any] = Field(default_factory=dict)
    target_role_used: str = ""
    created_at: str = ""


class StudentApplicationSummary(BaseModel):
    id: str
    job_id: str = ""
    job_title: str
    company: str
    job_type: str = ""
    status: str = "applied"
    match_score: Optional[int] = None
    applied_at: str = ""


class StudentOfferSummary(BaseModel):
    id: str
    company_name: str
    job_role: str = ""
    package_lpa: Optional[str] = None
    status: str = "offered"
    offer_date: str = ""
    academic_year: str = ""


class StudentCompleteProfileResponse(StudentDirectoryItem):
    headline: str = ""
    bio: str = ""
    location: str = ""
    college_id: str = ""
    college_name: str = ""
    linkedin: str = ""
    github: str = ""
    portfolio: str = ""
    eligible_override: Optional[bool] = None
    technical_skills: List[str] = Field(default_factory=list)
    soft_skills: List[str] = Field(default_factory=list)
    academic_history: List[Dict[str, Any]] = Field(default_factory=list)
    certifications: List[Dict[str, Any]] = Field(default_factory=list)
    projects: List[Dict[str, Any]] = Field(default_factory=list)
    internships_and_experience: List[Dict[str, Any]] = Field(default_factory=list)
    resumes: List[StudentResumeSummary] = Field(default_factory=list)
    latest_ats_analysis: Optional[StudentATSSummary] = None
    applied_jobs: List[StudentApplicationSummary] = Field(default_factory=list)
    placement_offers: List[StudentOfferSummary] = Field(default_factory=list)


class StudentCreatePayload(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    usn: str = Field(default="", max_length=60)
    department: str = Field(default="", max_length=100)
    program: str = Field(default="", max_length=100)
    semester: str = Field(default="", max_length=20)
    cgpa: Optional[float] = Field(default=None, ge=0.0, le=10.0)
    backlogs: int = Field(default=0, ge=0, le=50)
    phone: str = Field(default="", max_length=30)
    location: str = Field(default="", max_length=120)
    graduation_year: str = Field(default="", max_length=20)
    academic_year: str = Field(default="", max_length=20)
    placement_status: Optional[PlacementStatusLiteral] = None
    skills: List[str] = Field(default_factory=list)
    eligible_override: Optional[bool] = None
    initial_password: Optional[str] = Field(default=None, min_length=6, max_length=128)


class StudentUpdatePayload(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    email: Optional[EmailStr] = None
    usn: Optional[str] = Field(default=None, max_length=60)
    department: Optional[str] = Field(default=None, max_length=100)
    program: Optional[str] = Field(default=None, max_length=100)
    semester: Optional[str] = Field(default=None, max_length=20)
    cgpa: Optional[float] = Field(default=None, ge=0.0, le=10.0)
    backlogs: Optional[int] = Field(default=None, ge=0, le=50)
    phone: Optional[str] = Field(default=None, max_length=30)
    location: Optional[str] = Field(default=None, max_length=120)
    headline: Optional[str] = Field(default=None, max_length=200)
    graduation_year: Optional[str] = Field(default=None, max_length=20)
    academic_year: Optional[str] = Field(default=None, max_length=20)
    placement_status: Optional[PlacementStatusLiteral] = None
    skills: Optional[List[str]] = None
    eligible_override: Optional[bool] = None
    clear_eligible_override: bool = False


class StudentStatusTogglePayload(BaseModel):
    is_active: bool


class StudentPlacementStatusUpdatePayload(BaseModel):
    placement_status: PlacementStatusLiteral
    company_name: str = Field(default="", max_length=150)
    notes: str = Field(default="", max_length=400)


class StudentEligibilityConfigPayload(BaseModel):
    min_eligible_cgpa: float = Field(..., ge=0.0, le=10.0)
    max_allowed_backlogs: Optional[int] = Field(default=None, ge=0, le=50)


class StudentImportRowError(BaseModel):
    row_number: int
    email: str = ""
    usn: str = ""
    reason: str


class StudentImportResult(BaseModel):
    imported_count: int = 0
    skipped_duplicate_count: int = 0
    error_count: int = 0
    errors: List[StudentImportRowError] = Field(default_factory=list)
    imported_students: List[StudentDirectoryItem] = Field(default_factory=list)


# ── Placement Company Management Schemas ─────────────────────────────────────


class CompanyCommunicationLog(BaseModel):
    id: str
    log_type: str = "discussion"  # meeting | call | email | discussion | agreement
    summary: str
    discussed_by: str = ""
    meeting_date: str = ""
    follow_up_date: str = ""
    created_at: str = ""


class CompanyDriveRecord(BaseModel):
    id: str
    company_id: str = ""
    company_name: str
    job_role: str
    title: str = ""
    drive_date: str = ""
    registration_deadline: str = ""
    vacancies: int = 0
    applicants_count: int = 0
    shortlisted_count: int = 0
    selected_count: int = 0
    hired_count: int = 0
    salary_package: str = ""
    min_cgpa: Optional[float] = None
    max_backlogs: Optional[int] = None
    branches_eligible: List[str] = Field(default_factory=list)
    status: str = "upcoming"
    academic_year: str = ""


class CompanyJobListingSummary(BaseModel):
    id: str
    title: str
    job_type: str = "Full-Time"
    work_mode: str = "On-site"
    location: str = ""
    salary: str = ""
    skills_required: List[str] = Field(default_factory=list)
    vacancies: Optional[int] = None
    applicants_count: int = 0
    is_active: bool = True
    posted_at: str = ""


class CompanyStudentPipelineItem(BaseModel):
    student_id: str
    full_name: str
    usn: str = ""
    department: str = ""
    email: str = ""
    role: str = ""
    stage: str = "Applied"  # Applied | Shortlisted | Selected | Hired | Rejected
    package_lpa: Optional[str] = None
    record_date: str = ""


class CompanyAnalyticsSummary(BaseModel):
    total_companies: int = 0
    active_partner_companies: int = 0
    companies_contacted: int = 0
    companies_offering_internships: int = 0
    companies_offering_fulltime: int = 0
    total_recruitment_drives: int = 0
    total_students_hired: int = 0
    archived_companies: int = 0
    top_recruiting_companies: List[Dict[str, Any]] = Field(default_factory=list)


class CompanyDirectoryItem(BaseModel):
    id: str
    college_id: str
    name: str
    logo_url: str = ""
    industry: str = ""
    website: str = ""
    description: str = ""
    location: str = ""
    company_size: str = ""
    hr_name: str = ""
    hr_email: str = ""
    hr_phone: str = ""
    linkedin_url: str = ""
    collaboration_status: str = "Prospect"
    is_archived: bool = False
    follow_up_date: str = ""
    partnership_agreement: str = ""
    notes: str = ""
    jobs_count: int = 0
    internships_count: int = 0
    total_openings_count: int = 0
    drives_count: int = 0
    students_hired: int = 0
    applicants_count: int = 0
    created_at: str = ""
    updated_at: str = ""


class CompanyDirectoryResponse(BaseModel):
    items: List[CompanyDirectoryItem] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 12
    total_pages: int = 1
    analytics: CompanyAnalyticsSummary = Field(default_factory=CompanyAnalyticsSummary)
    industries: List[str] = Field(default_factory=list)
    locations: List[str] = Field(default_factory=list)


class CompanyCompleteProfileResponse(CompanyDirectoryItem):
    communication_logs: List[CompanyCommunicationLog] = Field(default_factory=list)
    recruitment_drives: List[CompanyDriveRecord] = Field(default_factory=list)
    jobs_and_internships: List[CompanyJobListingSummary] = Field(default_factory=list)
    placement_activities: List[PlacementActivityItem] = Field(default_factory=list)
    applicants: List[CompanyStudentPipelineItem] = Field(default_factory=list)
    shortlisted_students: List[CompanyStudentPipelineItem] = Field(default_factory=list)
    selected_students: List[CompanyStudentPipelineItem] = Field(default_factory=list)
    hiring_history: List[CompanyStudentPipelineItem] = Field(default_factory=list)


class CompanyCreatePayload(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    logo_url: str = Field(default="", max_length=600)
    industry: str = Field(default="", max_length=120)
    website: str = Field(default="", max_length=300)
    description: str = Field(default="", max_length=3000)
    location: str = Field(default="", max_length=150)
    company_size: str = Field(default="", max_length=60)
    hr_name: str = Field(default="", max_length=120)
    hr_email: Optional[EmailStr] = None
    hr_phone: str = Field(default="", max_length=40)
    linkedin_url: str = Field(default="", max_length=400)
    collaboration_status: CompanyCollaborationStatusLiteral = "Prospect"
    follow_up_date: str = Field(default="", max_length=40)
    partnership_agreement: str = Field(default="", max_length=1000)
    notes: str = Field(default="", max_length=2000)

    @field_validator("hr_email", mode="before")
    @classmethod
    def _empty_hr_email_to_none(cls, v: Any) -> Any:
        if isinstance(v, str) and not v.strip():
            return None
        return v


class CompanyUpdatePayload(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    logo_url: Optional[str] = Field(default=None, max_length=600)
    industry: Optional[str] = Field(default=None, max_length=120)
    website: Optional[str] = Field(default=None, max_length=300)
    description: Optional[str] = Field(default=None, max_length=3000)
    location: Optional[str] = Field(default=None, max_length=150)
    company_size: Optional[str] = Field(default=None, max_length=60)
    hr_name: Optional[str] = Field(default=None, max_length=120)
    hr_email: Optional[EmailStr] = None
    hr_phone: Optional[str] = Field(default=None, max_length=40)
    linkedin_url: Optional[str] = Field(default=None, max_length=400)
    collaboration_status: Optional[CompanyCollaborationStatusLiteral] = None
    follow_up_date: Optional[str] = Field(default=None, max_length=40)
    partnership_agreement: Optional[str] = Field(default=None, max_length=1000)
    notes: Optional[str] = Field(default=None, max_length=2000)

    @field_validator("hr_email", mode="before")
    @classmethod
    def _empty_hr_email_to_none(cls, v: Any) -> Any:
        if isinstance(v, str) and not v.strip():
            return None
        return v


class CompanyStatusUpdatePayload(BaseModel):
    collaboration_status: CompanyCollaborationStatusLiteral
    notes: str = Field(default="", max_length=500)


class CompanyArchivePayload(BaseModel):
    is_archived: bool


class CompanyCommunicationPayload(BaseModel):
    log_type: Literal["meeting", "call", "email", "discussion", "agreement"] = "discussion"
    summary: str = Field(..., min_length=2, max_length=1500)
    meeting_date: str = Field(default="", max_length=40)
    follow_up_date: str = Field(default="", max_length=40)
    partnership_agreement: Optional[str] = Field(default=None, max_length=1000)


class CompanyDriveCreatePayload(BaseModel):
    job_role: str = Field(..., min_length=2, max_length=150)
    drive_date: str = Field(..., min_length=4, max_length=40)
    registration_deadline: str = Field(default="", max_length=40)
    vacancies: int = Field(default=1, ge=0, le=5000)
    salary_package: str = Field(default="", max_length=80)
    min_cgpa: Optional[float] = Field(default=None, ge=0.0, le=10.0)
    max_backlogs: Optional[int] = Field(default=None, ge=0, le=50)
    branches_eligible: List[str] = Field(default_factory=list)
    status: Literal["upcoming", "ongoing", "completed", "cancelled"] = "upcoming"
    academic_year: str = Field(default="", max_length=20)


class CompanyJobCreatePayload(BaseModel):
    title: str = Field(..., min_length=2, max_length=160)
    job_type: Literal["Full-Time", "Internship", "Part-Time"] = "Full-Time"
    work_mode: Literal["On-site", "Hybrid", "Remote"] = "On-site"
    location: str = Field(default="", max_length=150)
    salary: str = Field(default="", max_length=100)
    description: str = Field(default="", max_length=4000)
    skills_required: List[str] = Field(default_factory=list)
    vacancies: int = Field(default=1, ge=1, le=5000)


# ── Placement Job & Internship Opportunity Management Schemas ─────────────────


class OpportunityCreatePayload(BaseModel):
    opportunity_type: Literal["job", "internship"] = "job"
    title: str = Field(..., min_length=2, max_length=180)
    company_id: str = Field(..., min_length=1, max_length=80)
    description: str = Field(default="", max_length=8000)
    job_category: str = Field(default="", max_length=120)
    skills_required: List[str] = Field(default_factory=list)
    soft_skills_required: List[str] = Field(default_factory=list)
    required_qualifications: str = Field(default="", max_length=500)
    eligible_departments: List[str] = Field(default_factory=list)
    min_cgpa: Optional[float] = Field(default=None, ge=0.0, le=10.0)
    max_backlogs: Optional[int] = Field(default=None, ge=0, le=50)
    graduation_year: str = Field(default="", max_length=20)
    location: str = Field(default="", max_length=180)
    work_mode: Literal["Remote", "Hybrid", "On-site"] = "On-site"
    employment_type: Literal["Full-Time", "Part-Time", "Contract", "Internship"] = "Full-Time"
    salary: str = Field(default="", max_length=120)
    application_deadline: str = Field(default="", max_length=40)
    vacancies: int = Field(default=1, ge=1, le=5000)
    selection_process: str = Field(default="", max_length=1000)
    additional_requirements: str = Field(default="", max_length=2000)
    # Internship-specific fields
    duration: str = Field(default="", max_length=80)
    stipend: str = Field(default="", max_length=120)
    start_date: str = Field(default="", max_length=40)
    ppo_possible: bool = False
    opportunity_status: OpportunityStatusLiteral = "Draft"


class OpportunityUpdatePayload(BaseModel):
    opportunity_type: Optional[Literal["job", "internship"]] = None
    title: Optional[str] = Field(default=None, min_length=2, max_length=180)
    company_id: Optional[str] = Field(default=None, min_length=1, max_length=80)
    description: Optional[str] = Field(default=None, max_length=8000)
    job_category: Optional[str] = Field(default=None, max_length=120)
    skills_required: Optional[List[str]] = None
    soft_skills_required: Optional[List[str]] = None
    required_qualifications: Optional[str] = Field(default=None, max_length=500)
    eligible_departments: Optional[List[str]] = None
    min_cgpa: Optional[float] = Field(default=None, ge=0.0, le=10.0)
    max_backlogs: Optional[int] = Field(default=None, ge=0, le=50)
    graduation_year: Optional[str] = Field(default=None, max_length=20)
    location: Optional[str] = Field(default=None, max_length=180)
    work_mode: Optional[Literal["Remote", "Hybrid", "On-site"]] = None
    employment_type: Optional[Literal["Full-Time", "Part-Time", "Contract", "Internship"]] = None
    salary: Optional[str] = Field(default=None, max_length=120)
    application_deadline: Optional[str] = Field(default=None, max_length=40)
    vacancies: Optional[int] = Field(default=None, ge=1, le=5000)
    selection_process: Optional[str] = Field(default=None, max_length=1000)
    additional_requirements: Optional[str] = Field(default=None, max_length=2000)
    duration: Optional[str] = Field(default=None, max_length=80)
    stipend: Optional[str] = Field(default=None, max_length=120)
    start_date: Optional[str] = Field(default=None, max_length=40)
    ppo_possible: Optional[bool] = None
    opportunity_status: Optional[OpportunityStatusLiteral] = None


class OpportunityStatusPayload(BaseModel):
    status: OpportunityStatusLiteral


class OpportunityApplicationUpdatePayload(BaseModel):
    status: OpportunityApplicationStatusLiteral
    reason: str = Field(default="", max_length=1000)


class OpportunityEligibilityStudentItem(BaseModel):
    student_id: str
    full_name: str
    usn: str = ""
    department: str = ""
    email: str = ""
    graduation_year: str = ""
    cgpa: Optional[float] = None
    backlogs: Optional[int] = None
    has_resume: bool = False
    latest_ats_score: Optional[int] = None
    eligibility_status: Literal["Eligible", "Needs Verification", "Ineligible"]
    reasons: List[str] = Field(default_factory=list)
    matched_skills: List[str] = Field(default_factory=list)
    missing_skills: List[str] = Field(default_factory=list)


class OpportunityApplicationItem(BaseModel):
    id: str
    student_id: str
    full_name: str
    usn: str = ""
    department: str = ""
    email: str = ""
    cgpa: Optional[float] = None
    resume_id: Optional[str] = None
    resume_title: str = ""
    resume_url: str = ""
    latest_ats_score: Optional[int] = None
    applied_at: str = ""
    eligibility_status: Literal["Eligible", "Needs Verification", "Ineligible"] = "Needs Verification"
    eligibility_reasons: List[str] = Field(default_factory=list)
    application_status: str = "Applied"
    rejection_reason: str = ""
    notes: str = ""
    ai_match_percentage: Optional[int] = None


class AIMatchCandidateItem(BaseModel):
    student_id: str
    full_name: str
    usn: str = ""
    department: str = ""
    cgpa: Optional[float] = None
    resume_title: str = ""
    match_percentage: int = 0
    matching_skills: List[str] = Field(default_factory=list)
    missing_skills: List[str] = Field(default_factory=list)
    relevant_experience: List[str] = Field(default_factory=list)
    eligibility_status: str = "Eligible"
    ai_summary: str = ""


class AIMatchRunResult(BaseModel):
    opportunity_id: str
    provider_used: str = ""
    analyzed_skills: List[str] = Field(default_factory=list)
    candidates: List[AIMatchCandidateItem] = Field(default_factory=list)
    generated_at: str = ""


class OpportunityOverviewAnalytics(BaseModel):
    total_opportunities: int = 0
    active_job_openings: int = 0
    active_internships: int = 0
    draft_opportunities: int = 0
    expired_opportunities: int = 0
    total_applications: int = 0
    shortlisted_students: int = 0
    selected_students: int = 0
    applications_per_opportunity: List[Dict[str, Any]] = Field(default_factory=list)
    dept_applications: List[Dict[str, Any]] = Field(default_factory=list)
    job_vs_internship: Dict[str, int] = Field(default_factory=dict)
    company_stats: List[Dict[str, Any]] = Field(default_factory=list)


class OpportunityDirectoryItem(BaseModel):
    id: str
    college_id: str
    opportunity_type: Literal["job", "internship"] = "job"
    title: str
    company_id: str = ""
    company_name: str = ""
    company_logo_url: str = ""
    description: str = ""
    job_category: str = ""
    skills_required: List[str] = Field(default_factory=list)
    soft_skills_required: List[str] = Field(default_factory=list)
    required_qualifications: str = ""
    eligible_departments: List[str] = Field(default_factory=list)
    min_cgpa: Optional[float] = None
    max_backlogs: Optional[int] = None
    graduation_year: str = ""
    location: str = ""
    work_mode: str = "On-site"
    employment_type: str = "Full-Time"
    salary: str = ""
    application_deadline: str = ""
    vacancies: int = 1
    selection_process: str = ""
    additional_requirements: str = ""
    duration: str = ""
    stipend: str = ""
    start_date: str = ""
    ppo_possible: bool = False
    opportunity_status: str = "Draft"
    is_active: bool = False
    eligible_count: int = 0
    needs_verification_count: int = 0
    ineligible_count: int = 0
    applications_count: int = 0
    shortlisted_count: int = 0
    selected_count: int = 0
    posted_at: str = ""
    created_at: str = ""
    updated_at: str = ""


class OpportunityDirectoryResponse(BaseModel):
    items: List[OpportunityDirectoryItem] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 12
    total_pages: int = 1
    analytics: OpportunityOverviewAnalytics = Field(default_factory=OpportunityOverviewAnalytics)
    companies: List[Dict[str, str]] = Field(default_factory=list)
    departments: List[str] = Field(default_factory=list)


class OpportunityCompleteDetailResponse(OpportunityDirectoryItem):
    eligibility_students: List[OpportunityEligibilityStudentItem] = Field(default_factory=list)
    applications: List[OpportunityApplicationItem] = Field(default_factory=list)
    ai_match_result: Optional[AIMatchRunResult] = None
