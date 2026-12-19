"""
app/api/v1/endpoints/admin_intelligence.py
------------------------------------------
Stage 3 Admin Intelligence endpoints:
  - AI Management (`/admin/ai/*`)
  - Reports & Analytics (`/admin/analytics/*`)

Protected strictly by `get_current_admin`.
"""
from __future__ import annotations

from typing import List, Literal

from fastapi import APIRouter, Depends, Query, Response
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.v1.endpoints.auth import get_current_admin
from app.db.mongodb import get_database
from app.schemas.admin_intelligence import (
    AdminAnalyticsOverviewResponse,
    AdminAnalyticsTrendsResponse,
    AdminDepartmentAnalyticsResponse,
    AdminFunnelResponse,
    AdminReportPreviewResponse,
    AIAnalyticsResponse,
    AIGatewayConfigPayload,
    AIGatewayConfigResponse,
    AIManagementOverviewResponse,
    AIProviderDetailItem,
    AIProviderProbeResponse,
    AIRequestLogsResponse,
    ReportTypeLiteral,
)
from app.services.admin_ai_service import (
    get_ai_analytics,
    get_ai_management_overview,
    get_ai_providers_detail,
    list_ai_request_logs,
    load_ai_gateway_config,
    probe_ai_provider_endpoint,
    update_ai_gateway_config,
)
from app.services.admin_analytics_service import (
    export_admin_report_bytes,
    get_admin_analytics_overview,
    get_admin_analytics_trends,
    get_admin_department_analytics,
    get_admin_funnel,
    get_admin_report_preview,
)

router = APIRouter(prefix="/admin", tags=["Admin Intelligence"])


# ── MODULE 6: AI MANAGEMENT ──────────────────────────────────────────────────

@router.get("/ai/overview", response_model=AIManagementOverviewResponse)
async def admin_ai_overview(
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_ai_management_overview(db)


@router.get("/ai/providers", response_model=List[AIProviderDetailItem])
async def admin_ai_providers(
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_ai_providers_detail(db)


@router.get("/ai/config", response_model=AIGatewayConfigResponse)
async def admin_ai_get_config(
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await load_ai_gateway_config(db)


@router.patch("/ai/config", response_model=AIGatewayConfigResponse)
async def admin_ai_update_config(
    payload: AIGatewayConfigPayload,
    admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await update_ai_gateway_config(db, payload, admin)


@router.post("/ai/providers/{provider_id}/test", response_model=AIProviderProbeResponse)
async def admin_ai_test_provider(
    provider_id: Literal["gemini", "groq", "openrouter"],
    admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await probe_ai_provider_endpoint(db, provider_id, admin)


@router.get("/ai/requests", response_model=AIRequestLogsResponse)
async def admin_ai_requests(
    provider: str = Query("all", pattern="^(all|gemini|groq|openrouter)$"),
    status_filter: str = Query("all", alias="status", pattern="^(all|success|failed)$"),
    fallback_only: bool = Query(False),
    page: int = Query(1, ge=1),
    page_size: int = Query(15, ge=1, le=100),
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await list_ai_request_logs(
        db,
        provider=provider,
        status_filter=status_filter,
        fallback_only=fallback_only,
        page=page,
        page_size=page_size,
    )


@router.get("/ai/analytics", response_model=AIAnalyticsResponse)
async def admin_ai_analytics(
    range: str = Query("6m", pattern="^(30d|6m|12m)$"),
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_ai_analytics(db, range_str=range)


# ── MODULE 7: REPORTS & ANALYTICS ────────────────────────────────────────────

@router.get("/analytics/overview", response_model=AdminAnalyticsOverviewResponse)
async def admin_analytics_overview(
    range: str = Query("6m", pattern="^(30d|90d|6m|12m)$"),
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_admin_analytics_overview(db, range_str=range)


@router.get("/analytics/trends", response_model=AdminAnalyticsTrendsResponse)
async def admin_analytics_trends(
    range: str = Query("6m", pattern="^(30d|90d|6m|12m)$"),
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_admin_analytics_trends(db, range_str=range)


@router.get("/analytics/departments", response_model=AdminDepartmentAnalyticsResponse)
async def admin_analytics_departments(
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_admin_department_analytics(db)


@router.get("/analytics/funnel", response_model=AdminFunnelResponse)
async def admin_analytics_funnel(
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_admin_funnel(db)


@router.get("/analytics/reports/preview", response_model=AdminReportPreviewResponse)
async def admin_analytics_report_preview(
    report_type: ReportTypeLiteral = Query("users"),
    _admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await get_admin_report_preview(db, report_type)


@router.get("/analytics/reports/export")
async def admin_analytics_report_export(
    report_type: ReportTypeLiteral = Query("users"),
    format: str = Query("csv", pattern="^(csv|xlsx)$"),
    admin: dict = Depends(get_current_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    content, media_type, filename = await export_admin_report_bytes(db, report_type, format, admin)
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
