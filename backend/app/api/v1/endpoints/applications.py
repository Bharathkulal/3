"""
app/api/v1/endpoints/applications.py
------------------------------------
Student Application Tracking API endpoints (`/api/v1/applications` and `/api/applications`).
Strictly scoped to the authenticated student's own records (`current_user["_id"]`).
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.v1.endpoints.auth import get_current_user
from app.db.mongodb import get_database
from app.schemas.applications import (
    ApplicationCreate,
    ApplicationInterviewCreate,
    ApplicationInterviewUpdate,
    ApplicationOut,
    ApplicationReminderCreate,
    ApplicationReminderUpdate,
    ApplicationsAnalyticsResponse,
    ApplicationsListResponse,
    ApplicationStatusUpdatePayload,
    ApplicationUpdate,
    SaveJobToTrackerPayload,
)
from app.services.applications_service import (
    add_application_interview,
    add_application_reminder,
    change_application_status,
    compute_applications_analytics,
    create_student_application,
    delete_application_interview,
    delete_application_reminder,
    delete_student_application,
    get_student_application,
    list_student_applications,
    save_job_to_tracker,
    update_application_interview,
    update_application_reminder,
    update_student_application,
)

router = APIRouter(prefix="/applications", tags=["Application Tracker"])


@router.get("/analytics", response_model=ApplicationsAnalyticsResponse)
async def get_applications_analytics(
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Return real per-student application analytics, monthly activity, and upcoming interviews/reminders."""
    return await compute_applications_analytics(db, str(current_user["_id"]))


@router.post("/from-job/{job_id}", response_model=ApplicationOut, status_code=status.HTTP_201_CREATED)
async def track_job_from_bimba(
    job_id: str,
    payload: Optional[SaveJobToTrackerPayload] = None,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Save or track an opportunity from Bimba AI Jobs & Internships directly into the student's tracker."""
    body = payload or SaveJobToTrackerPayload()
    return await save_job_to_tracker(db, str(current_user["_id"]), current_user, job_id, body)


@router.get("", response_model=ApplicationsListResponse)
@router.get("/", response_model=ApplicationsListResponse, include_in_schema=False)
async def list_applications(
    search: str = Query("", max_length=150),
    status_filter: str = Query("all", alias="status"),
    app_type: str = Query("all"),
    sort_by: str = Query("applied_date"),
    sort_order: str = Query("desc"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """List paginated applications belonging strictly to the authenticated student."""
    return await list_student_applications(
        db,
        user_id=str(current_user["_id"]),
        search=search,
        status_filter=status_filter,
        app_type=app_type,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=ApplicationOut, status_code=status.HTTP_201_CREATED)
@router.post("/", response_model=ApplicationOut, status_code=status.HTTP_201_CREATED, include_in_schema=False)
async def create_application(
    payload: ApplicationCreate,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Create a manual job/internship application entry for the authenticated student."""
    return await create_student_application(db, str(current_user["_id"]), payload)


@router.get("/{application_id}", response_model=ApplicationOut)
async def get_application_detail(
    application_id: str,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Return full details, timeline history, interviews, and reminders for one application."""
    return await get_student_application(db, str(current_user["_id"]), application_id)


@router.put("/{application_id}", response_model=ApplicationOut)
async def update_application(
    application_id: str,
    payload: ApplicationUpdate,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Edit application details for the authenticated student."""
    return await update_student_application(db, str(current_user["_id"]), application_id, payload)


@router.delete("/{application_id}", status_code=status.HTTP_200_OK)
async def delete_application(
    application_id: str,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Delete an application belonging to the authenticated student."""
    return await delete_student_application(db, str(current_user["_id"]), application_id)


@router.patch("/{application_id}/status", response_model=ApplicationOut)
async def patch_application_status(
    application_id: str,
    payload: ApplicationStatusUpdatePayload,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Update the pipeline status and append an entry to the application's timeline."""
    return await change_application_status(
        db,
        user_id=str(current_user["_id"]),
        application_id=application_id,
        new_status=payload.status,
        note=payload.note,
    )


@router.post("/{application_id}/interviews", response_model=ApplicationOut, status_code=status.HTTP_201_CREATED)
async def create_application_interview(
    application_id: str,
    payload: ApplicationInterviewCreate,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Add an interview schedule entry (date, time, meeting link, prep notes) to an application."""
    return await add_application_interview(db, str(current_user["_id"]), application_id, payload)


@router.patch("/{application_id}/interviews/{interview_id}", response_model=ApplicationOut)
async def patch_application_interview(
    application_id: str,
    interview_id: str,
    payload: ApplicationInterviewUpdate,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Update or mark an interview round complete/cancelled."""
    return await update_application_interview(
        db, str(current_user["_id"]), application_id, interview_id, payload
    )


@router.delete("/{application_id}/interviews/{interview_id}", response_model=ApplicationOut)
async def remove_application_interview(
    application_id: str,
    interview_id: str,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Delete an interview entry from an application."""
    return await delete_application_interview(db, str(current_user["_id"]), application_id, interview_id)


@router.post("/{application_id}/reminders", response_model=ApplicationOut, status_code=status.HTTP_201_CREATED)
async def create_application_reminder(
    application_id: str,
    payload: ApplicationReminderCreate,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Set a follow-up, deadline, or preparation reminder on an application."""
    return await add_application_reminder(db, str(current_user["_id"]), application_id, payload)


@router.patch("/{application_id}/reminders/{reminder_id}", response_model=ApplicationOut)
async def patch_application_reminder(
    application_id: str,
    reminder_id: str,
    payload: ApplicationReminderUpdate,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Toggle completed or edit a reminder on an application."""
    return await update_application_reminder(
        db, str(current_user["_id"]), application_id, reminder_id, payload
    )


@router.delete("/{application_id}/reminders/{reminder_id}", response_model=ApplicationOut)
async def remove_application_reminder(
    application_id: str,
    reminder_id: str,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Remove a reminder from an application."""
    return await delete_application_reminder(db, str(current_user["_id"]), application_id, reminder_id)
