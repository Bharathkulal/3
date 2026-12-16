"""
app/schemas/jobs.py
-------------------
Phase 6 schemas for AI-Powered Job & Internship Matching:
  - Career Preferences
  - Verified Resume Intelligence
  - Normalized Job Listing
  - 5-Category Transparent Job Match Score & Explanations
  - Real Provider Source Status & Sync Responses
"""
from __future__ import annotations

from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field


# ── Career Preferences ────────────────────────────────────────────────────────

DEFAULT_MATCH_WEIGHTS: Dict[str, int] = {
    "technical_skills": 35,
    "education": 15,
    "experience_projects": 20,
    "career_preferences": 15,
    "experience_level": 15,
}

CAREER_ROLE_SUGGESTIONS: List[str] = [
    "AI Engineer",
    "Machine Learning Engineer",
    "Data Scientist",
    "Data Analyst",
    "Python Developer",
    "Backend Developer",
    "Frontend Developer",
    "Full-Stack Developer",
    "Software Engineer",
    "Cloud Engineer",
    "DevOps Engineer",
]

LOCATION_SUGGESTIONS: List[str] = [
    "India",
    "Karnataka",
    "Bengaluru",
    "Mangaluru",
    "Udupi",
    "Remote",
    "International opportunities",
    "Germany",
]


class CareerPreferencesPayload(BaseModel):
    career_interests: List[str] = Field(default_factory=list)
    preferred_locations: List[str] = Field(default_factory=list)
    employment_types: List[str] = Field(default_factory=list)  # Internship | Full-time | Part-time
    work_modes: List[str] = Field(default_factory=list)        # Remote | Hybrid | On-site
    preferred_work_mode: str = "Any"
    experience_level: str = ""                                 # Fresher | Entry-level | Student | Experienced
    expected_salary_or_stipend: str = ""
    preferred_industries: List[str] = Field(default_factory=list)
    company_size: str = ""                                     # Any | Startup | Mid-size | Enterprise
    willing_to_relocate: Optional[bool] = None
    preferred_technologies: List[str] = Field(default_factory=list)
    career_goals: str = ""


class CareerPreferencesResponse(CareerPreferencesPayload):
    user_id: str
    updated_at: str = ""


# ── Resume Intelligence Engine Output ─────────────────────────────────────────

class CategorizedResumeSkills(BaseModel):
    languages: List[str] = Field(default_factory=list)
    frameworks_libraries: List[str] = Field(default_factory=list)
    databases: List[str] = Field(default_factory=list)
    ai_ml: List[str] = Field(default_factory=list)
    cloud: List[str] = Field(default_factory=list)
    developer_tools: List[str] = Field(default_factory=list)
    soft_skills: List[str] = Field(default_factory=list)
    all_verified_skills: List[str] = Field(default_factory=list)


class ResumeEducationSignal(BaseModel):
    institution: str = ""
    degree: str = ""
    specialization: str = ""
    graduation_year: str = ""
    gpa: str = ""


class ResumeProjectSignal(BaseModel):
    name: str = ""
    role: str = ""
    tech_stack: List[str] = Field(default_factory=list)
    summary: str = ""


class ResumeExperienceSignal(BaseModel):
    company: str = ""
    role: str = ""
    is_internship: bool = False
    duration_text: str = ""
    summary: str = ""


class ResumeIntelligenceOut(BaseModel):
    resume_id: Optional[str] = None
    resume_title: str = ""
    is_approved_resume: bool = False
    candidate_level: str = "Student / Fresher"  # Student / Fresher | Entry-level | Mid-level | Senior
    estimated_experience_years: float = 0.0
    skills: CategorizedResumeSkills = Field(default_factory=CategorizedResumeSkills)
    education: List[ResumeEducationSignal] = Field(default_factory=list)
    experience: List[ResumeExperienceSignal] = Field(default_factory=list)
    internships_count: int = 0
    projects: List[ResumeProjectSignal] = Field(default_factory=list)
    achievements: List[str] = Field(default_factory=list)
    verified_domains: List[str] = Field(default_factory=list)
    inferred_interests: List[str] = Field(default_factory=list)  # Strictly separated from verified qualifications
    notice: str = ""


