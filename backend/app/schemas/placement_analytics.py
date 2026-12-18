"""
app/schemas/placement_analytics.py
------------------------------------
Pydantic v2 response schemas for the Placement Analytics Module
(`/placement/analytics` and `/api/placement/analytics`).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class AnalyticsFilterOptions(BaseModel):
    academic_years: List[str] = Field(default_factory=list)
    departments: List[str] = Field(default_factory=list)
    graduation_years: List[str] = Field(default_factory=list)
    companies: List[Dict[str, str]] = Field(default_factory=list)
    job_types: List[str] = Field(default_factory=lambda: ["Full-Time", "Internship"])
    placement_statuses: List[str] = Field(default_factory=list)


class AnalyticsAppliedFilters(BaseModel):
    academic_year: str = "all"
    department: str = "all"
    graduation_year: str = "all"
    company_id: str = "all"
    job_type: str = "all"
    placement_status: str = "all"
    min_package: Optional[float] = None
    max_package: Optional[float] = None
    search: str = ""


class AnalyticsOverviewResponse(BaseModel):
    college_id: str
    college_name: str
    current_academic_year: str
    generated_at: str
    applied_filters: AnalyticsAppliedFilters
    available_filters: AnalyticsFilterOptions

    # 12 core KPI summary cards
    total_registered_students: int = 0
    eligible_students: int = 0
    placed_students: int = 0
    students_not_yet_placed: int = 0
    unplaced_total_students: int = 0
    placement_percentage: float = 0.0
    total_companies_visited: int = 0
    total_job_offers: int = 0
    total_internship_offers: int = 0
    total_offers: int = 0
    students_in_process: int = 0
    highest_package_lpa: Optional[float] = None
    average_package_lpa: Optional[float] = None
    median_package_lpa: Optional[float] = None
    minimum_package_lpa: Optional[float] = None
    packages_disclosed_count: int = 0
    packages_missing_count: int = 0


class PlacementSplitItem(BaseModel):
    name: str
    value: int
    percentage: float = 0.0


class DepartmentAnalyticsRow(BaseModel):
    department: str
    total_students: int = 0
    eligible_students: int = 0
    placed_students: int = 0
    unplaced_students: int = 0
    not_yet_placed_eligible: int = 0
    placement_percentage: float = 0.0
    total_offers: int = 0
    job_offers: int = 0
    internship_offers: int = 0
    average_package_lpa: Optional[float] = None
    highest_package_lpa: Optional[float] = None
    median_package_lpa: Optional[float] = None
    minimum_package_lpa: Optional[float] = None


class YearPlacementStatItem(BaseModel):
    academic_year: str
    total_students: int = 0
    eligible_students: int = 0
    placed_students: int = 0
    unplaced_students: int = 0
    total_offers: int = 0
    job_offers: int = 0
    internship_offers: int = 0
    companies_visited: int = 0
    placement_percentage: float = 0.0
    average_package_lpa: Optional[float] = None
    highest_package_lpa: Optional[float] = None


class PlacementStatisticsResponse(BaseModel):
    college_name: str
    generated_at: str
    applied_filters: AnalyticsAppliedFilters
    total_vs_placed: List[PlacementSplitItem] = Field(default_factory=list)
    placed_vs_unplaced: List[PlacementSplitItem] = Field(default_factory=list)
    year_wise_placement: List[YearPlacementStatItem] = Field(default_factory=list)
    department_performance: List[DepartmentAnalyticsRow] = Field(default_factory=list)


class DepartmentStatisticsResponse(BaseModel):
    college_name: str
    generated_at: str
    applied_filters: AnalyticsAppliedFilters
    departments: List[DepartmentAnalyticsRow] = Field(default_factory=list)


class SalaryDistributionBucket(BaseModel):
    range_label: str
    offers_count: int = 0
    students_count: int = 0


class DepartmentSalaryComparisonItem(BaseModel):
    department: str
    offers_with_package: int = 0
    average_package_lpa: Optional[float] = None
    highest_package_lpa: Optional[float] = None
    median_package_lpa: Optional[float] = None
    minimum_package_lpa: Optional[float] = None


class CompanySalarySummaryItem(BaseModel):
    company_name: str
    offers_count: int = 0
    average_package_lpa: Optional[float] = None
    highest_package_lpa: Optional[float] = None
    minimum_package_lpa: Optional[float] = None


class SalaryStatisticsResponse(BaseModel):
    college_name: str
    generated_at: str
    applied_filters: AnalyticsAppliedFilters
    highest_package_lpa: Optional[float] = None
    average_package_lpa: Optional[float] = None
    median_package_lpa: Optional[float] = None
    minimum_package_lpa: Optional[float] = None
    packages_disclosed_count: int = 0
    packages_missing_count: int = 0
    distribution: List[SalaryDistributionBucket] = Field(default_factory=list)
    department_comparison: List[DepartmentSalaryComparisonItem] = Field(default_factory=list)
    company_comparison: List[CompanySalarySummaryItem] = Field(default_factory=list)


class CompanyAnalyticsRow(BaseModel):
    company_id: str = ""
    company_name: str
    industry: str = "General"
    location: str = ""
    collaboration_status: str = "Prospect"
    recruitment_visits: int = 0
    students_registered: int = 0
    students_shortlisted: int = 0
    students_interviewed: int = 0
    students_selected: int = 0
    total_offers: int = 0
    job_offers: int = 0
    internship_offers: int = 0
    average_package_lpa: Optional[float] = None
    highest_package_lpa: Optional[float] = None


class CompanyStatisticsResponse(BaseModel):
    college_name: str
    generated_at: str
    applied_filters: AnalyticsAppliedFilters
    companies_visited: int = 0
    companies_offering_placements: int = 0
    companies: List[CompanyAnalyticsRow] = Field(default_factory=list)
    top_recruiting_companies: List[CompanyAnalyticsRow] = Field(default_factory=list)


class FunnelStageItem(BaseModel):
    stage: str
    students_count: int = 0
    records_count: int = 0
    percentage_of_applied: float = 0.0


class RecruitmentStatisticsResponse(BaseModel):
    college_name: str
    generated_at: str
    applied_filters: AnalyticsAppliedFilters
    students_applied: int = 0
    students_shortlisted: int = 0
    students_interviewed: int = 0
    students_selected: int = 0
    students_rejected: int = 0
    total_applications: int = 0
    selection_conversion_rate: float = 0.0
    funnel_stages: List[FunnelStageItem] = Field(default_factory=list)


class StudentAnalyticsItem(BaseModel):
    student_id: str
    full_name: str
    usn: str = ""
    department: str = "General"
    graduation_year: str = ""
    academic_year: str = ""
    cgpa: Optional[float] = None
    eligible: bool = False
    placement_status: str = "Registered"
    is_placed: bool = False
    offers_count: int = 0
    job_offers_count: int = 0
    internship_offers_count: int = 0
    highest_package_lpa: Optional[float] = None
    companies_offered: List[str] = Field(default_factory=list)
    job_roles: List[str] = Field(default_factory=list)
    drives_participated: int = 0
    interviews_attended: int = 0


class StudentStatisticsResponse(BaseModel):
    college_name: str
    generated_at: str
    applied_filters: AnalyticsAppliedFilters
    total_matching: int = 0
    page: int = 1
    page_size: int = 20
    total_pages: int = 1
    top_placed_students: List[StudentAnalyticsItem] = Field(default_factory=list)
    multiple_offer_students: List[StudentAnalyticsItem] = Field(default_factory=list)
    students_awaiting_placement: List[StudentAnalyticsItem] = Field(default_factory=list)
    students_in_process: List[StudentAnalyticsItem] = Field(default_factory=list)
    highest_package_students: List[StudentAnalyticsItem] = Field(default_factory=list)
    department_top_performers: List[Dict[str, Any]] = Field(default_factory=list)
    students: List[StudentAnalyticsItem] = Field(default_factory=list)


class MonthlyTrendPoint(BaseModel):
    month: str
    drives_count: int = 0
    interviews_count: int = 0
    registrations_count: int = 0
    offers_count: int = 0


class DepartmentImprovementPoint(BaseModel):
    department: str
    previous_year_pct: float = 0.0
    current_year_pct: float = 0.0
    percentage_point_delta: float = 0.0
    previous_placed: int = 0
    current_placed: int = 0


class InternshipVsFullTimePoint(BaseModel):
    academic_year: str
    full_time_offers: int = 0
    internship_offers: int = 0


class PlacementTrendsResponse(BaseModel):
    college_name: str
    generated_at: str
    applied_filters: AnalyticsAppliedFilters
    current_academic_year: str
    previous_academic_year: Optional[str] = None
    monthly_activities: List[MonthlyTrendPoint] = Field(default_factory=list)
    yearly_trends: List[YearPlacementStatItem] = Field(default_factory=list)
    department_improvements: List[DepartmentImprovementPoint] = Field(default_factory=list)
    company_participation_trends: List[Dict[str, Any]] = Field(default_factory=list)
    internship_vs_fulltime_trends: List[InternshipVsFullTimePoint] = Field(default_factory=list)


class YearComparisonResponse(BaseModel):
    college_name: str
    generated_at: str
    year_a: str
    year_b: str
    metrics_a: YearPlacementStatItem
    metrics_b: YearPlacementStatItem
    placement_percentage_growth: float = 0.0
    placed_students_delta: int = 0
    total_offers_delta: int = 0
    companies_visited_delta: int = 0
    average_package_delta: Optional[float] = None
    department_comparison: List[DepartmentImprovementPoint] = Field(default_factory=list)


class AnalyticsReportPreviewResponse(BaseModel):
    report_type: str
    report_title: str
    college_name: str
    academic_year_label: str
    generated_at: str
    summary_metrics: Dict[str, Any] = Field(default_factory=dict)
    columns: List[str] = Field(default_factory=list)
    rows: List[List[Any]] = Field(default_factory=list)
    total_rows: int = 0
