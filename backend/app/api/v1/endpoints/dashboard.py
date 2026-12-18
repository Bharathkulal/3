"""
app/api/v1/endpoints/dashboard.py
---------------------------------
Mobile-first Career Dashboard summary endpoint powered exclusively by real MongoDB records
scoped to the authenticated user:
  GET /api/v1/dashboard/
"""
from __future__ import annotations

from typing import List, Optional

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel, Field

from app.api.v1.endpoints.auth import get_current_user
from app.api.v1.endpoints.jobs import _query_matched_jobs
from app.api.v1.endpoints.profile import compute_profile_completion
from app.db.mongodb import get_database
from app.schemas.jobs import JobOut
from app.schemas.resume import ResumeData, legacy_sections_to_resume_data

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


class ActivityItemOut(BaseModel):
    id: str
    title: str
    category: str  # "resume" | "ats" | "application" | "ai"
    timestamp: str
    badge: str = ""


class SkillProgressOut(BaseModel):
    skills_count: int = 0
    resume_skills: List[str] = Field(default_factory=list)
    missing_skills: List[str] = Field(default_factory=list)
    coverage_percentage: Optional[int] = None


class DashboardSummaryOut(BaseModel):
    full_name: str
    headline: str = ""
    profile_completion: int
    resumes_count: int
    latest_ats_score: Optional[int] = None
    default_resume_id: Optional[str] = None
    default_resume_title: Optional[str] = None
    recommended_jobs: List[JobOut] = Field(default_factory=list)
    recommended_internships: List[JobOut] = Field(default_factory=list)
    skill_progress: SkillProgressOut
    recent_activity: List[ActivityItemOut] = Field(default_factory=list)
    applications_count: int = 0
    saved_jobs_count: int = 0


