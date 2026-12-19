"""
backend/tests/test_admin_management.py
--------------------------------------
Comprehensive backend tests for Stage 2 Admin Management modules:
  1. User Management (stats, search, filters, detail, edit, activate/deactivate/suspend/restore, self-lock guard, zero password exposure)
  2. Placement Management (overview, colleges, verify/toggle, officers, drives, activities, statistics, zero RBAC overwrite)
  3. Resume Management (stats/analytics, filters, detail, history, access check, safe retry preserving original file)
  4. Strict backend authorization (student & non-admin placement officer rejected 403)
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
from tests.test_admin_portal import AdminTestDB  # noqa: E402
from tests.test_resume_platform import InMemoryCollection  # noqa: E402


class AdminMgmtTestDB(AdminTestDB):
    def __init__(self):
        super().__init__()
        self.admin_audit_logs = InMemoryCollection()
        self.admin_colleges = InMemoryCollection()
        self.placement_drive_registrations = InMemoryCollection()
        self.placement_interviews = InMemoryCollection()


@pytest_asyncio.fixture
async def mgmt_env():
    db = AdminMgmtTestDB()
    app.dependency_overrides[get_database] = lambda: db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client, db
    app.dependency_overrides.clear()


async def _mk_user(db, *, name, email, role="student", college_id="", college_name="", department="", usn="", year="", is_verified=False, is_active=True, created_at=None):
    now = created_at or datetime.now(timezone.utc)
    res = await db.users.insert_one({
        "full_name": name,
        "email": email,
        "hashed_password": hash_password("SecretPass123!"),
        "role": role,
        "college_id": college_id,
        "college_name": college_name,
        "is_active": is_active,
        "is_verified": is_verified,
        "created_at": now,
        "updated_at": now,
    })
    uid = str(res.inserted_id)
    await db.user_profiles.insert_one({
        "user_id": uid,
        "usn": usn,
        "department": department,
        "program": department,
        "college": college_name,
        "college_id": college_id,
        "academic_year": year,
        "phone": "+91-9876543210",
        "created_at": now,
        "updated_at": now,
    })
    return uid


@pytest.mark.asyncio
async def test_stage2_management_auth_and_end_to_end(mgmt_env):
    client, db = mgmt_env
    now = datetime.now(timezone.utc)

    admin_id = await _mk_user(db, name="Root Admin", email="root@bimba.test", role="admin", is_verified=True)
    stu_id = await _mk_user(
        db,
        name="Ananya Bhat",
        email="ananya@bbh.edu",
        role="student",
        college_id="bbhegde",
        college_name="Dr. B. B. Hegde College",
        department="BCA",
        usn="4BB23BCA01",
        year="2025-26",
        is_verified=True,
    )
    stu2_id = await _mk_user(
        db,
        name="Vikram Joshi",
        email="vikram@bbh.edu",
        role="student",
        college_id="bbhegde",
        college_name="Dr. B. B. Hegde College",
        department="BBA",
        usn="4BB23BBA05",
        year="2024-25",
        is_active=False,
    )
    off_id = await _mk_user(
        db,
        name="Prof. Kulkarni",
        email="tpo@bbh.edu",
        role="placement_officer",
        college_id="bbhegde",
        college_name="Dr. B. B. Hegde College",
        department="Placement Cell",
    )

    adm_hdr = {"Authorization": f"Bearer {create_access_token({'sub': admin_id})}"}
    stu_hdr = {"Authorization": f"Bearer {create_access_token({'sub': stu_id})}"}
    off_hdr = {"Authorization": f"Bearer {create_access_token({'sub': off_id})}"}

    # ── Auth Guards ──
    for ep in ("/api/admin/users", "/api/admin/placement/overview", "/api/admin/resumes"):
        assert (await client.get(ep)).status_code in (401, 403)
        assert (await client.get(ep, headers=stu_hdr)).status_code == 403
        assert (await client.get(ep, headers=off_hdr)).status_code == 403

    # ── User Management ──
    u_stats = (await client.get("/api/admin/users/statistics", headers=adm_hdr)).json()
    assert u_stats["total_users"] == 4
    assert u_stats["verified_users"] == 2
    assert u_stats["inactive_users"] == 1

    u_list = (await client.get("/api/admin/users?search=4BB23BCA01&department=BCA", headers=adm_hdr)).json()
    assert u_list["total"] == 1
    assert u_list["items"][0]["full_name"] == "Ananya Bhat"
    assert "hashed_password" not in str(u_list).lower()

    # Detail + Edit
    u_det = await client.get(f"/api/admin/users/{stu_id}", headers=adm_hdr)
    assert u_det.status_code == 200
    assert "hashed_password" not in u_det.text.lower()

    u_upd = await client.patch(f"/api/admin/users/{stu_id}", headers=adm_hdr, json={"department": "MCA", "academic_year": "2026-27"})
    assert u_upd.status_code == 200
    assert u_upd.json()["department"] == "MCA"

    # Suspend -> Restore
    susp = await client.patch(f"/api/admin/users/{stu_id}/status", headers=adm_hdr, json={"action": "suspend", "reason": "Policy review"})
    assert susp.status_code == 200
    assert susp.json()["account_status"] == "suspended"
    assert susp.json()["is_active"] is False

    # Suspended user JWT is immediately rejected
    assert (await client.get("/api/v1/auth/me", headers=stu_hdr)).status_code == 403

    rest = await client.patch(f"/api/admin/users/{stu_id}/status", headers=adm_hdr, json={"action": "restore", "reason": "Resolved"})
    assert rest.status_code == 200
    assert rest.json()["account_status"] == "active"

    # Admin cannot suspend self
    self_susp = await client.patch(f"/api/admin/users/{admin_id}/status", headers=adm_hdr, json={"action": "suspend"})
    assert self_susp.status_code == 400

    # ── Placement Management ──
    await db.placement_settings.insert_one({"college_id": "bbhegde", "college_name": "Dr. B. B. Hegde College", "college_address": "Kundapura", "created_at": now - timedelta(days=30)})
    await db.companies.insert_one({"name": "Infosys", "college_id": "bbhegde", "college_name": "Dr. B. B. Hegde College", "industry": "IT", "created_at": now})
    d_res = await db.placement_drives.insert_one({"title": "Infosys 2026 Drive", "company_name": "Infosys", "college_id": "bbhegde", "college_name": "Dr. B. B. Hegde College", "academic_year": "2025-26", "status": "Upcoming", "created_at": now})
    did = str(d_res.inserted_id)
    await db.placement_drive_registrations.insert_one({"drive_id": did, "student_id": stu_id, "application_status": "Registered"})
    await db.placement_offers.insert_one({"drive_id": did, "student_id": stu_id, "college_id": "bbhegde", "college_name": "Dr. B. B. Hegde College", "academic_year": "2025-26"})

    p_ov = (await client.get("/api/admin/placement/overview", headers=adm_hdr)).json()
    assert p_ov["total_colleges"] == 1
    assert p_ov["total_placement_officers"] == 1
    assert p_ov["total_placement_drives"] == 1
    assert p_ov["total_companies"] == 1
    assert p_ov["total_student_registrations"] == 1
    assert p_ov["total_placement_offers"] == 1

    # Verify college
    col_upd = await client.patch("/api/admin/placement/colleges/bbhegde/status", headers=adm_hdr, json={"verification_status": "verified", "is_active": True})
    assert col_upd.status_code == 200
    assert col_upd.json()["verification_status"] == "verified"

    # Officer list & toggle without modifying permissions
    offs = (await client.get("/api/admin/placement/officers?search=kulkarni", headers=adm_hdr)).json()
    assert offs["total"] == 1
    off_tog = await client.patch(f"/api/admin/placement/officers/{off_id}/status", headers=adm_hdr, json={"is_active": False, "reason": "Audit"})
    assert off_tog.status_code == 200
    assert off_tog.json()["is_active"] is False

    # Placement stats & activities
    p_stats = (await client.get("/api/admin/placement/statistics", headers=adm_hdr)).json()
    assert len(p_stats["college_activity"]) == 1
    assert len(p_stats["drives_by_year"]) == 1
    p_acts = (await client.get("/api/admin/placement/activities", headers=adm_hdr)).json()
    assert p_acts["total"] >= 2

    # ── Resume Management ──
    r1 = await db.resumes.insert_one({
        "user_id": stu_id,
        "title": "Ananya SWE Resume",
        "source_type": "uploaded",
        "processing_status": "completed",
        "phase2_status": "completed",
        "latest_ats_score": 84.5,
        "original_resume": {"original_filename": "ananya_cv.pdf", "file_type": "application/pdf", "file_size": 245000, "storage_url": "https://res.cloudinary.com/demo/raw/upload/ananya_cv.pdf"},
        "created_at": now - timedelta(days=2),
        "updated_at": now - timedelta(days=2),
    })
    r2 = await db.resumes.insert_one({
        "user_id": stu2_id,
        "title": "Vikram Resume",
        "source_type": "uploaded",
        "processing_status": "failed",
        "phase2_status": "failed",
        "phase2_error": "Upstream API error ?key=SECRET123",
        "original_text": "IMMUTABLE ORIGINAL TEXT",
        "original_resume": {"original_filename": "vikram.docx", "file_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "file_size": 120000},
        "created_at": now - timedelta(days=1),
        "updated_at": now - timedelta(days=1),
    })
    r1_id, r2_id = str(r1.inserted_id), str(r2.inserted_id)

    r_stats = (await client.get("/api/admin/resumes/statistics", headers=adm_hdr)).json()
    assert r_stats["summary"]["total_uploaded"] == 2
    assert r_stats["summary"]["successfully_processed"] == 1
    assert r_stats["summary"]["failed_processing"] == 1

    # Filter by PDF
    r_pdf = (await client.get("/api/admin/resumes?file_format=PDF", headers=adm_hdr)).json()
    assert r_pdf["total"] == 1
    assert r_pdf["items"][0]["ats_score"] == 84.5

    # Detail sanitizes error message (never leaks ?key=)
    r2_det = (await client.get(f"/api/admin/resumes/{r2_id}", headers=adm_hdr)).json()
    assert "SECRET123" not in r2_det["error_message"]
    assert r2_det["can_retry"] is True
    assert r2_det["ats_score"] is None

    # Access URL check
    acc = (await client.get(f"/api/admin/resumes/{r1_id}/access", headers=adm_hdr)).json()
    assert acc["available"] is True
    assert acc["url"].startswith("https://")

    # Retry failed resume preserves original text & rejects retrying completed resume
    retry_ok = await client.post(f"/api/admin/resumes/{r2_id}/retry", headers=adm_hdr)
    assert retry_ok.status_code == 200
    assert retry_ok.json()["processing_status"] == "queued_for_retry"
    reloaded = await db.resumes.find_one({"_id": r2.inserted_id})
    assert reloaded["original_text"] == "IMMUTABLE ORIGINAL TEXT"

    retry_bad = await client.post(f"/api/admin/resumes/{r1_id}/retry", headers=adm_hdr)
    assert retry_bad.status_code == 400

    # History includes admin retry record
    hist = (await client.get(f"/api/admin/resumes/{r2_id}/history", headers=adm_hdr)).json()
    assert len(hist["retry_history"]) == 1
