"""
backend/tests/test_admin_intelligence.py
----------------------------------------
Tests for Stage 3 Admin Intelligence modules:
  6. AI Management (`/api/admin/ai/*`)
  7. Reports & Analytics (`/api/admin/analytics/*`)
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.security import create_access_token, hash_password  # noqa: E402
from app.db.mongodb import get_database  # noqa: E402
from app.main import app  # noqa: E402
from tests.test_admin_management import AdminMgmtTestDB  # noqa: E402
from tests.test_resume_platform import InMemoryCollection  # noqa: E402


class AdminIntelTestDB(AdminMgmtTestDB):
    def __init__(self):
        super().__init__()
        self.admin_ai_config = InMemoryCollection()


@pytest_asyncio.fixture
async def intel_env():
    db = AdminIntelTestDB()
    app.dependency_overrides[get_database] = lambda: db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client, db
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_stage3_ai_management_and_analytics_end_to_end(intel_env):
    client, db = intel_env
    now = datetime.now(timezone.utc)

    adm_res = await db.users.insert_one({
        "full_name": "Intel Admin", "email": "intel@bimba.test",
        "hashed_password": hash_password("Secret123!"), "role": "admin",
        "is_active": True, "is_verified": True, "created_at": now, "updated_at": now,
    })
    stu_res = await db.users.insert_one({
        "full_name": "Devika Student", "email": "devika@bbh.edu",
        "hashed_password": hash_password("Secret123!"), "role": "student",
        "is_active": True, "created_at": now - timedelta(days=2), "updated_at": now,
    })
    adm_hdr = {"Authorization": f"Bearer {create_access_token({'sub': str(adm_res.inserted_id)})}"}
    stu_hdr = {"Authorization": f"Bearer {create_access_token({'sub': str(stu_res.inserted_id)})}"}
    stu_id = str(stu_res.inserted_id)

    await db.user_profiles.insert_one({"user_id": stu_id, "department": "BCA", "program": "BCA"})
    await db.resumes.insert_one({"user_id": stu_id, "title": "Devika CV", "source_type": "uploaded", "processing_status": "completed", "latest_ats_score": 88.0, "created_at": now})
    await db.applications.insert_one({"user_id": stu_id, "company_name": "TCS", "job_title": "SDE", "status": "Selected", "applied_at": now})
    await db.placement_offers.insert_one({"student_id": stu_id, "college_id": "bbh", "academic_year": "2025-26"})
    await db.ai_request_logs.insert_one({
        "provider": "gemini", "model": "gemini-2.5-flash", "status": "success",
        "latency_ms": 400, "fallback_used": False, "attempt_count": 1,
        "attempts": [{"provider": "gemini", "status": "success"}], "created_at": now,
    })
    await db.ai_request_logs.insert_one({
        "provider": "groq", "model": "openai/gpt-oss-120b", "status": "success",
        "latency_ms": 250, "fallback_used": True, "attempt_count": 2,
        "attempts": [{"provider": "gemini", "status": "failed"}, {"provider": "groq", "status": "success"}],
        "created_at": now,
    })

    # Auth guards
    for ep in ("/api/admin/ai/overview", "/api/admin/analytics/overview"):
        assert (await client.get(ep)).status_code in (401, 403)
        assert (await client.get(ep, headers=stu_hdr)).status_code == 403

    # AI Management
    ai_ov = (await client.get("/api/admin/ai/overview", headers=adm_hdr)).json()
    assert ai_ov["total_requests"] == 2
    assert ai_ov["fallback_count"] == 1
    assert ai_ov["success_rate_pct"] == 100.0
    assert ai_ov["avg_latency_ms"] == 325.0

    provs = (await client.get("/api/admin/ai/providers", headers=adm_hdr)).json()
    assert len(provs) == 3
    assert "api_key" not in str(provs).lower()

    cfg_upd = await client.patch(
        "/api/admin/ai/config",
        headers=adm_hdr,
        json={"provider_order": ["groq", "gemini", "openrouter"], "timeout_seconds": 25.0, "rate_limit_per_min": 45},
    )
    assert cfg_upd.status_code == 200
    assert cfg_upd.json()["provider_order"][0] == "groq"
    assert cfg_upd.json()["timeout_seconds"] == 25.0

    # Restore default order so other tests keep standard priority
    await client.patch(
        "/api/admin/ai/config",
        headers=adm_hdr,
        json={"provider_order": ["gemini", "groq", "openrouter"], "timeout_seconds": 30.0},
    )

    logs = (await client.get("/api/admin/ai/requests?fallback_only=true", headers=adm_hdr)).json()
    assert logs["total"] == 1
    assert logs["items"][0]["provider"] == "groq"

    ai_an = (await client.get("/api/admin/ai/analytics?range=6m", headers=adm_hdr)).json()
    assert len(ai_an["by_provider"]) == 3

    # Reports & Analytics
    an_ov = (await client.get("/api/admin/analytics/overview?range=6m", headers=adm_hdr)).json()
    assert an_ov["total_students"] == 1
    assert an_ov["avg_ats_score"] == 88.0
    assert an_ov["placement_conversion_pct"] == 100.0

    trends = (await client.get("/api/admin/analytics/trends?range=6m", headers=adm_hdr)).json()
    assert len(trends["series"]) == 6

    depts = (await client.get("/api/admin/analytics/departments", headers=adm_hdr)).json()
    assert depts["items"][0]["department"] == "BCA"

    funnel = (await client.get("/api/admin/analytics/funnel", headers=adm_hdr)).json()
    assert funnel["stages"][0]["count"] == 1
    assert funnel["stages"][-1]["count"] == 1

    prev = (await client.get("/api/admin/analytics/reports/preview?report_type=users", headers=adm_hdr)).json()
    assert prev["total_rows"] == 2
    assert "hashed_password" not in str(prev).lower()

    csv_exp = await client.get("/api/admin/analytics/reports/export?report_type=users&format=csv", headers=adm_hdr)
    assert csv_exp.status_code == 200
    assert "text/csv" in csv_exp.headers["content-type"]
    assert "Devika Student" in csv_exp.text

    xlsx_exp = await client.get("/api/admin/analytics/reports/export?report_type=resumes&format=xlsx", headers=adm_hdr)
    assert xlsx_exp.status_code == 200
    assert "spreadsheetml" in xlsx_exp.headers["content-type"]
    assert len(xlsx_exp.content) > 100
