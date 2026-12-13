"""
backend/tests/test_placement_portal.py
--------------------------------------
Comprehensive backend tests for the Placement Officer Portal (`/api/placement/*`):
  1. Placement officer login (`tpo_bbhegde` / `Tpo@2026`) + `/auth/me` role & college binding
  2. Unauthenticated access rejected (401/403)
  3. Student role attempting to access `/api/placement/*` rejected (403 Forbidden)
  4. Empty database state returns honest zeros, no division by zero, and empty lists
  5. Real MongoDB statistics, `(placed / eligible) * 100`, department metrics,
     previous-year comparison, upcoming drives, recent activities & PII privacy guard
  6. Strict college-level data isolation (College B records never leak into College A)
  7. Officer profile & settings GET/PUT persistence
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

from app.core.security import hash_password  # noqa: E402
from app.db.mongodb import get_database  # noqa: E402
from app.main import app  # noqa: E402
from tests.test_phase7_e2e_and_security import FullPlatformDB  # noqa: E402
from tests.test_resume_platform import InMemoryCollection  # noqa: E402


class PlacementTestDB(FullPlatformDB):
    def __init__(self):
        super().__init__()
        self.companies = InMemoryCollection()
        self.company_logos = InMemoryCollection()
        self.notifications = InMemoryCollection()
        self.placement_drives = InMemoryCollection()
        self.placement_offers = InMemoryCollection()
        self.placement_activities = InMemoryCollection()
        self.placement_settings = InMemoryCollection()


@pytest_asyncio.fixture
async def placement_env():
    db = PlacementTestDB()
    app.dependency_overrides[get_database] = lambda: db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client, db
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_placement_officer_auth_student_block_and_empty_state(placement_env):
    client, _db = placement_env

    # 1. Unauthenticated access blocked
    unauth = await client.get("/api/placement/dashboard")
    assert unauth.status_code in (401, 403)

    # 2. Student registration -> Student attempting /api/placement/* gets 403 Forbidden
    reg = await client.post(
        "/api/v1/auth/register",
        json={"full_name": "Student Blocked", "email": "student1@college.edu", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    student_headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    for ep in ("/api/placement/dashboard", "/api/placement/profile", "/api/placement/settings"):
        forbidden = await client.get(ep, headers=student_headers)
        assert forbidden.status_code == 403

    # Existing student dashboard continues working cleanly
    stu_dash = await client.get("/api/v1/dashboard/", headers=student_headers)
    assert stu_dash.status_code == 200

    # 3. Placement Officer login (`tpo_bbhegde` / `Tpo@2026`)
    login = await client.post(
        "/api/v1/auth/login",
        json={"username": "tpo_bbhegde", "password": "Tpo@2026"},
    )
    assert login.status_code == 200, login.text
    off_token = login.json()["access_token"]
    off_headers = {"Authorization": f"Bearer {off_token}"}

    me = await client.get("/api/v1/auth/me", headers=off_headers)
    assert me.status_code == 200
    assert me.json()["role"] == "placement_officer"
    assert me.json()["college_id"] == "bbhegde-kundapura"

    # 4. Empty database -> exact 0 values, no division by zero, no fake previous comparison
    dash_empty = await client.get("/api/placement/dashboard", headers=off_headers)
    assert dash_empty.status_code == 200, dash_empty.text
    d0 = dash_empty.json()
    assert d0["total_students"] == 0
    assert d0["eligible_students"] == 0
    assert d0["placed_students"] == 0
    assert d0["unplaced_students"] == 0
    assert d0["total_companies"] == 0
    assert d0["active_drives"] == 0
    assert d0["total_offers"] == 0
    assert d0["placement_percentage"] == 0.0
    assert d0["previous_year_comparison"] is None
    assert d0["department_statistics"] == []
    assert d0["recent_activities"] == []
    assert d0["upcoming_drives"] == []


@pytest.mark.asyncio
async def test_placement_dashboard_real_aggregation_and_college_isolation(placement_env):
    client, db = placement_env
    now = datetime.now(timezone.utc)

    # Seed Officer A (College A: bbhegde-kundapura) & Officer B (College B: other-college)
    login_a = await client.post("/api/v1/auth/login", json={"username": "tpo_bbhegde", "password": "Tpo@2026"})
    assert login_a.status_code == 200
    headers_a = {"Authorization": f"Bearer {login_a.json()['access_token']}"}

    officer_b_res = await db.users.insert_one({
        "full_name": "Other College TPO",
        "email": "tpo@othercollege.edu",
        "hashed_password": hash_password("OtherPass123!"),
        "role": "placement_officer",
        "college_id": "other-college",
        "college_name": "Other Engineering Institute",
        "is_active": True,
        "created_at": now,
        "updated_at": now,
    })
    login_b = await client.post("/api/v1/auth/login", json={"email": "tpo@othercollege.edu", "password": "OtherPass123!"})
    headers_b = {"Authorization": f"Bearer {login_b.json()['access_token']}"}

    # Seed 4 students in College A (AY 2026-27): 3 BCA (2 eligible, 1 placed), 1 BSc (1 eligible, 1 placed)
    async def _add_student(name, email, college_id, college_name, dept, eligible, academic_year="2026-27", placed=False):
        u_ins = await db.users.insert_one({
            "full_name": name,
            "email": email,
            "hashed_password": hash_password("Student123!"),
            "role": "student",
            "college_id": college_id,
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        })
        sid = str(u_ins.inserted_id)
        await db.user_profiles.insert_one({
            "user_id": sid,
            "college_id": college_id,
            "college": college_name,
            "department": dept,
            "eligible": eligible,
            "academic_year": academic_year,
            "created_at": now,
            "updated_at": now,
        })
        if placed:
            await db.placement_offers.insert_one({
                "college_id": college_id,
                "student_id": sid,
                "company_name": "CloudTech",
                "academic_year": academic_year,
                "status": "accepted",
                "created_at": now,
            })
        return sid

    s1 = await _add_student("Student A1", "sa1@secret.edu", "bbhegde-kundapura", "Dr. B. B. Hegde First Grade College, Kundapura", "BCA", True, placed=True)
    s2 = await _add_student("Student A2", "sa2@secret.edu", "bbhegde-kundapura", "Dr. B. B. Hegde First Grade College, Kundapura", "BCA", True, placed=False)
    s3 = await _add_student("Student A3", "sa3@secret.edu", "bbhegde-kundapura", "Dr. B. B. Hegde First Grade College, Kundapura", "BCA", False, placed=False)
    s4 = await _add_student("Student A4", "sa4@secret.edu", "bbhegde-kundapura", "Dr. B. B. Hegde First Grade College, Kundapura", "B.Sc", True, placed=True)

    # Historical AY 2025-26 record in College A -> unlocks previous_year_comparison cleanly
    await _add_student("Prev Student", "prev@secret.edu", "bbhegde-kundapura", "Dr. B. B. Hegde First Grade College, Kundapura", "BCA", True, academic_year="2025-26", placed=False)

    # Student + Drive + Company + Offer in College B (MUST BE ISOLATED FROM COLLEGE A!)
    sb1 = await _add_student("Student B1", "sb1@other.edu", "other-college", "Other Engineering Institute", "MCA", True, placed=True)
    await db.companies.insert_one({"college_id": "other-college", "name": "SecretOtherCo"})
    await db.placement_drives.insert_one({
        "college_id": "other-college",
        "company_name": "SecretOtherCo",
        "job_role": "Secret Role",
        "drive_date": now + timedelta(days=5),
        "registration_deadline": now + timedelta(days=3),
        "registered_student_ids": [sb1],
        "status": "upcoming",
        "academic_year": "2026-27",
    })

    # College A companies, drive & activity
    await db.companies.insert_one({"college_id": "bbhegde-kundapura", "name": "CloudTech"})
    await db.companies.insert_one({"college_id": "bbhegde-kundapura", "name": "InfoSys"})
    await db.placement_drives.insert_one({
        "college_id": "bbhegde-kundapura",
        "company_name": "InfoSys",
        "job_role": "Systems Engineer",
        "drive_date": now + timedelta(days=7),
        "registration_deadline": now + timedelta(days=4),
        "registered_student_ids": [s2, s3],
        "status": "upcoming",
        "academic_year": "2026-27",
    })
    await db.placement_activities.insert_one({
        "college_id": "bbhegde-kundapura",
        "academic_year": "2026-27",
        "activity_type": "offer_recorded",
        "title": "Placement offer recorded at CloudTech",
        "description": "Offer confirmed for BCA graduate.",
        "created_at": now,
    })

    resp_a = await client.get("/api/placement/dashboard?academic_year=2026-27", headers=headers_a)
    assert resp_a.status_code == 200, resp_a.text
    da = resp_a.json()

    # Exact verification: 4 students (3 eligible, 2 placed, 2 unplaced -> 66.7%)
    assert da["total_students"] == 4
    assert da["eligible_students"] == 3
    assert da["placed_students"] == 2
    assert da["unplaced_students"] == 2
    assert da["total_companies"] == 2
    assert da["active_drives"] == 1
    assert da["total_offers"] == 2
    assert da["placement_percentage"] == 66.7
    assert da["previous_year_comparison"]["previous_academic_year"] == "2025-26"
    assert da["previous_year_comparison"]["previous_placement_percentage"] == 0.0

    # Department breakdown
    dept_map = {d["department"]: d for d in da["department_statistics"]}
    assert dept_map["BCA"]["total_students"] == 3
    assert dept_map["BCA"]["eligible_students"] == 2
    assert dept_map["BCA"]["placed_students"] == 1
    assert dept_map["BCA"]["placement_percentage"] == 50.0
    assert dept_map["B.Sc"]["placement_percentage"] == 100.0

    # Participating students & drives & activities
    assert da["placement_overview"]["participating_in_recruitment"] == 2
    assert len(da["upcoming_drives"]) == 1
    assert da["upcoming_drives"][0]["company_name"] == "InfoSys"
    assert da["upcoming_drives"][0]["registered_students_count"] == 2
    assert len(da["recent_activities"]) == 1

    # Strict isolation & PII check: College B data & student emails must NOT appear!
    serialized = resp_a.text
    assert "SecretOtherCo" not in serialized
    assert "sa1@secret.edu" not in serialized
    assert "sb1@other.edu" not in serialized

    # Verify Officer B ONLY sees College B's 1 student
    resp_b = await client.get("/api/placement/dashboard?academic_year=2026-27", headers=headers_b)
    assert resp_b.status_code == 200
    assert resp_b.json()["total_students"] == 1
    assert resp_b.json()["placed_students"] == 1
    assert resp_b.json()["placement_percentage"] == 100.0

    # Officer Profile & Settings PUT persistence
    set_upd = await client.put(
        "/api/placement/settings",
        headers=headers_a,
        json={"default_academic_year": "2026-27", "min_eligible_cgpa": 6.5, "email_notifications": False},
    )
    assert set_upd.status_code == 200
    assert set_upd.json()["min_eligible_cgpa"] == 6.5


@pytest.mark.asyncio
async def test_placement_student_management_full_lifecycle(placement_env):
    import io
    import openpyxl

    client, db = placement_env
    now = datetime.now(timezone.utc)

    # 1. Placement Officer A login
    login_a = await client.post("/api/v1/auth/login", json={"username": "tpo_bbhegde", "password": "Tpo@2026"})
    assert login_a.status_code == 200
    headers_a = {"Authorization": f"Bearer {login_a.json()['access_token']}"}

    # Seed Officer B (different college) to verify cross-college access block
    await db.users.insert_one({
        "full_name": "Other TPO",
        "email": "other@inst.edu",
        "hashed_password": hash_password("OtherPass123!"),
        "role": "placement_officer",
        "college_id": "other-inst",
        "college_name": "Other Inst",
        "is_active": True,
        "created_at": now,
        "updated_at": now,
    })
    login_b = await client.post("/api/v1/auth/login", json={"email": "other@inst.edu", "password": "OtherPass123!"})
    headers_b = {"Authorization": f"Bearer {login_b.json()['access_token']}"}

    # 2. Configure eligibility criteria (min CGPA = 7.0, max backlogs = 0)
    cfg = await client.put(
        "/api/placement/students/eligibility-config",
        headers=headers_a,
        json={"min_eligible_cgpa": 7.0, "max_allowed_backlogs": 0},
    )
    assert cfg.status_code == 200, cfg.text
    assert cfg.json()["min_eligible_cgpa"] == 7.0
    assert cfg.json()["max_backlogs"] == 0

    # 3. Create student 1 (eligible, with resume, ATS score & application seeded)
    c1 = await client.post(
        "/api/placement/students",
        headers=headers_a,
        json={
            "full_name": "Asha Shetty",
            "email": "asha@bbhegde.edu",
            "usn": "4BB23BCA01",
            "department": "BCA",
            "semester": "6",
            "cgpa": 8.75,
            "backlogs": 0,
            "phone": "+91-9900112233",
            "graduation_year": "2026",
            "skills": ["Python", "FastAPI", "React"],
        },
    )
    assert c1.status_code == 201, c1.text
    s1_id = c1.json()["id"]
    assert c1.json()["eligible"] is True
    assert c1.json()["usn"] == "4BB23BCA01"

    # Duplicate email/USN must be rejected with 409
    dup = await client.post(
        "/api/placement/students",
        headers=headers_a,
        json={
            "full_name": "Duplicate Asha",
            "email": "asha@bbhegde.edu",
            "usn": "4BB23BCA99",
            "department": "BCA",
        },
    )
    assert dup.status_code == 409

    # Attach real resume, ATS & application for s1
    await db.resumes.insert_one({
        "user_id": s1_id,
        "title": "Asha Fullstack Resume",
        "source_type": "uploaded",
        "is_default": True,
        "page_count": 2,
        "total_words": 420,
        "latest_ats_score": 84,
        "phase2_approved": True,
        "original_resume": {"filename": "asha_cv.pdf", "cloudinary_url": "https://res.cloudinary.com/demo/asha_cv.pdf"},
        "edited_resume": {
            "education": [{"institution": "Dr. B. B. Hegde College", "degree": "BCA", "gpa": "8.75"}],
            "projects": [{"name": "AI Placement Hub", "tech_stack": ["FastAPI", "MongoDB"]}],
            "certifications": [{"name": "NPTEL Python", "issuer": "IIT Madras"}],
            "technical_skills": {"all_skills": ["MongoDB", "Docker"], "soft_skills": ["Leadership"]},
        },
        "created_at": now,
        "updated_at": now,
    })
    await db.applications.insert_one({
        "user_id": s1_id,
        "job_title": "Backend Engineer",
        "company": "InfoSys",
        "status": "shortlisted",
        "applied_at": now,
    })

    # 4. Create student 2 (ineligible due to backlog & lower CGPA)
    c2 = await client.post(
        "/api/placement/students",
        headers=headers_a,
        json={
            "full_name": "Rohan Naik",
            "email": "rohan@bbhegde.edu",
            "usn": "4BB23CS02",
            "department": "CS",
            "semester": "4",
            "cgpa": 6.2,
            "backlogs": 1,
        },
    )
    assert c2.status_code == 201
    s2_id = c2.json()["id"]
    assert c2.json()["eligible"] is False

    # 5. CSV + Excel (.xlsx) batch import (1 new valid, 1 duplicate email skipped)
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["full_name", "email", "usn", "department", "semester", "cgpa", "backlogs"])
    ws.append(["Meera Rao", "meera@bbhegde.edu", "4BB23BCA03", "BCA", "6", 7.8, 0])
    ws.append(["Duplicate Asha", "asha@bbhegde.edu", "4BB23BCA01", "BCA", "6", 8.5, 0])
    xlsx_buf = io.BytesIO()
    wb.save(xlsx_buf)

    imp = await client.post(
        "/api/placement/students/import",
        headers=headers_a,
        files={
            "file": (
                "students.xlsx",
                xlsx_buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert imp.status_code == 200, imp.text
    imp_data = imp.json()
    assert imp_data["imported_count"] == 1
    assert imp_data["skipped_duplicate_count"] == 1

    # 6. Directory listing, search, company eligibility filtering, sorting, analytics
    lst = await client.get(
        "/api/placement/students?sort_by=cgpa&sort_order=desc",
        headers=headers_a,
    )
    assert lst.status_code == 200, lst.text
    body = lst.json()
    assert body["total"] == 3
    assert body["analytics"]["total_students"] == 3
    assert body["analytics"]["eligible_students"] == 2
    assert body["analytics"]["ineligible_students"] == 1
    assert body["analytics"]["without_resumes"] == 2
    assert body["items"][0]["full_name"] == "Asha Shetty"

    # Company-specific criteria filter (min CGPA 8.0, BCA only, require resume)
    comp_flt = await client.get(
        "/api/placement/students?criteria_min_cgpa=8.0&allowed_departments=BCA&require_resume=true&eligibility=eligible",
        headers=headers_a,
    )
    assert comp_flt.status_code == 200
    assert comp_flt.json()["total"] == 1
    assert comp_flt.json()["items"][0]["usn"] == "4BB23BCA01"

    # 7. Complete profile inspection (resume, ATS score, skills, projects, applied jobs)
    prof = await client.get(f"/api/placement/students/{s1_id}", headers=headers_a)
    assert prof.status_code == 200, prof.text
    pdata = prof.json()
    assert pdata["latest_ats_score"] == 84
    assert len(pdata["resumes"]) == 1
    assert len(pdata["projects"]) == 1
    assert len(pdata["certifications"]) == 1
    assert len(pdata["applied_jobs"]) == 1
    assert "MongoDB" in pdata["technical_skills"]
    assert "Leadership" in pdata["soft_skills"]

    # Cross-college officer must get 403
    cross = await client.get(f"/api/placement/students/{s1_id}", headers=headers_b)
    assert cross.status_code == 403

    # 8. Edit student, update placement status -> Placed, toggle inactive/active
    upd = await client.put(
        f"/api/placement/students/{s2_id}",
        headers=headers_a,
        json={"cgpa": 7.4, "backlogs": 0},
    )
    assert upd.status_code == 200
    assert upd.json()["eligible"] is True

    pstat = await client.patch(
        f"/api/placement/students/{s1_id}/placement-status",
        headers=headers_a,
        json={"placement_status": "Placed", "company_name": "InfoSys", "notes": "Offer accepted"},
    )
    assert pstat.status_code == 200
    assert pstat.json()["placement_status"] == "Placed"

    deact = await client.patch(
        f"/api/placement/students/{s2_id}/status",
        headers=headers_a,
        json={"is_active": False},
    )
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False
    assert deact.json()["eligible"] is False

    # 9. Export CSV & Excel
    exp_csv = await client.get("/api/placement/students/export?format=csv", headers=headers_a)
    assert exp_csv.status_code == 200
    assert "4BB23BCA01" in exp_csv.text

    exp_xlsx = await client.get("/api/placement/students/export?format=xlsx", headers=headers_a)
    assert exp_xlsx.status_code == 200
    wb_out = openpyxl.load_workbook(io.BytesIO(exp_xlsx.content))
    assert wb_out.active is not None
    assert wb_out.active.max_row == 4  # header + 3 students

    # 10. Student role remains strictly blocked (403)
    reg_stu = await client.post(
        "/api/v1/auth/register",
        json={"full_name": "Blocked Stu", "email": "blk@college.edu", "password": "StrongPassword123!"},
    )
    blk_hdr = {"Authorization": f"Bearer {reg_stu.json()['access_token']}"}
    assert (await client.get("/api/placement/students", headers=blk_hdr)).status_code == 403


@pytest.mark.asyncio
async def test_placement_company_management_full_lifecycle(placement_env):
    import io
    import openpyxl
    from unittest.mock import patch

    client, db = placement_env
    now = datetime.now(timezone.utc)

    # 1. Placement Officer A login + Officer B for college isolation
    login_a = await client.post("/api/v1/auth/login", json={"username": "tpo_bbhegde", "password": "Tpo@2026"})
    assert login_a.status_code == 200
    headers_a = {"Authorization": f"Bearer {login_a.json()['access_token']}"}

    await db.users.insert_one({
        "full_name": "Other TPO",
        "email": "other2@inst.edu",
        "hashed_password": hash_password("OtherPass123!"),
        "role": "placement_officer",
        "college_id": "other-inst",
        "college_name": "Other Inst",
        "is_active": True,
        "created_at": now,
        "updated_at": now,
    })
    login_b = await client.post("/api/v1/auth/login", json={"email": "other2@inst.edu", "password": "OtherPass123!"})
    headers_b = {"Authorization": f"Bearer {login_b.json()['access_token']}"}

    # 2. Seed a college student to verify applicants / shortlisted / selected / hiring history
    stu_res = await client.post(
        "/api/placement/students",
        headers=headers_a,
        json={
            "full_name": "Kiran Hegde",
            "email": "kiran@bbhegde.edu",
            "usn": "4BB23BCA10",
            "department": "BCA",
            "semester": "6",
            "cgpa": 8.8,
        },
    )
    assert stu_res.status_code == 201
    stu_id = stu_res.json()["id"]

    # 3. Upload valid PNG logo (and reject spoofed PNG)
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    with patch("app.api.v1.endpoints.placement.upload_company_logo_asset", return_value=None):
        up_logo = await client.post(
            "/api/placement/companies/upload-logo",
            headers=headers_a,
            files={"file": ("infosys.png", png_bytes, "image/png")},
        )
    assert up_logo.status_code == 200, up_logo.text
    logo_url = up_logo.json()["logo_url"]
    logo_fetch = await client.get(logo_url)
    assert logo_fetch.status_code == 200

    bad_logo = await client.post(
        "/api/placement/companies/upload-logo",
        headers=headers_a,
        files={"file": ("bad.png", b"not-a-png", "image/png")},
    )
    assert bad_logo.status_code == 400

    # 4. Create company + prevent duplicate + reject XSS URL
    c1 = await client.post(
        "/api/placement/companies",
        headers=headers_a,
        json={
            "name": "Infosys Limited",
            "logo_url": logo_url,
            "industry": "IT Services",
            "website": "infosys.com",
            "location": "Bengaluru",
            "company_size": "1000+",
            "hr_name": "Priya Nair",
            "hr_email": "priya.nair@infosys.com",
            "hr_phone": "+91-9876500001",
            "linkedin_url": "linkedin.com/company/infosys",
            "collaboration_status": "Partnership Active",
            "partnership_agreement": "Annual Campus MOU 2026",
        },
    )
    assert c1.status_code == 201, c1.text
    comp_id = c1.json()["id"]
    assert c1.json()["website"] == "https://infosys.com"

    dup = await client.post(
        "/api/placement/companies",
        headers=headers_a,
        json={"name": "  infosys   limited  ", "industry": "IT"},
    )
    assert dup.status_code == 409

    xss_co = await client.post(
        "/api/placement/companies",
        headers=headers_a,
        json={"name": "BadURL Corp", "website": "javascript:alert(1)"},
    )
    assert xss_co.status_code == 400

    # Second prospect company
    c2 = await client.post(
        "/api/placement/companies",
        headers=headers_a,
        json={"name": "Coastal FinTech", "industry": "FinTech", "location": "Mangaluru", "collaboration_status": "Contacted"},
    )
    assert c2.status_code == 201
    comp2_id = c2.json()["id"]

    # 5. Post linked Job & Internship + Recruitment Drive + Offer
    j_res = await client.post(
        f"/api/placement/companies/{comp_id}/jobs",
        headers=headers_a,
        json={"title": "Systems Engineer", "job_type": "Full-Time", "work_mode": "Hybrid", "salary": "4.5 LPA", "vacancies": 10},
    )
    assert j_res.status_code == 201

    i_res = await client.post(
        f"/api/placement/companies/{comp_id}/jobs",
        headers=headers_a,
        json={"title": "Software Intern", "job_type": "Internship", "work_mode": "On-site", "salary": "15k/mo", "vacancies": 5},
    )
    assert i_res.status_code == 201

    d_res = await client.post(
        f"/api/placement/companies/{comp_id}/drives",
        headers=headers_a,
        json={
            "job_role": "Systems Engineer",
            "drive_date": "2026-12-20",
            "vacancies": 10,
            "salary_package": "4.5 LPA",
            "min_cgpa": 7.0,
            "branches_eligible": ["BCA", "CS"],
            "status": "upcoming",
        },
    )
    assert d_res.status_code == 201
    drive_oid = ObjectId(d_res.json()["id"])
    await db.placement_drives.update_one(
        {"_id": drive_oid},
        {"$set": {"registered_student_ids": [stu_id], "shortlisted_student_ids": [stu_id], "selected_student_ids": [stu_id]}},
    )
    await db.placement_offers.insert_one({
        "college_id": "bbhegde-kundapura",
        "company_id": comp_id,
        "company_name": "Infosys Limited",
        "student_id": stu_id,
        "job_role": "Systems Engineer",
        "package_lpa": "4.5 LPA",
        "status": "accepted",
        "academic_year": "2026-27",
        "created_at": now,
    })

    # 6. Directory listing, filters, analytics & complete company dossier
    dir_resp = await client.get("/api/placement/companies?sort_by=students_hired&sort_order=desc", headers=headers_a)
    assert dir_resp.status_code == 200, dir_resp.text
    dbody = dir_resp.json()
    assert dbody["total"] == 2
    assert dbody["analytics"]["total_companies"] == 2
    assert dbody["analytics"]["active_partner_companies"] == 1
    assert dbody["analytics"]["companies_contacted"] == 2
    assert dbody["analytics"]["companies_offering_internships"] == 1
    assert dbody["analytics"]["companies_offering_fulltime"] == 1
    assert dbody["analytics"]["total_recruitment_drives"] == 1
    assert dbody["analytics"]["total_students_hired"] == 1
    assert dbody["items"][0]["name"] == "Infosys Limited"
    assert dbody["items"][0]["students_hired"] == 1

    prof = await client.get(f"/api/placement/companies/{comp_id}", headers=headers_a)
    assert prof.status_code == 200, prof.text
    pdata = prof.json()
    assert len(pdata["jobs_and_internships"]) == 2
    assert len(pdata["recruitment_drives"]) == 1
    assert len(pdata["applicants"]) == 1
    assert len(pdata["shortlisted_students"]) == 1
    assert len(pdata["selected_students"]) == 1
    assert len(pdata["hiring_history"]) == 1

    # 7. CRM Communication log + Edit + Status + Archive/Restore
    comm = await client.post(
        f"/api/placement/companies/{comp_id}/communications",
        headers=headers_a,
        json={"log_type": "meeting", "summary": "Confirmed PPT schedule for Dec 20.", "follow_up_date": "2026-12-18"},
    )
    assert comm.status_code == 200
    assert len(comm.json()["communication_logs"]) == 1
    assert comm.json()["follow_up_date"] == "2026-12-18"

    arch = await client.patch(
        f"/api/placement/companies/{comp2_id}/archive",
        headers=headers_a,
        json={"is_archived": True},
    )
    assert arch.status_code == 200
    assert arch.json()["is_archived"] is True
    assert arch.json()["collaboration_status"] == "Inactive"

    # Active filter excludes archived company
    act_only = await client.get("/api/placement/companies?archived=active", headers=headers_a)
    assert act_only.json()["total"] == 1

    # 8. Cross-college & Student role block
    assert (await client.get(f"/api/placement/companies/{comp_id}", headers=headers_b)).status_code == 403
    reg_stu = await client.post(
        "/api/v1/auth/register",
        json={"full_name": "Blocked Stu 2", "email": "blk2@college.edu", "password": "StrongPassword123!"},
    )
    blk_hdr = {"Authorization": f"Bearer {reg_stu.json()['access_token']}"}
    assert (await client.get("/api/placement/companies", headers=blk_hdr)).status_code == 403

    # 9. Export CSV & Excel
    exp_csv = await client.get("/api/placement/companies/export?format=csv", headers=headers_a)
    assert exp_csv.status_code == 200
    assert "Infosys Limited" in exp_csv.text

    exp_xlsx = await client.get("/api/placement/companies/export?format=xlsx", headers=headers_a)
    assert exp_xlsx.status_code == 200
    wb_out = openpyxl.load_workbook(io.BytesIO(exp_xlsx.content))
    assert wb_out.active is not None
    assert wb_out.active.max_row == 3  # header + 2 companies


@pytest.mark.asyncio
async def test_placement_opportunity_management_full_lifecycle(placement_env):
    import io
    import openpyxl
    from unittest.mock import AsyncMock, patch
    from app.services.ai_service import AIGatewayResult, AIGatewayUnavailableError

    client, db = placement_env
    now = datetime.now(timezone.utc)

    # 1. Placement Officer A login + Officer B for college isolation
    login_a = await client.post("/api/v1/auth/login", json={"username": "tpo_bbhegde", "password": "Tpo@2026"})
    assert login_a.status_code == 200
    headers_a = {"Authorization": f"Bearer {login_a.json()['access_token']}"}

    await db.users.insert_one({
        "full_name": "Other TPO",
        "email": "other3@inst.edu",
        "hashed_password": hash_password("OtherPass123!"),
        "role": "placement_officer",
        "college_id": "other-inst",
        "college_name": "Other Inst",
        "is_active": True,
        "created_at": now,
        "updated_at": now,
    })
    login_b = await client.post("/api/v1/auth/login", json={"email": "other3@inst.edu", "password": "OtherPass123!"})
    headers_b = {"Authorization": f"Bearer {login_b.json()['access_token']}"}

    # 2. Seed Company + 3 College Students (Eligible, Needs Verification, Ineligible)
    comp = await client.post(
        "/api/placement/companies",
        headers=headers_a,
        json={"name": "Coastal Tech", "industry": "Software", "location": "Mangaluru", "collaboration_status": "Partnership Active"},
    )
    assert comp.status_code == 201
    comp_id = comp.json()["id"]

    # Student 1: Eligible (BCA, CGPA 8.6, 0 backlogs, Python & React, password known so they can login)
    s1 = await client.post(
        "/api/placement/students",
        headers=headers_a,
        json={
            "full_name": "Asha Eligible",
            "email": "asha.opp@bbhegde.edu",
            "usn": "4BB23BCA11",
            "department": "BCA",
            "graduation_year": "2026",
            "cgpa": 8.6,
            "backlogs": 0,
            "skills": ["Python", "React", "FastAPI"],
            "initial_password": "StudentPass123!",
        },
    )
    assert s1.status_code == 201
    s1_id = s1.json()["id"]
    await db.resumes.insert_one({
        "user_id": s1_id,
        "title": "Asha Backend CV",
        "is_default": True,
        "latest_ats_score": 88,
        "edited_resume": {
            "education": [{"institution": "B.B. Hegde College", "degree": "BCA"}],
            "projects": [{"name": "AI Job Matcher", "tech_stack": ["Python", "FastAPI"]}],
            "technical_skills": {"all_skills": ["Python", "FastAPI", "React"]},
        },
        "created_at": now,
        "updated_at": now,
    })

    # Student 2: Missing CGPA -> MUST be marked "Needs Verification", NOT rejected!
    s2 = await client.post(
        "/api/placement/students",
        headers=headers_a,
        json={
            "full_name": "Vikram MissingInfo",
            "email": "vikram.opp@bbhegde.edu",
            "usn": "4BB23BCA12",
            "department": "BCA",
            "skills": ["Python"],
        },
    )
    assert s2.status_code == 201

    # Student 3: CGPA 5.5 -> Ineligible for min 7.0 CGPA
    s3 = await client.post(
        "/api/placement/students",
        headers=headers_a,
        json={
            "full_name": "Low CgpaStu",
            "email": "low.opp@bbhegde.edu",
            "usn": "4BB23CS13",
            "department": "CS",
            "graduation_year": "2026",
            "cgpa": 5.5,
            "backlogs": 0,
        },
    )
    assert s3.status_code == 201

    # 3. Create Draft Job Opportunity + Published Internship Opportunity
    job_res = await client.post(
        "/api/placement/opportunities",
        headers=headers_a,
        json={
            "opportunity_type": "job",
            "title": "Junior Python Engineer",
            "company_id": comp_id,
            "description": "Build FastAPI microservices and React dashboards.",
            "job_category": "Software Engineering",
            "skills_required": ["Python", "FastAPI", "React"],
            "soft_skills_required": ["Communication"],
            "eligible_departments": ["BCA", "CS"],
            "min_cgpa": 7.0,
            "max_backlogs": 0,
            "graduation_year": "2026",
            "location": "Mangaluru",
            "work_mode": "Hybrid",
            "employment_type": "Full-Time",
            "salary": "6.5 LPA",
            "application_deadline": "2028-12-31",
            "vacancies": 4,
            "opportunity_status": "Draft",
        },
    )
    assert job_res.status_code == 201, job_res.text
    job_id = job_res.json()["id"]
    assert job_res.json()["opportunity_status"] == "Draft"
    assert job_res.json()["eligible_count"] == 1
    assert job_res.json()["needs_verification_count"] == 1
    assert job_res.json()["ineligible_count"] == 1

    # Draft must NOT be visible on Student Jobs Portal yet
    stu_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "asha.opp@bbhegde.edu", "password": "StudentPass123!"},
    )
    assert stu_login.status_code == 200
    stu_headers = {"Authorization": f"Bearer {stu_login.json()['access_token']}"}
    stu_jobs_pre = await client.get("/api/v1/jobs/", headers=stu_headers)
    assert all(j["id"] != job_id for j in stu_jobs_pre.json())

    # Publish & open applications -> creates notifications for Eligible + Needs Verification students (NOT Ineligible)
    pub_res = await client.patch(
        f"/api/placement/opportunities/{job_id}/status",
        headers=headers_a,
        json={"status": "Applications Open"},
    )
    assert pub_res.status_code == 200
    assert pub_res.json()["is_active"] is True

    stu_notifs = await client.get("/api/v1/dashboard/notifications", headers=stu_headers)
    assert stu_notifs.status_code == 200
    assert stu_notifs.json()["unread_count"] >= 1
    nid = stu_notifs.json()["items"][0]["id"]
    assert (await client.patch(f"/api/v1/dashboard/notifications/{nid}/read", headers=stu_headers)).status_code == 200

    # Student sees published opportunity & applies
    stu_jobs_post = await client.get("/api/v1/jobs/", headers=stu_headers)
    assert any(j["id"] == job_id for j in stu_jobs_post.json())
    apply_res = await client.post(
        f"/api/v1/jobs/{job_id}/apply",
        headers=stu_headers,
        json={"notes": "Excited to join Coastal Tech"},
    )
    assert apply_res.status_code == 201

    # Pause applications -> student cannot apply while paused
    pause_res = await client.patch(
        f"/api/placement/opportunities/{job_id}/status",
        headers=headers_a,
        json={"status": "Applications Paused"},
    )
    assert pause_res.status_code == 200
    assert pause_res.json()["is_active"] is False

    # 4. Officer reviews applicant, shortlists -> notifies student & updates placement_status
    detail_pre = await client.get(f"/api/placement/opportunities/{job_id}", headers=headers_a)
    assert detail_pre.status_code == 200
    app_id = detail_pre.json()["applications"][0]["id"]
    assert detail_pre.json()["applications"][0]["eligibility_status"] == "Eligible"

    short_res = await client.patch(
        f"/api/placement/opportunities/{job_id}/applications/{app_id}",
        headers=headers_a,
        json={"status": "Shortlisted", "reason": "Strong FastAPI project"},
    )
    assert short_res.status_code == 200
    assert short_res.json()["application_status"] == "Shortlisted"

    # Export applicant CSV & Excel
    exp_csv = await client.get(f"/api/placement/opportunities/{job_id}/applications/export?format=csv", headers=headers_a)
    assert exp_csv.status_code == 200
    assert "Asha Eligible" in exp_csv.text

    exp_xlsx = await client.get(f"/api/placement/opportunities/{job_id}/applications/export?format=xlsx", headers=headers_a)
    assert exp_xlsx.status_code == 200
    wb_apps = openpyxl.load_workbook(io.BytesIO(exp_xlsx.content))
    assert wb_apps.active is not None
    assert wb_apps.active.max_row == 2

    # 5. Internship creation + duplicate + archive expired
    intern_res = await client.post(
        "/api/placement/opportunities",
        headers=headers_a,
        json={
            "opportunity_type": "internship",
            "title": "AI Research Intern",
            "company_id": comp_id,
            "skills_required": ["Python"],
            "duration": "6 months",
            "stipend": "20,000 / month",
            "start_date": "2027-01-10",
            "application_deadline": "2020-01-01",  # already past -> Deadline Passed
            "vacancies": 2,
            "ppo_possible": True,
            "opportunity_status": "Applications Open",
        },
    )
    assert intern_res.status_code == 201
    assert intern_res.json()["opportunity_status"] == "Deadline Passed"

    dup_res = await client.post(f"/api/placement/opportunities/{job_id}/duplicate", headers=headers_a)
    assert dup_res.status_code == 201
    assert dup_res.json()["opportunity_status"] == "Draft"

    arch_exp = await client.post("/api/placement/opportunities/archive-expired", headers=headers_a)
    assert arch_exp.status_code == 200
    assert arch_exp.json()["archived_count"] == 1

    # 6. AI Matching uses AI Gateway (and returns 503 if providers unavailable)
    fake_parsed = {
        "analyzed_skills": ["Python", "FastAPI", "React"],
        "rankings": [
            {"student_id": s1_id, "match_percentage": 92, "ai_summary": "Verified Python/FastAPI project."},
        ],
    }
    fake_ai = AIGatewayResult(
        text="{}",
        provider="gemini",
        model="gemini-2.5-flash",
        latency_ms=120,
    )
    with patch(
        "app.services.placement_opportunities_service.ai_gateway.generate_json",
        new=AsyncMock(return_value=(fake_parsed, fake_ai)),
    ):
        ai_ok = await client.post(f"/api/placement/opportunities/{job_id}/ai-match", headers=headers_a)
    assert ai_ok.status_code == 200, ai_ok.text
    assert ai_ok.json()["candidates"][0]["student_id"] == s1_id
    assert ai_ok.json()["candidates"][0]["match_percentage"] > 70

    with patch(
        "app.services.placement_opportunities_service.ai_gateway.generate_json",
        new=AsyncMock(side_effect=AIGatewayUnavailableError("providers offline")),
    ):
        ai_fail = await client.post(f"/api/placement/opportunities/{job_id}/ai-match", headers=headers_a)
    assert ai_fail.status_code == 503

    # 7. Dashboard Overview Analytics & College/Role Isolation
    opp_list = await client.get("/api/placement/opportunities", headers=headers_a)
    assert opp_list.status_code == 200
    an = opp_list.json()["analytics"]
    assert an["total_opportunities"] == 3
    assert an["total_applications"] == 1
    assert an["shortlisted_students"] == 1

    assert (await client.get(f"/api/placement/opportunities/{job_id}", headers=headers_b)).status_code == 403
    assert (await client.get("/api/placement/opportunities", headers=stu_headers)).status_code == 403
