"""
app/schemas/placement_interviews.py
-------------------------------------
Pydantic v2 schemas for the Interview Management Module
(`/placement/interviews` and `/api/placement/interviews`).
"""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


INTERVIEW_TYPES = [
    "Technical Interview",
    "HR Interview",
    "Aptitude Interview",
    "Coding Interview",
    "Group Discussion",
    "Personal Interview",
    "Final Interview",
]

INTERVIEW_STATUS_VALUES = [
    "Draft",
    "Scheduled",
    "Ongoing",
    "Completed",
    "Rescheduled",
    "Cancelled",
]
InterviewStatusLiteral = Literal[
    "Draft",
    "Scheduled",
    "Ongoing",
    "Completed",
    "Rescheduled",
    "Cancelled",
]

ATTENDANCE_STATUS_VALUES = [
    "Pending",
    "Present",
    "Absent",
    "Late",
    "Excused",
    "Rescheduled",
]
AttendanceStatusLiteral = Literal[
    "Pending",
    "Present",
    "Absent",
    "Late",
    "Excused",
    "Rescheduled",
]

EVALUATION_RECOMMENDATIONS = [
    "Strongly Recommended",
    "Recommended",
    "Hold",
    "Not Recommended",
]
EvaluationRecommendationLiteral = Literal[
    "Strongly Recommended",
    "Recommended",
    "Hold",
    "Not Recommended",
]

INTERVIEW_RESULT_VALUES = [
    "Pending Evaluation",
    "Next Round",
    "On Hold",
    "Selected",
    "Rejected",
]
InterviewResultLiteral = Literal[
    "Pending Evaluation",
    "Next Round",
    "On Hold",
    "Selected",
    "Rejected",
]


class InterviewPanelMemberPayload(BaseModel):
    id: Optional[str] = None
    name: str = Field(..., min_length=1, max_length=160)
    designation: str = ""
    company: str = ""
    email: str = ""
    phone: str = ""


class InterviewPanelMemberItem(BaseModel):
    id: str
    name: str
    designation: str = ""
    company: str = ""
    email: str = ""
    phone: str = ""
    added_at: str = ""


class InterviewCreatePayload(BaseModel):
    company_id: Optional[str] = None
    company_name: str = Field(..., min_length=1, max_length=200)
    drive_id: Optional[str] = None
    drive_title: str = ""
    round_id: Optional[str] = None
    interview_title: str = Field(..., min_length=1, max_length=220)
    interview_description: str = ""
    interview_type: str = "Technical Interview"
    interview_round: str = "Technical Interview"
    job_role: str = Field(..., min_length=1, max_length=180)

    interview_date: str = Field(..., min_length=8, max_length=20)  # YYYY-MM-DD
    start_time: str = Field(..., min_length=4, max_length=16)  # HH:MM (24h or 12h)
    end_time: str = Field(..., min_length=4, max_length=16)
    interview_mode: Literal["Online", "Offline"] = "Online"
    interview_venue: str = ""
    meeting_link: str = ""
    instructions: str = ""

    student_ids: List[str] = Field(default_factory=list)
    panel_members: List[InterviewPanelMemberPayload] = Field(default_factory=list)

    save_as_draft: bool = False
    send_notifications: bool = True
    academic_year: str = ""


class InterviewUpdatePayload(BaseModel):
    company_id: Optional[str] = None
    company_name: Optional[str] = None
    drive_id: Optional[str] = None
    drive_title: Optional[str] = None
    round_id: Optional[str] = None
    interview_title: Optional[str] = None
    interview_description: Optional[str] = None
    interview_type: Optional[str] = None
    interview_round: Optional[str] = None
    job_role: Optional[str] = None

    interview_date: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    interview_mode: Optional[Literal["Online", "Offline"]] = None
    interview_venue: Optional[str] = None
    meeting_link: Optional[str] = None
    instructions: Optional[str] = None
    notify_students: bool = True


class InterviewStatusPayload(BaseModel):
    status: InterviewStatusLiteral
    reason: str = ""
    manual_override: bool = True