@router.get("/", response_model=DashboardSummaryOut)
async def get_dashboard_summary(
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    user_id = str(current_user["_id"])
    profile = await db.user_profiles.find_one({"user_id": user_id}) or {}
    completion = compute_profile_completion(current_user, profile)

    # Resumes overview
    resumes = [r async for r in db.resumes.find({"user_id": user_id}).sort([("is_default", -1), ("updated_at", -1)])]
    default_resume = resumes[0] if resumes else None
    latest_ats_score = default_resume.get("latest_ats_score") if default_resume else None

    extracted_skills: List[str] = []
    if default_resume:
        if default_resume.get("edited_resume"):
            rd = ResumeData.model_validate(default_resume["edited_resume"])
        elif default_resume.get("structured_resume_data"):
            rd = ResumeData.model_validate(default_resume["structured_resume_data"])
        else:
            rd = legacy_sections_to_resume_data(default_resume.get("sections") or {})
        extracted_skills = rd.technical_skills.flattened_unique()

    merged_skills = list(dict.fromkeys([*extracted_skills, *(profile.get("skills") or [])]))

    skill_gap_doc = None
    if default_resume:
        skill_gap_doc = await db.skill_gaps.find_one(
            {"user_id": user_id, "resume_id": str(default_resume["_id"])},
            sort=[("updated_at", -1)],
        )

    # Real matched jobs & internships from MongoDB
    all_jobs = await _query_matched_jobs(
        current_user=current_user,
        db=db,
        auto_sync=False,
    )
    rec_jobs = [j for j in all_jobs if j.job_type != "Internship"][:4]
    rec_internships = [j for j in all_jobs if j.job_type == "Internship"][:4]

    # Counts
    apps_count = await db.applications.count_documents({"user_id": user_id})
    saved_count = await db.saved_jobs.count_documents({"user_id": user_id})

    # Real Recent Activity assembled from MongoDB documents
    activity: List[ActivityItemOut] = []
    for r in resumes[:3]:
        ts = r.get("updated_at") or r.get("created_at")
        activity.append(
            ActivityItemOut(
                id=f"res-{r['_id']}",
                title=f"Updated resume '{r.get('title', 'Resume')}'",
                category="resume",
                timestamp=ts.isoformat() if hasattr(ts, "isoformat") else str(ts or ""),
                badge=r.get("version", "v1.0"),
            )
        )

    async for a in db.ats_analysis.find({"user_id": user_id}).sort("created_at", -1).limit(2):
        ts = a.get("created_at")
        activity.append(
            ActivityItemOut(
                id=f"ats-{a['_id']}",
                title="Completed Python ATS Diagnostic",
                category="ats",
                timestamp=ts.isoformat() if hasattr(ts, "isoformat") else str(ts or ""),
                badge=f"{a.get('overall_score', 0)}/100",
            )
        )

    async for app_doc in db.applications.find({"user_id": user_id}).sort("applied_at", -1).limit(3):
        ts = app_doc.get("applied_at")
        activity.append(
            ActivityItemOut(
                id=f"app-{app_doc['_id']}",
                title=f"Applied: {app_doc.get('job_title')} @ {app_doc.get('company_name')}",
                category="application",
                timestamp=ts.isoformat() if hasattr(ts, "isoformat") else str(ts or ""),
                badge=app_doc.get("status", "Applied"),
            )
        )

    async for conv in db.ai_conversations.find({"user_id": user_id}).sort("updated_at", -1).limit(2):
        ts = conv.get("updated_at")
        activity.append(
            ActivityItemOut(
                id=f"ai-{conv['_id']}",
                title=f"AI Career Chat: {conv.get('title', 'Session')}",
                category="ai",
                timestamp=ts.isoformat() if hasattr(ts, "isoformat") else str(ts or ""),
                badge="AI Partner",
            )
        )

    activity.sort(key=lambda x: x.timestamp, reverse=True)

    return DashboardSummaryOut(
        full_name=current_user.get("full_name", "Student"),
        headline=profile.get("headline") or profile.get("program") or "",
        profile_completion=completion,
        resumes_count=len(resumes),
        latest_ats_score=latest_ats_score,
        default_resume_id=str(default_resume["_id"]) if default_resume else None,
        default_resume_title=default_resume.get("title") if default_resume else None,
        recommended_jobs=rec_jobs,
        recommended_internships=rec_internships,
        skill_progress=SkillProgressOut(
            skills_count=len(merged_skills),
            resume_skills=merged_skills[:12],
            missing_skills=(skill_gap_doc.get("missing_skills") or [])[:8] if skill_gap_doc else [],
            coverage_percentage=skill_gap_doc.get("coverage_percentage") if skill_gap_doc else None,
        ),
        recent_activity=activity[:6],
        applications_count=apps_count,
        saved_jobs_count=saved_count,
    )


class NotificationItemOut(BaseModel):
    id: str
    title: str
    message: str = ""
    category: str = "opportunity"
    opportunity_id: Optional[str] = None
    application_id: Optional[str] = None
    drive_id: Optional[str] = None
    interview_id: Optional[str] = None
    announcement_id: Optional[str] = None
    is_read: bool = False
    created_at: str = ""


class NotificationsListOut(BaseModel):
    unread_count: int = 0
    items: List[NotificationItemOut] = Field(default_factory=list)


@router.get("/notifications", response_model=NotificationsListOut)
async def get_student_notifications(
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    from app.services.applications_service import dispatch_due_application_notifications

    user_id = str(current_user["_id"])
    try:
        await dispatch_due_application_notifications(db, user_id)
    except Exception:
        pass
    raw_items = [
        n async for n in db.notifications.find({"user_id": user_id}).sort("created_at", -1).limit(30)
    ]
    out: List[NotificationItemOut] = []
    unread = 0
    for n in raw_items:
        is_rd = bool(n.get("is_read", False))
        if not is_rd:
            unread += 1
        ca = n.get("created_at")
        out.append(
            NotificationItemOut(
                id=str(n["_id"]),
                title=str(n.get("title") or "Notification"),
                message=str(n.get("message") or ""),
                category=str(n.get("category") or "opportunity"),
                opportunity_id=str(n["opportunity_id"]) if n.get("opportunity_id") else None,
                application_id=str(n["application_id"]) if n.get("application_id") else None,
                drive_id=str(n["drive_id"]) if n.get("drive_id") else None,
                interview_id=str(n["interview_id"]) if n.get("interview_id") else None,
                announcement_id=str(n["announcement_id"]) if n.get("announcement_id") else None,
                is_read=is_rd,
                created_at=ca.isoformat() if hasattr(ca, "isoformat") else str(ca or ""),
            )
        )
    return NotificationsListOut(unread_count=unread, items=out)


@router.patch("/notifications/{notification_id}/read", status_code=status.HTTP_200_OK)
async def mark_student_notification_read(
    notification_id: str,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    user_id = str(current_user["_id"])
    try:
        oid = ObjectId(notification_id)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid notification ID.")
    res = await db.notifications.update_one(
        {"_id": oid, "user_id": user_id},
        {"$set": {"is_read": True}},
    )
    if getattr(res, "matched_count", 0) == 0:
        # InMemoryCollection fallback check
        existing = await db.notifications.find_one({"_id": oid, "user_id": user_id})
        if not existing:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")
    return {"id": notification_id, "is_read": True}