# ── Job Match Scoring & Explanation ───────────────────────────────────────────

class MatchScoreCategoryDetail(BaseModel):
    key: str
    label: str
    score: int
    max_score: int
    reason: str = ""


class MatchExplanationOut(BaseModel):
    why_matches: List[str] = Field(default_factory=list)
    missing_requirements: List[str] = Field(default_factory=list)
    recommendations: List[str] = Field(default_factory=list)
    relevant_projects: List[str] = Field(default_factory=list)
    relevant_experience: List[str] = Field(default_factory=list)
    education_compatibility: str = ""
    experience_compatibility: str = ""
    preference_compatibility: str = ""
    disclaimer: str = (
        "Match score is a transparent compatibility estimate computed from your verified resume "
        "and listing details—not a guarantee of shortlisting, interview, or selection."
    )


class AIJobDeepAnalysisResponse(BaseModel):
    job_id: str
    provider_used: str = ""
    semantic_fit_summary: str = ""
    aligned_project_highlights: List[str] = Field(default_factory=list)
    verified_gaps_to_address: List[str] = Field(default_factory=list)
    application_tips: List[str] = Field(default_factory=list)
    disclaimer: str = (
        "AI insights are grounded strictly in your verified resume data and do not add unverified skills."
    )


# ── Normalized Job Output & Provider Status ───────────────────────────────────

class JobOut(BaseModel):
    id: str
    title: str
    company_name: str
    company_logo: Optional[str] = None
    location: str
    job_type: str  # "Full-Time" | "Internship" | "Part-Time" | "Contract"
    work_mode: str  # "Remote" | "Hybrid" | "On-site"
    salary: str = ""  # empty or "Not disclosed" preserved cleanly for callers
    salary_display: str = "Not disclosed"
    currency: Optional[str] = None
    min_salary_numeric: Optional[float] = None
    max_salary_numeric: Optional[float] = None
    description: str = ""
    skills_required: List[str] = Field(default_factory=list)
    preferred_skills: List[str] = Field(default_factory=list)
    experience_requirements: str = "Not disclosed"
    experience_level: str = "Not disclosed"
    fresher_friendly: bool = False
    education_requirements: str = "Not disclosed"
    external_url: str = ""
    original_listing_url: str = ""
    source: str = "mongodb"
    sources: List[str] = Field(default_factory=list)
    posted_at: str = ""
    expiry_date: Optional[str] = None
    last_verified_at: str = ""
    listing_status: str = "active"
    match_percentage: Optional[int] = None
    matched_skills: List[str] = Field(default_factory=list)
    missing_skills: List[str] = Field(default_factory=list)
    score_breakdown: List[MatchScoreCategoryDetail] = Field(default_factory=list)
    match_explanation: Optional[MatchExplanationOut] = None
    is_saved: bool = False
    is_applied: bool = False
    application_status: Optional[str] = None
    application_notes: Optional[str] = None


class JobProviderStatus(BaseModel):
    provider: str
    label: str
    requires_credentials: bool
    configured: bool
    status: Literal["available", "unconfigured", "error"]
    message: str
    required_env_vars: List[str] = Field(default_factory=list)
    fetched_count: int = 0


class JobSyncResponse(BaseModel):
    fetched_count: int
    deduped_count: int = 0
    upserted_count: int
    sources_succeeded: List[str]
    sources_failed: List[str]
    sources_status: List[JobProviderStatus] = Field(default_factory=list)


ApplicationPipelineOrLegacyStatus = Literal[
    "Interested",
    "Applied",
    "Under Review",
    "Shortlisted",
    "Assessment",
    "Interview Scheduled",
    "Selected",
    "Rejected",
    "Withdrawn",
    "Interviewing",
    "Offer",
]


class ApplyRequest(BaseModel):
    resume_id: Optional[str] = None
    notes: str = ""
    status: ApplicationPipelineOrLegacyStatus = "Applied"


class UpdateApplicationRequest(BaseModel):
    status: ApplicationPipelineOrLegacyStatus
    notes: str = ""
