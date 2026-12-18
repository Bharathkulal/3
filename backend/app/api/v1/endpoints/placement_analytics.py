"""
app/api/v1/endpoints/placement_analytics.py
-------------------------------------------
FastAPI router for the Placement Officer Analytics & Reports Module
(`/api/placement/analytics/*` and `/api/v1/placement/analytics/*`).

Strictly protected by:
  1. Valid Bearer JWT (`get_current_user`)
  2. `role == "placement_officer"` (`get_current_placement_officer`)
  3. College-level isolation (`college_id` / normalized `college_name`)
"""
from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, Query, Response
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.v1.endpoints.auth import get_current_placement_officer
from app.api.v1.endpoints.placement import _resolve_officer_college
from app.db.mongodb import get_database
from app.services.placement_settings_service import require_placement_permission, write_audit_log
from app.schemas.placement_analytics import (
    AnalyticsAppliedFilters,
    AnalyticsOverviewResponse,
    CompanyStatisticsResponse,
    DepartmentStatisticsResponse,
    PlacementStatisticsResponse,
    PlacementTrendsResponse,
    RecruitmentStatisticsResponse,
    SalaryStatisticsResponse,
    StudentStatisticsResponse,
    YearComparisonResponse,
)
from app.services.placement_analytics_service import (
    build_analytics_report_preview,
    get_analytics_overview,
    get_company_statistics,
    get_department_statistics,
    get_placement_statistics,
    get_placement_trends,
    get_recruitment_statistics,
    get_salary_statistics,
    get_student_statistics,
    get_year_comparison,
    render_report_download_bytes,
)

router = APIRouter(prefix="/placement/analytics", tags=["Placement Analytics"])


def _build_filters(
    academic_year: str = Query("all", max_length=25),
    department: str = Query("all", max_length=80),
    graduation_year: str = Query("all", max_length=20),
    company_id: str = Query("all", max_length=120),
    job_type: str = Query("all", max_length=30),
    placement_status: str = Query("all", max_length=40),
    min_package: Optional[float] = Query(None, ge=0),
    max_package: Optional[float] = Query(None, ge=0),
    search: str = Query("", max_length=120),
) -> AnalyticsAppliedFilters:
    return AnalyticsAppliedFilters(
        academic_year=academic_year or "all",
        department=department or "all",
        graduation_year=graduation_year or "all",
        company_id=company_id or "all",
        job_type=job_type or "all",
        placement_status=placement_status or "all",
        min_package=min_package,
        max_package=max_package,
        search=search or "",
    )


@router.get("/overview", response_model=AnalyticsOverviewResponse)
async def analytics_overview(
    filters: AnalyticsAppliedFilters = Depends(_build_filters),
    current_officer: dict = Depends(require_placement_permission("placement_analytics", "view")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await get_analytics_overview(db, college_id, college_name, filters)


@router.get("/placement-statistics", response_model=PlacementStatisticsResponse)
async def analytics_placement_statistics(
    filters: AnalyticsAppliedFilters = Depends(_build_filters),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await get_placement_statistics(db, college_id, college_name, filters)


@router.get("/department-statistics", response_model=DepartmentStatisticsResponse)
async def analytics_department_statistics(
    filters: AnalyticsAppliedFilters = Depends(_build_filters),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await get_department_statistics(db, college_id, college_name, filters)


@router.get("/salary-statistics", response_model=SalaryStatisticsResponse)
async def analytics_salary_statistics(
    filters: AnalyticsAppliedFilters = Depends(_build_filters),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await get_salary_statistics(db, college_id, college_name, filters)


@router.get("/company-statistics", response_model=CompanyStatisticsResponse)
async def analytics_company_statistics(
    filters: AnalyticsAppliedFilters = Depends(_build_filters),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await get_company_statistics(db, college_id, college_name, filters)


@router.get("/recruitment-statistics", response_model=RecruitmentStatisticsResponse)
async def analytics_recruitment_statistics(
    filters: AnalyticsAppliedFilters = Depends(_build_filters),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await get_recruitment_statistics(db, college_id, college_name, filters)


@router.get("/student-statistics", response_model=StudentStatisticsResponse)
async def analytics_student_statistics(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    filters: AnalyticsAppliedFilters = Depends(_build_filters),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await get_student_statistics(db, college_id, college_name, filters, page=page, page_size=page_size)


@router.get("/placement-trends", response_model=PlacementTrendsResponse)
async def analytics_placement_trends(
    filters: AnalyticsAppliedFilters = Depends(_build_filters),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await get_placement_trends(db, college_id, college_name, filters)


@router.get("/year-comparison", response_model=YearComparisonResponse)
async def analytics_year_comparison(
    year_a: Optional[str] = Query(None, max_length=25),
    year_b: Optional[str] = Query(None, max_length=25),
    filters: AnalyticsAppliedFilters = Depends(_build_filters),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    return await get_year_comparison(db, college_id, college_name, filters, year_a=year_a, year_b=year_b)


@router.get("/reports")
async def analytics_reports(
    report_type: str = Query("overall", max_length=40),
    format: str = Query("json", max_length=10),
    year_a: Optional[str] = Query(None, max_length=25),
    year_b: Optional[str] = Query(None, max_length=25),
    filters: AnalyticsAppliedFilters = Depends(_build_filters),
    current_officer: dict = Depends(require_placement_permission("reports_export", "view")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    fmt = (format or "json").strip().lower()
    if fmt != "json":
        perms = current_officer.get("_resolved_permissions") or {}
        if current_officer.get("_resolved_admin_role") != "Super Admin" and not (perms.get("reports_export") or {}).get("export", False):
            from fastapi import HTTPException, status
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied: missing 'export' on 'reports_export'.")
    college_id, college_name = _resolve_officer_college(current_officer)
    preview = await build_analytics_report_preview(
        db,
        college_id,
        college_name,
        filters,
        report_type=report_type,
        year_a=year_a,
        year_b=year_b,
    )
    if fmt == "json":
        return preview
    await write_audit_log(
        db,
        college_id=college_id,
        user=current_officer,
        action="Placement Report Exported",
        module="Reports & Export",
        description=f"Exported {report_type} report as {fmt.upper()}",
    )
    raw_bytes, media_type, fname = render_report_download_bytes(preview, fmt=fmt)
    return Response(
        content=raw_bytes,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )
