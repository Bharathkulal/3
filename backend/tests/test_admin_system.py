"""
backend/tests/test_admin_system.py
----------------------------------
Tests for Stage 4 – System Control:
  1. Activity Logs (stats, search, filters, detail, zero secret leakage)
  2. Settings & Configuration (persist, history, real enforcement of registration toggle & password policy)
  3. Authentication & Security (real session tracking, revocation blocks JWT immediately, logout, login lockout)
  4. Strict admin-only authorization (401/403)
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone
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
from tests.test_admin_intelligence import AdminIntelTestDB  # noqa: E402
from tests.test_resume_platform import InMemoryCollection  # noqa: E402


class AdminSystemTestDB(AdminIntelTestDB):
    def __init__(self):
        super().__init__()
        self.admin_activity_logs = InMemoryCollection()
        self.admin_settings = InMemoryCollection()
        self.admin_settings_history = InMemoryCollection()
        self.user_sessions = InMemoryCollection()


@pytest_asyncio.fixture
async def sys_env():
    db = AdminSystemTestDB()
    app.dependency_overrides[get_database] = lambda: db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client, db
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_stage4_system_control_end_to_end(sys_env):
    client, db = sys_env
    now = datetime.now(timezone.utc)

    adm_res = await db.users.insert_one({
        "full_name": "Sys Admin", "email": "sysadmin@bimba.test",
        "hashed_password": hash_password("AdminPass1!"), "role": "admin",
        "is_active": True, "is_verified": True, "created_at": now, "updated_at": now,
    })
    adm_hdr = {"Authorization": f"Bearer {create_access_token({'sub': str(adm_res.inserted_id)})}"}

    # Auth guards
    for ep in ("/api/admin/activity-logs", "/api/admin/settings", "/api/admin/security/overview", "/api/admin/security/sessions"):
        assert (await client.get(ep)).status_code in (401, 403)

    # Register student (tracked session + activity log)
    reg = await client.post("/api/v1/auth/register", json={
        "full_name": "Kiran Student", "email": "kiran@bbh.edu", "password": "Password123",
    })
    assert reg.status_code == 201
    stu_token = reg.json()["access_token"]
    stu_hdr = {"Authorization": f"Bearer {stu_token}"}

    # Student blocked from Stage 4 admin routes
    for ep in ("/api/admin/activity-logs", "/api/admin/settings", "/api/admin/security/overview"):
        assert (await client.get(ep, headers=stu_hdr)).status_code == 403

    # Sessions list contains real tracked student session
    sessions = (await client.get("/api/admin/security/sessions", headers=adm_hdr)).json()
    assert sessions["total"] == 1
    assert sessions["items"][0]["user_email"] == "kiran@bbh.edu"
    sess_jti = sessions["items"][0]["id"]

    # Revoke student session -> student JWT immediately rejected with 401
    rev = await client.delete(f"/api/admin/security/sessions/{sess_jti}", headers=adm_hdr)
    assert rev.status_code == 200
    assert (await client.get("/api/v1/auth/me", headers=stu_hdr)).status_code == 401

    # Login creates a fresh tracked session, then logout revokes it
    lgn = await client.post("/api/v1/auth/login", json={"email": "kiran@bbh.edu", "password": "Password123"})
    assert lgn.status_code == 200
    new_hdr = {"Authorization": f"Bearer {lgn.json()['access_token']}"}
    assert (await client.post("/api/v1/auth/logout", headers=new_hdr)).status_code == 200
    assert (await client.get("/api/v1/auth/me", headers=new_hdr)).status_code == 401

    # Settings: persist & enforce password policy + registration toggle
    upd = await client.patch("/api/admin/settings", headers=adm_hdr, json={
        "general": {"app_name": "BIMBA AI 2.0", "support_email": "ops@bimba.ai"},
        "platform": {"student_registration_enabled": True, "max_resume_upload_mb": 12},
        "security": {"min_password_length": 10, "require_uppercase": True, "require_number": True, "max_failed_login_attempts": 3, "lockout_minutes": 15, "token_expire_minutes": 720},
        "change_note": "Hardened password & lockout policy",
    })
    assert upd.status_code == 200
    assert upd.json()["general"]["app_name"] == "BIMBA AI 2.0"

    # Public platform status exposes safe flags only (no secrets)
    pub = await client.get("/api/platform/status")
    assert pub.status_code == 200
    assert pub.json()["app_name"] == "BIMBA AI 2.0"
    assert "api_key" not in pub.text.lower()

    # Password policy enforced on register
    weak_reg = await client.post("/api/v1/auth/register", json={
        "full_name": "Weak Pw User", "email": "weak@bbh.edu", "password": "password",
    })
    assert weak_reg.status_code == 400

    # Disable registration -> enforced immediately (403)
    await client.patch("/api/admin/settings", headers=adm_hdr, json={
        "platform": {"student_registration_enabled": False},
        "change_note": "Pause signups",
    })
    blocked_reg = await client.post("/api/v1/auth/register", json={
        "full_name": "Blocked User", "email": "blocked@bbh.edu", "password": "StrongPassword123",
    })
    assert blocked_reg.status_code == 403

    # Settings history recorded
    hist = (await client.get("/api/admin/settings/history", headers=adm_hdr)).json()
    assert hist["total"] == 2

    # Lockout after 3 failed login attempts
    for _ in range(3):
        bad = await client.post("/api/v1/auth/login", json={"email": "kiran@bbh.edu", "password": "WrongPassword!"})
        assert bad.status_code == 401
    locked = await client.post("/api/v1/auth/login", json={"email": "kiran@bbh.edu", "password": "Password123"})
    assert locked.status_code == 429

    # Activity logs & stats contain real events (zero passwords/tokens)
    act_stats = (await client.get("/api/admin/activity-logs/statistics", headers=adm_hdr)).json()
    assert act_stats["total_activities"] >= 6
    assert act_stats["security_events"] >= 4
    acts = (await client.get("/api/admin/activity-logs?page_size=20", headers=adm_hdr)).json()
    assert "hashed_password" not in str(acts).lower()
    assert "password123" not in str(acts).lower()

    # Security overview & repeated failure detection
    sec_ov = (await client.get("/api/admin/security/overview", headers=adm_hdr)).json()
    assert sec_ov["recent_login_failures_24h"] >= 3
    lgn_act = (await client.get("/api/admin/security/login-activity", headers=adm_hdr)).json()
    assert len(lgn_act["repeated_failure_accounts"]) == 1
    assert lgn_act["repeated_failure_accounts"][0]["identifier"] == "kiran@bbh.edu"
