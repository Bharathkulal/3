"""
app/api/v1/router.py
--------------------
Central router — mounts all endpoint routers under /api/v1
"""
from fastapi import APIRouter
from app.api.v1.endpoints import admin, admin_intelligence, admin_management, admin_system, ai_assistant, applications, auth, companies, dashboard, jobs, placement, placement_analytics, placement_announcements, placement_drives, placement_interviews, placement_settings, profile, resumes

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(auth.router)
api_router.include_router(resumes.router)
api_router.include_router(ai_assistant.router)
api_router.include_router(jobs.router)
api_router.include_router(applications.router)
api_router.include_router(companies.router)
api_router.include_router(profile.router)
api_router.include_router(dashboard.router)
api_router.include_router(admin.router)
api_router.include_router(admin_management.router)
api_router.include_router(admin_intelligence.router)
api_router.include_router(admin_system.router)
api_router.include_router(admin_system.public_router)
api_router.include_router(placement_settings.users_router)
api_router.include_router(placement_settings.roles_router)
api_router.include_router(placement_settings.permissions_router)
api_router.include_router(placement_settings.departments_router)
api_router.include_router(placement_settings.academic_years_router)
api_router.include_router(placement_settings.audit_logs_router)
api_router.include_router(placement_settings.settings_router)
api_router.include_router(placement_announcements.officer_router)
api_router.include_router(placement_announcements.student_router)
api_router.include_router(placement_analytics.router)
api_router.include_router(placement_interviews.router)
api_router.include_router(placement_drives.router)
api_router.include_router(placement.router)