class InterviewReschedulePayload(BaseModel):
    interview_date: str = Field(..., min_length=8, max_length=20)
    start_time: str = Field(..., min_length=4, max_length=16)
    end_time: str = Field(..., min_length=4, max_length=16)
    interview_venue: Optional[str] = None
    meeting_link: Optional[str] = None
    reason: str = ""
    notify_students: bool = True


class InterviewParticipantsAddPayload(BaseModel):
    student_ids: List[str] = Field(..., min_length=1)
    notify_students: bool = True


class InterviewParticipantUpdatePayload(BaseModel):
    attendance_status: Optional[AttendanceStatusLiteral] = None
    attendance_remarks: Optional[str] = None
    result_status: Optional[InterviewResultLiteral] = None
    result_remarks: Optional[str] = None


class InterviewAttendanceSinglePayload(BaseModel):
    student_id: str
    attendance_status: AttendanceStatusLiteral
    remarks: str = ""


class InterviewAttendanceBulkPayload(BaseModel):
    student_ids: List[str] = Field(..., min_length=1)
    attendance_status: AttendanceStatusLiteral
    remarks: str = ""


class InterviewEvaluationCreatePayload(BaseModel):
    student_id: str
    interviewer_id: Optional[str] = None
    interviewer_name: str = Field(..., min_length=1, max_length=160)
    interviewer_email: str = ""
    technical_knowledge: int = Field(..., ge=1, le=5)
    communication_skills: int = Field(..., ge=1, le=5)
    problem_solving_skills: int = Field(..., ge=1, le=5)
    programming_skills: int = Field(..., ge=1, le=5)
    confidence: int = Field(..., ge=1, le=5)
    subject_knowledge: int = Field(..., ge=1, le=5)
    overall_performance: int = Field(..., ge=1, le=5)
    strengths: str = ""
    weaknesses: str = ""
    improvement_suggestions: str = ""
    interviewer_comments: str = ""
    additional_remarks: str = ""
    final_recommendation: EvaluationRecommendationLiteral = "Recommended"


class InterviewEvaluationUpdatePayload(BaseModel):
    technical_knowledge: Optional[int] = Field(default=None, ge=1, le=5)
    communication_skills: Optional[int] = Field(default=None, ge=1, le=5)
    problem_solving_skills: Optional[int] = Field(default=None, ge=1, le=5)
    programming_skills: Optional[int] = Field(default=None, ge=1, le=5)
    confidence: Optional[int] = Field(default=None, ge=1, le=5)
    subject_knowledge: Optional[int] = Field(default=None, ge=1, le=5)
    overall_performance: Optional[int] = Field(default=None, ge=1, le=5)
    strengths: Optional[str] = None
    weaknesses: Optional[str] = None
    improvement_suggestions: Optional[str] = None
    interviewer_comments: Optional[str] = None
    additional_remarks: Optional[str] = None
    final_recommendation: Optional[EvaluationRecommendationLiteral] = None


class InterviewEvaluationItem(BaseModel):
    id: str
    interview_id: str
    student_id: str
    student_name: str = ""
    interviewer_id: str = ""
    interviewer_name: str
    interviewer_email: str = ""
    technical_knowledge: int
    communication_skills: int
    problem_solving_skills: int
    programming_skills: int
    confidence: int
    subject_knowledge: int
    overall_performance: int
    average_score: float
    strengths: str = ""
    weaknesses: str = ""
    improvement_suggestions: str = ""
    interviewer_comments: str = ""
    additional_remarks: str = ""
    final_recommendation: str = "Recommended"
    created_at: str = ""
    updated_at: str = ""


class InterviewResultEntryPayload(BaseModel):
    student_id: str
    result_status: InterviewResultLiteral
    remarks: str = ""


class InterviewResultsBatchPayload(BaseModel):
    entries: List[InterviewResultEntryPayload] = Field(default_factory=list)


class InterviewSingleResultPayload(BaseModel):
    result_status: InterviewResultLiteral
    remarks: str = ""


