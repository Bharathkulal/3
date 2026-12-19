"""
app/schemas/admin_intelligence.py
---------------------------------
Pydantic v2 schemas for Stage 3 Admin Intelligence modules:
  6. AI Management (`/admin/ai`)
  7. Reports & Analytics (`/admin/analytics`)
"""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


# ── MODULE 6: AI MANAGEMENT ──────────────────────────────────────────────────

class AIManagementOverviewResponse(BaseModel):
    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    success_rate_pct: Optional[float] = None
    fallback_count: int = 0
    avg_latency_ms: Optional[float] = None
    current_provider: Optional[str] = None
    configured_providers_count: int = 0
    enabled_providers_count: int = 0
    data_source: str = "ai_request_logs"
    last_request_at: Optional[str] = None


class AIProviderDetailItem(BaseModel):
    id: Literal["gemini", "groq", "openrouter"]
    name: str
    model: str
    priority: int
    configured: bool
    enabled: bool = True
    requests: int = 0
    successes: int = 0
    failures: int = 0
    fallbacks: int = 0
    avg_latency_ms: Optional[float] = None
    health_status: Literal["operational", "degraded", "unavailable", "unknown"] = "unknown"


class AIGatewayConfigPayload(BaseModel):
    provider_order: Optional[List[Literal["gemini", "groq", "openrouter"]]] = None
    enabled_providers: Optional[Dict[str, bool]] = None
    timeout_seconds: Optional[float] = Field(None, ge=5.0, le=120.0)
    rate_limit_per_min: Optional[int] = Field(None, ge=5, le=300)


class AIGatewayConfigResponse(BaseModel):
    provider_order: List[str]
    enabled_providers: Dict[str, bool]
    timeout_seconds: float
    rate_limit_per_min: int
    updated_at: Optional[str] = None


class AIProviderProbeResponse(BaseModel):
    provider: str
    model: Optional[str] = None
    ok: bool
    latency_ms: Optional[int] = None
    message: str


class AIRequestLogItem(BaseModel):
    id: str
    provider: Optional[str] = None
    model: Optional[str] = None
    status: str
    latency_ms: Optional[int] = None
    fallback_used: bool = False
    attempt_count: int = 1
    attempts_chain: List[str] = Field(default_factory=list)
    error_reason: Optional[str] = None
    is_health_probe: bool = False
    created_at: str = ""


class AIRequestLogsResponse(BaseModel):
    items: List[AIRequestLogItem] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 15
    total_pages: int = 1


class AIAnalyticsPoint(BaseModel):
    label: str
    total: int = 0
    succeeded: int = 0
    failed: int = 0
    fallbacks: int = 0


class AIProviderDistributionItem(BaseModel):
    name: str
    requests: int = 0
    successes: int = 0
    failures: int = 0
    avg_latency_ms: Optional[float] = None


class AIAnalyticsResponse(BaseModel):
    range: str
    series: List[AIAnalyticsPoint] = Field(default_factory=list)
    by_provider: List[AIProviderDistributionItem] = Field(default_factory=list)


# ── MODULE 7: REPORTS & ANALYTICS ────────────────────────────────────────────

class AdminAnalyticsOverviewResponse(BaseModel):
    range: str
    total_users: int = 0
    total_students: int = 0
    total_resumes: int = 0
    total_applications: int = 0
    total_placement_offers: int = 0
    placement_conversion_pct: Optional[float] = None
    resume_completion_pct: Optional[float] = None
    avg_ats_score: Optional[float] = None
    ai_success_rate_pct: Optional[float] = None


class AdminPlatformTrendPoint(BaseModel):
    period: str
    label: str
    users: int = 0
    resumes: int = 0
    applications: int = 0
    drives: int = 0
    ai_requests: int = 0


class AdminAnalyticsTrendsResponse(BaseModel):
    range: str
    series: List[AdminPlatformTrendPoint] = Field(default_factory=list)


class DepartmentMetricItem(BaseModel):
    department: str
    students: int = 0
    resumes: int = 0
    applications: int = 0
    offers: int = 0
    avg_ats_score: Optional[float] = None


class AdminDepartmentAnalyticsResponse(BaseModel):
    items: List[DepartmentMetricItem] = Field(default_factory=list)


class FunnelStageMetric(BaseModel):
    stage: str
    count: int = 0
    pct_of_students: Optional[float] = None


class AdminFunnelResponse(BaseModel):
    stages: List[FunnelStageMetric] = Field(default_factory=list)


ReportTypeLiteral = Literal["users", "resumes", "applications", "placements", "ai_usage"]


class AdminReportPreviewResponse(BaseModel):
    report_type: ReportTypeLiteral
    title: str
    columns: List[str] = Field(default_factory=list)
    rows: List[List[Any]] = Field(default_factory=list)
    total_rows: int = 0
    generated_at: str
