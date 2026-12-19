"""
app/schemas/admin.py
--------------------
Pydantic response schemas for Stage 1 Admin Portal & Dashboard endpoints.
All fields reflect real MongoDB aggregations and live service probes.
Growth percentages are `Optional[float]` so missing historical data is never fabricated.
"""
from __future__ import annotations

from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class KPICardMetric(BaseModel):
    key: str
    label: str
    value: int
    previous_value: int = 0
    growth_pct: Optional[float] = None
    comparison_label: str = "vs previous 30 days"
    data_source: str = ""


class AdminOverviewResponse(BaseModel):
    total_students: KPICardMetric
    total_users: KPICardMetric
    total_resumes: KPICardMetric
    total_applications: KPICardMetric
    total_placement_drives: KPICardMetric
    total_ai_requests: KPICardMetric
    generated_at: str


class UserGrowthPoint(BaseModel):
    period: str
    label: str
    total_registrations: int
    student_registrations: int
    cumulative_users: int
    cumulative_students: int


class RoleBreakdownItem(BaseModel):
    role: str
    count: int


class AdminUserStatsResponse(BaseModel):
    range: str
    total_users: int
    total_students: int
    total_placement_officers: int
    total_admins: int
    active_users: int
    inactive_users: int
    series: List[UserGrowthPoint] = Field(default_factory=list)
    by_role: List[RoleBreakdownItem] = Field(default_factory=list)


class ResumeTrendPoint(BaseModel):
    period: str
    label: str
    uploaded: int
    processed: int
    generated: int
    failed: int


class AdminResumeStatsResponse(BaseModel):
    range: str
    total_resumes: int
    uploaded_resumes: int
    processed_resumes: int
    generated_resumes: int
    generated_documents_count: int
    created_resumes_count: int
    failed_resumes: int
    pending_resumes: int
    series: List[ResumeTrendPoint] = Field(default_factory=list)


class ApplicationStatusItem(BaseModel):
    status: str
    count: int


class ApplicationTrendPoint(BaseModel):
    period: str
    label: str
    total: int
    shortlisted: int
    selected: int
    rejected: int


class AdminApplicationStatsResponse(BaseModel):
    range: str
    total_applications: int
    applied: int
    shortlisted: int
    interview_scheduled: int
    selected: int
    rejected: int
    other: int
    by_status: List[ApplicationStatusItem] = Field(default_factory=list)
    series: List[ApplicationTrendPoint] = Field(default_factory=list)


class PlatformActivityPoint(BaseModel):
    period: str
    label: str
    active_users: int
    events_count: int


class AdminPlatformActivityResponse(BaseModel):
    range: str
    daily_active_users: int
    monthly_active_users: int
    total_activity_events: int
    sources: List[str] = Field(default_factory=list)
    daily_series: List[PlatformActivityPoint] = Field(default_factory=list)
    monthly_series: List[PlatformActivityPoint] = Field(default_factory=list)


class AdminRecentUserItem(BaseModel):
    id: str
    full_name: str
    email: str
    username: Optional[str] = None
    role: str
    department: str = ""
    college_name: str = ""
    is_active: bool = True
    created_at: str = ""


class AdminRecentUsersResponse(BaseModel):
    items: List[AdminRecentUserItem] = Field(default_factory=list)
    total: int
    page: int
    page_size: int
    total_pages: int


class AdminActivityItem(BaseModel):
    id: str
    type: str
    title: str
    description: str
    user: str = ""
    timestamp: str


class AdminRecentActivitiesResponse(BaseModel):
    items: List[AdminActivityItem] = Field(default_factory=list)
    total: int


ServiceHealthStatus = Literal["operational", "degraded", "unavailable", "unknown"]


class ServiceHealthItem(BaseModel):
    key: str
    name: str
    status: ServiceHealthStatus
    message: str
    latency_ms: Optional[float] = None
    meta: Dict[str, str] = Field(default_factory=dict)
    checked_at: str


class AdminSystemHealthResponse(BaseModel):
    overall_status: ServiceHealthStatus
    services: List[ServiceHealthItem] = Field(default_factory=list)
    checked_at: str


class AIProviderStatItem(BaseModel):
    id: str
    name: str
    model: str
    priority: int
    configured: bool
    requests: int = 0
    successes: int = 0
    failures: int = 0
    fallbacks: int = 0
    avg_latency_ms: Optional[float] = None


class AdminAIStatsResponse(BaseModel):
    total_requests: int
    successful_requests: int
    failed_requests: int
    fallback_count: int
    current_provider: Optional[str] = None
    data_source: str = "ai_request_logs"
    last_request_at: Optional[str] = None
    providers: List[AIProviderStatItem] = Field(default_factory=list)