class InterviewResultsPublishPayload(BaseModel):
    publish_feedback_to_students: bool = False
    notify_students: bool = True


class InterviewParticipantItem(BaseModel):
    id: str
    interview_id: str
    student_id: str
    full_name: str
    usn: str = ""
    department: str = ""
    email: str = ""
    phone: str = ""
    cgpa: Optional[float] = None
    eligibility_status: str = ""
    resume_id: Optional[str] = None
    resume_title: str = ""
    resume_url: str = ""
    attendance_status: str = "Pending"
    attendance_remarks: str = ""
    attendance_updated_at: str = ""
    evaluations_count: int = 0
    average_score: Optional[float] = None
    final_recommendation: str = ""
    result_status: str = "Pending Evaluation"
    result_remarks: str = ""
    assigned_at: str = ""
    updated_at: str = ""


class InterviewActivityItem(BaseModel):
    id: str
    action: str
    actor: str = "Placement Officer"
    detail: str = ""
    timestamp: str = ""


class InterviewDirectoryItem(BaseModel):
    id: str
    college_id: str
    academic_year: str = ""
    company_id: str = ""
    company_name: str
    company_logo: str = ""
    drive_id: str = ""
    drive_title: str = ""
    round_id: str = ""
    interview_title: str
    interview_description: str = ""
    interview_type: str = "Technical Interview"
    interview_round: str = "Technical Interview"
    job_role: str
    interview_date: str
    start_time: str
    end_time: str
    interview_mode: str = "Online"
    interview_venue: str = ""
    meeting_link: str = ""
    instructions: str = ""
    status: str = "Scheduled"
    is_published: bool = True
    results_published: bool = False
    feedback_published_to_students: bool = False
    students_count: int = 0
    present_count: int = 0
    attendance_percentage: float = 0.0
    evaluated_count: int = 0
    pending_evaluations_count: int = 0
    selected_count: int = 0
    next_round_count: int = 0
    panel_count: int = 0
    created_at: str = ""
    updated_at: str = ""


class InterviewAnalyticsOverviewResponse(BaseModel):
    total_interviews: int = 0
    todays_interviews: int = 0
    upcoming_interviews: int = 0
    ongoing_interviews: int = 0
    completed_interviews: int = 0
    rescheduled_interviews: int = 0
    cancelled_interviews: int = 0
    draft_interviews: int = 0
    pending_evaluations: int = 0
    selected_students: int = 0
    todays_schedule: List[InterviewDirectoryItem] = Field(default_factory=list)
    upcoming_schedule: List[InterviewDirectoryItem] = Field(default_factory=list)
    recently_completed: List[InterviewDirectoryItem] = Field(default_factory=list)
    status_distribution: List[Dict[str, Any]] = Field(default_factory=list)
    company_wise_stats: List[Dict[str, Any]] = Field(default_factory=list)
    recent_activities: List[InterviewActivityItem] = Field(default_factory=list)


class InterviewListResponse(BaseModel):
    total: int = 0
    page: int = 1
    page_size: int = 12
    total_pages: int = 1
    items: List[InterviewDirectoryItem] = Field(default_factory=list)
    analytics: InterviewAnalyticsOverviewResponse
    companies: List[Dict[str, Any]] = Field(default_factory=list)
    drives: List[Dict[str, Any]] = Field(default_factory=list)
    existing_interviewers: List[InterviewPanelMemberItem] = Field(default_factory=list)


class InterviewCompleteDetailResponse(InterviewDirectoryItem):
    panel_members: List[InterviewPanelMemberItem] = Field(default_factory=list)
    participants: List[InterviewParticipantItem] = Field(default_factory=list)
    evaluations: List[InterviewEvaluationItem] = Field(default_factory=list)
    attendance_history: List[Dict[str, Any]] = Field(default_factory=list)
    activity_history: List[InterviewActivityItem] = Field(default_factory=list)
    candidate_pool: List[Dict[str, Any]] = Field(default_factory=list)
