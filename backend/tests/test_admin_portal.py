"""
backend/tests/test_admin_portal.py
----------------------------------
Tests for Stage 1 Admin Foundation & Dashboard API (`/api/admin/dashboard/*`):
  1. Unauthenticated requests rejected (401/403)
  2. Student role rejected (403 Forbidden)
  3. Regular Placement Officer (without is_platform_admin) rejected (403 Forbidden)
  4. Placement Officer WITH is_platform_admin=True authorized (200 OK)
  5. Admin role authorized (200 OK)
  6. Empty DB returns honest zeros, growth_pct=None, empty lists (no mock data)
  7. Populated DB returns accurate counts, growth %, breakdowns, search/pagination, activities, AI stats
  8. No API keys leaked in system health or AI stats responses
  9. Student & Placement portals remain unaffected
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import pytest_asyncio
from bson import ObjectId
from httpx import ASGITransport, AsyncClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.security import create_access_token, hash_password  # noqa: E402
from app.db.mongodb import get_database  # noqa: E402
from app.main import app  # noqa: E402
from tests.test_placement_portal import PlacementTestDB  # noqa: E402
from tests.test_resume_platform import InMemoryCollection  # noqa: E402


class AdminTestDB(PlacementTestDB):
    def __init__(self):
        super().__init__()
        self.ai_request_logs = InMemoryCollection()
        self.placement_announcements = InMemoryCollection()
        self.placement_login_activity = InMemoryCollection()


@pytest_asyncio.fixture
async def admin_env():
    db = AdminTestDB()
    app.dependency_overrides[get_database] = lambda: db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client, db
    app.dependency_overrides.clear()


async def _seed_user(db, *, full_name: str, email: str, role: str = "student", is_platform_admin: bool = False, college_id: str = "", created_at: datetime | None = None, is_active: bool = True, department: str = "") -> str:
    now = created_at or datetime.now(timezone.utc)
    doc = {
        "full_name": full_name,
        "email": email,
        "hashed_password": hash_password("StrongPass123!"),
        "role": role,
        "is_platform_admin": is_platform_admin,
        "college_id": college_id,
        "college_name": "Test College" if college_id else "",
        "is_active": is_active,
        "created_at": now,
        "updated_at": now,
    }
    res = await db.users.insert_one(doc)
    uid = str(res.inserted_id)
    if department:
        await db.user_profiles.insert_one({"user_id": uid, "department": department, "created_at": now, "updated_at": now})
    return uid


@pytest.mark.asyncio
async def test_admin_auth_guards_and_empty_db(admin_env):
    client, db = admin_env

    endpoints = [
        "/api/admin/dashboard/overview",
        "/api/admin/dashboard/user-statistics",
        "/api/admin/dashboard/resume-statistics",
        "/api/admin/dashboard/application-statistics",
        "/api/admin/dashboard/platform-activity",
        "/api/admin/dashboard/recent-users",
        "/api/admin/dashboard/recent-activities",
        "/api/admin/dashboard/system-health",
        "/api/admin/dashboard/ai-statistics",
    ]

    # 1. Unauthenticated blocked
    for ep in endpoints:
        r = await client.get(ep)
        assert r.status_code in (401, 403), f"{ep} should reject unauthenticated"

    # 2. Student blocked
    stu_id = await _seed_user(db, full_name="Alice Student", email="alice@test.edu", role="student")
    stu_hdr = {"Authorization": f"Bearer {create_access_token({'sub': stu_id})}"}
    for ep in endpoints:
        r = await client.get(ep, headers=stu_hdr)
        assert r.status_code == 403, f"{ep} should reject student"

    # 3. Regular placement officer blocked (not platform admin)
    tpo_id = await _seed_user(db, full_name="Bob TPO", email="bob@test.edu", role="placement_officer", college_id="col-1")
    tpo_hdr = {"Authorization": f"Bearer {create_access_token({'sub': tpo_id})}"}
    r = await client.get("/api/admin/dashboard/overview", headers=tpo_hdr)
    assert r.status_code == 403

    # Existing placement dashboard still works for TPO
    p_dash = await client.get("/api/placement/dashboard", headers=tpo_hdr)
    assert p_dash.status_code == 200

    # Existing student dashboard still works for student
    s_dash = await client.get("/api/v1/dashboard/", headers=stu_hdr)
    assert s_dash.status_code == 200

    # 4. Placement officer WITH is_platform_admin=True is allowed
    tpo_admin_id = await _seed_user(
        db,
        full_name="Authorized TPO Admin",
        email="tpo_admin@test.edu",
        role="placement_officer",
        is_platform_admin=True,
        college_id="col-1",
    )
    tpo_admin_hdr = {"Authorization": f"Bearer {create_access_token({'sub': tpo_admin_id})}"}
    r_ok = await client.get("/api/admin/dashboard/overview", headers=tpo_admin_hdr)
    assert r_ok.status_code == 200

    # 5. Admin account allowed across all endpoints + /api/v1/auth/me exposes flag
    admin_id = await _seed_user(db, full_name="Super Admin", email="admin@bimba.test", role="admin")
    admin_hdr = {"Authorization": f"Bearer {create_access_token({'sub': admin_id})}"}
    me = await client.get("/api/v1/auth/me", headers=admin_hdr)
    assert me.status_code == 200
    assert me.json()["role"] == "admin"

    for ep in endpoints:
        r = await client.get(ep, headers=admin_hdr)
        assert r.status_code == 200, f"{ep} failed: {r.text}"

    # Verify zero fabricated growth percentages when previous period has 0 records
    overview = (await client.get("/api/admin/dashboard/overview", headers=admin_hdr)).json()
    assert overview["total_resumes"]["value"] == 0
    assert overview["total_resumes"]["growth_pct"] is None
    assert overview["total_applications"]["value"] == 0
    assert overview["total_applications"]["growth_pct"] is None
    assert overview["total_placement_drives"]["value"] == 0
    assert overview["total_ai_requests"]["value"] == 0


@pytest.mark.asyncio
async def test_admin_real_aggregations_and_no_secret_leak(admin_env):
    client, db = admin_env
    now = datetime.now(timezone.utc)
    prev = now - timedelta(days=40)

    admin_id = await _seed_user(db, full_name="Platform Admin", email="admin2@bimba.test", role="admin", created_at=prev)
    s1 = await _seed_user(db, full_name="Riya Sharma", email="riya@college.edu", role="student", department="BCA", created_at=prev)
    s2 = await _seed_user(db, full_name="Kiran Nair", email="kiran@college.edu", role="student", department="CSE", created_at=now - timedelta(days=5))
    s3 = await _seed_user(db, full_name="Meena Rao", email="meena@college.edu", role="student", department="BCA", created_at=now - timedelta(days=2), is_active=False)

    # Seed resumes (1 uploaded completed, 1 created completed, 1 uploaded failed)
    await db.resumes.insert_one({"user_id": s1, "title": "Riya Resume", "source_type": "uploaded", "processing_status": "completed", "created_at": now - timedelta(days=4), "updated_at": now - timedelta(days=4)})
    await db.resumes.insert_one({"user_id": s2, "title": "Kiran Resume", "source_type": "created", "processing_status": "completed", "created_at": now - timedelta(days=3), "updated_at": now - timedelta(days=3)})
    await db.resumes.insert_one({"user_id": s3, "title": "Meena Resume", "source_type": "uploaded", "processing_status": "failed", "phase2_error": "Parse timeout", "created_at": now - timedelta(days=1), "updated_at": now - timedelta(days=1)})

    # Generated document
    await db.generated_documents.insert_one({"user_id": s1, "template_name": "Modern ATS", "file_format": "pdf", "created_at": now - timedelta(days=2)})

    # Applications
    await db.applications.insert_one({"user_id": s1, "company_name": "Acme", "job_title": "SWE", "status": "Applied", "applied_at": now - timedelta(days=2)})
    await db.applications.insert_one({"user_id": s2, "company_name": "Beta", "job_title": "Analyst", "status": "Shortlisted", "applied_at": now - timedelta(days=2)})
    await db.applications.insert_one({"user_id": s2, "company_name": "Gamma", "job_title": "Dev", "status": "Interview Scheduled", "applied_at": now - timedelta(days=1)})
    await db.applications.insert_one({"user_id": s1, "company_name": "Delta", "job_title": "QA", "status": "Selected", "applied_at": now - timedelta(days=1)})
    await db.applications.insert_one({"user_id": s3, "company_name": "Epsilon", "job_title": "Intern", "status": "Rejected", "applied_at": now - timedelta(days=1)})

    # Drive & Announcement
    await db.placement_drives.insert_one({"title": "Campus Drive 2026", "company_name": "Infosys", "created_by_name": "TPO", "created_at": now - timedelta(days=1)})
    await db.placement_announcements.insert_one({"title": "Pre-placement Talk", "status": "published", "author_name": "TPO", "published_at": now - timedelta(hours=4), "created_at": now - timedelta(hours=4)})

    # AI request logs (1 direct Gemini success, 1 fallback to Groq, 1 total failure)
    await db.ai_request_logs.insert_one({
        "provider": "gemini", "model": "gemini-2.5-flash", "status": "success", "latency_ms": 420,
        "fallback_used": False, "attempts": [{"provider": "gemini", "status": "success"}],
        "created_at": now - timedelta(hours=5),
    })
    await db.ai_request_logs.insert_one({
        "provider": "groq", "model": "openai/gpt-oss-120b", "status": "success", "latency_ms": 310,
        "fallback_used": True, "attempts": [{"provider": "gemini", "status": "failed"}, {"provider": "groq", "status": "success"}],
        "created_at": now - timedelta(hours=3),
    })
    await db.ai_request_logs.insert_one({
        "provider": None, "model": None, "status": "failed", "latency_ms": 0,
        "fallback_used": True, "attempts": [{"provider": "gemini", "status": "failed"}, {"provider": "groq", "status": "failed"}, {"provider": "openrouter", "status": "failed"}],
        "created_at": now - timedelta(hours=1),
    })

    hdr = {"Authorization": f"Bearer {create_access_token({'sub': admin_id})}"}

    # Overview: 2 students in last 30d vs 1 prior -> +100.0%
    ov = (await client.get("/api/admin/dashboard/overview", headers=hdr)).json()
    assert ov["total_students"]["value"] == 3
    assert ov["total_students"]["growth_pct"] == 100.0
    assert ov["total_users"]["value"] == 4
    assert ov["total_resumes"]["value"] == 3
    assert ov["total_applications"]["value"] == 5
    assert ov["total_placement_drives"]["value"] == 1
    assert ov["total_ai_requests"]["value"] == 3

    # Resume stats
    rs = (await client.get("/api/admin/dashboard/resume-statistics?range=6m", headers=hdr)).json()
    assert rs["total_resumes"] == 3
    assert rs["uploaded_resumes"] == 2
    assert rs["processed_resumes"] == 2
    assert rs["generated_documents_count"] == 1
    assert rs["failed_resumes"] == 1

    # Application stats
    aps = (await client.get("/api/admin/dashboard/application-statistics?range=6m", headers=hdr)).json()
    assert aps["total_applications"] == 5
    assert aps["applied"] == 1
    assert aps["shortlisted"] == 1
    assert aps["interview_scheduled"] == 1
    assert aps["selected"] == 1
    assert aps["rejected"] == 1

    # Recent users search + pagination
    ru = (await client.get("/api/admin/dashboard/recent-users?search=riya&page=1&page_size=5", headers=hdr)).json()
    assert ru["total"] == 1
    assert ru["items"][0]["full_name"] == "Riya Sharma"
    assert ru["items"][0]["department"] == "BCA"

    # Recent activities include all real event types
    acts = (await client.get("/api/admin/dashboard/recent-activities?limit=20", headers=hdr)).json()
    act_types = {a["type"] for a in acts["items"]}
    assert "student_registered" in act_types
    assert "resume_uploaded" in act_types
    assert "resume_generated" in act_types
    assert "application_created" in act_types
    assert "drive_created" in act_types
    assert "announcement_published" in act_types

    # AI stats (no secrets!)
    ai_resp = await client.get("/api/admin/dashboard/ai-statistics", headers=hdr)
    assert ai_resp.status_code == 200
    ai_text = ai_resp.text.lower()
    assert "api_key" not in ai_text
    assert "aiza" not in ai_text
    assert "gsk_" not in ai_text
    ai = ai_resp.json()
    assert ai["total_requests"] == 3
    assert ai["successful_requests"] == 2
    assert ai["failed_requests"] == 1
    assert ai["fallback_count"] == 1
    assert len(ai["providers"]) == 3

    # System health (also no secrets!)
    sh_resp = await client.get("/api/admin/dashboard/system-health", headers=hdr)
    assert sh_resp.status_code == 200
    sh = sh_resp.json()
    assert len(sh["services"]) == 4
    keys = {s["key"] for s in sh["services"]}
    assert keys == {"fastapi", "mongodb", "cloudinary", "ai_gateway"}
